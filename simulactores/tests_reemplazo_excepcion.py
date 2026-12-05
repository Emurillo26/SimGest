"""T08: reemplazar a un actor por otro que no marcó disponibilidad (excepción manual)."""
from .models import Asignacion, Bitacora
from .tests_asignacion import BaseAsignacion


class T08ReemplazoSinDisponibilidadTests(BaseAsignacion):

    def setUp(self):
        super().setUp()
        self.sin_disp = self.crear_actor('sindisp@simgest.com', 'Actor Sin Disponibilidad', disponible=False)
        self.client.post(self.url_asignar(), {'actor': self.actor.uuid})
        self.anterior = Asignacion.objects.get(solicitud=self.solicitud, actor=self.actor)

    def reasignar(self, actor=None, **extra):
        datos = {'asignacion': self.anterior.uuid, 'actor': (actor or self.sin_disp).uuid}
        datos.update(extra)
        return self.client.post(self.url_reasignar(), datos, follow=True)

    def test_la_pantalla_ofrece_al_actor_sin_disponibilidad(self):
        r = self.client.get(self.url_reasignar())
        self.assertContains(r, 'Sin disponibilidad marcada')
        self.assertContains(r, 'Asignar como excepción manual')
        fila = next(f for f in r.context['filas'] if f['actor'] == self.sin_disp)
        self.assertTrue(fila['seleccionable'])

    def test_sin_marcar_la_excepcion_se_bloquea_y_explica(self):
        r = self.reasignar()
        self.assertContains(r, 'no tiene disponibilidad marcada')
        self.assertFalse(Asignacion.objects.filter(actor=self.sin_disp).exists())
        self.anterior.refresh_from_db()
        self.assertEqual(self.anterior.estado, 'Pendiente')

    def test_con_excepcion_queda_asignado_y_marcado(self):
        r = self.reasignar(excepcion='1', motivo_excepcion='Coordinado por teléfono')
        self.assertContains(r, 'como excepción manual')
        nueva = Asignacion.objects.get(solicitud=self.solicitud, actor=self.sin_disp)
        self.assertTrue(nueva.excepcion_manual)
        self.assertEqual(nueva.estado, 'Pendiente')
        self.anterior.refresh_from_db()
        self.assertEqual(self.anterior.estado, 'Cancelada')

    def test_notifica_al_actor_nuevo_y_al_anterior(self):
        self.reasignar(excepcion='1', motivo_excepcion='Coordinado por teléfono')
        self.assertTrue(self.sin_disp.usuario.notificaciones.filter(
            mensaje__contains='no tenías disponibilidad marcada').exists())
        self.assertTrue(self.actor.usuario.notificaciones.filter(mensaje__contains='fue cancelada').exists())

    def test_queda_en_la_bitacora_y_en_el_detalle(self):
        self.reasignar(excepcion='1', motivo_excepcion='Coordinado por teléfono')
        self.assertTrue(Bitacora.objects.filter(
            accion='Actor reasignado por administrador', campo_modificado='excepcion_manual').exists())
        from django.urls import reverse
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.solicitud.uuid]))
        self.assertContains(r, 'Excepción manual')

    def test_un_actor_disponible_no_queda_como_excepcion(self):
        disponible = self.crear_actor('disp@simgest.com', 'Actor Disponible')
        self.reasignar(actor=disponible, excepcion='1', motivo_excepcion='Coordinado por teléfono')
        self.assertFalse(Asignacion.objects.get(actor=disponible).excepcion_manual)

    def test_bloqueo_o_conflicto_no_se_puede_saltar(self):
        bloqueado = self.crear_actor('bloq@simgest.com', 'Actor Bloqueado', disponible=False)
        self.dar_disponibilidad(bloqueado, fecha=self.solicitud.fecha_evento, inicio=8, fin=18, tipo='Bloqueado')
        r = self.reasignar(actor=bloqueado, excepcion='1', motivo_excepcion='Coordinado por teléfono')
        self.assertContains(r, 'bloqueó')
        self.assertFalse(Asignacion.objects.filter(actor=bloqueado).exists())

    def test_asignar_normal_no_permite_excepcion(self):
        otra = self.crear_solicitud(estado='Aprobada', escenario=self.escenario)
        self.client.post(self.url_asignar(otra), {'actor': self.sin_disp.uuid, 'excepcion': '1', 'motivo_excepcion': 'Coordinado por teléfono'})
        self.assertFalse(Asignacion.objects.filter(solicitud=otra).exists())

    def test_reemplazo_tras_rechazo_permite_excepcion(self):
        self.anterior.estado = 'Rechazada'
        self.anterior.save()
        self.solicitud.estado = 'Aprobada'
        self.solicitud.save()
        self.client.post(self.url_asignar(), {'actor': self.sin_disp.uuid, 'excepcion': '1', 'motivo_excepcion': 'Coordinado por teléfono'})
        self.assertTrue(Asignacion.objects.get(solicitud=self.solicitud, actor=self.sin_disp).excepcion_manual)

    def test_la_excepcion_exige_motivo(self):
        r = self.reasignar(excepcion='1', motivo_excepcion='  ')
        self.assertContains(r, 'Escribe el motivo de la excepción')
        self.assertFalse(Asignacion.objects.filter(actor=self.sin_disp).exists())

    def test_el_motivo_queda_guardado_y_se_ve_en_el_detalle(self):
        self.reasignar(excepcion='1', motivo_excepcion='Coordinado por teléfono')
        nueva = Asignacion.objects.get(actor=self.sin_disp)
        self.assertEqual(nueva.motivo_excepcion, 'Coordinado por teléfono')
        self.assertTrue(Bitacora.objects.filter(
            campo_modificado='excepcion_manual', valor_nuevo='Sí: Coordinado por teléfono').exists())
        from django.urls import reverse
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.solicitud.uuid]))
        self.assertContains(r, 'Excepción manual: Coordinado por teléfono')
