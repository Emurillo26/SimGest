"""M08: aprobar y asignar el actor en una sola pantalla, respetando las validaciones de estado."""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Asignacion, Bitacora, Notificacion, Solicitud
from .tests_asignacion import BaseAsignacion


class M08AprobarYAsignarTests(BaseAsignacion):

    def setUp(self):
        super().setUp()
        # En Revisión, con escenario y con el plazo del cliente ya vencido: el admin puede aprobar.
        self.s = self.crear_solicitud(estado='En Revisión', escenario=self.escenario, hora=9)
        self.s.fecha_limite_aprobacion = timezone.now() - datetime.timedelta(days=1)
        self.s.save()

    def url(self, s=None):
        return reverse('simulactores:asignar_actor', args=[(s or self.s).uuid])

    def elegir(self, actor=None, s=None):
        return self.client.post(self.url(s), {'actor': (actor or self.actor).uuid}, follow=True)

    def test_el_detalle_ofrece_aprobar_y_asignar(self):
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.s.uuid]))
        self.assertContains(r, 'Aprobar y asignar actor')

    def test_la_pantalla_avisa_que_aprueba_al_asignar(self):
        r = self.client.get(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'aprueba y se asigna en un solo paso')
        self.assertContains(r, 'Aprobar y asignar actor')

    def test_aprueba_y_asigna_en_un_solo_paso(self):
        r = self.elegir()
        self.assertContains(r, 'Solicitud aprobada y actor asignado')
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'Actor Asignado')   # 1 actor pedido: queda completo
        self.assertTrue(Asignacion.objects.filter(solicitud=self.s, actor=self.actor, estado='Pendiente').exists())

    def test_con_varios_actores_queda_aprobada_hasta_completar(self):
        self.s.cantidad_interpretes = 2
        self.s.save()
        self.elegir()
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'Aprobada')
        otro = self.crear_actor('dos@simgest.com', 'Actor Dos')
        self.client.post(self.url(), {'actor': otro.uuid})   # ya Aprobada: asignación normal
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'Actor Asignado')

    def test_notifica_al_cliente_y_al_actor_y_deja_bitacora(self):
        Notificacion.objects.all().delete()
        self.elegir()
        self.assertTrue(Notificacion.objects.filter(usuario=self.cliente, mensaje__contains='fue aprobada').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=self.actor.usuario).exists())
        self.assertTrue(Bitacora.objects.filter(accion='Cambio de estado por administrador', campo_modificado='estado',
                                                valor_nuevo='Aprobada').exists())
        self.assertTrue(Bitacora.objects.filter(accion='Actor asignado por administrador').exists())

    def test_si_el_actor_no_esta_disponible_la_solicitud_sigue_en_revision(self):
        sin = self.crear_actor('sin@simgest.com', 'Sin Disp', disponible=False)
        r = self.elegir(actor=sin)
        self.assertEqual(r.status_code, 200)
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'En Revisión')
        self.assertFalse(Asignacion.objects.filter(solicitud=self.s).exists())
        self.assertFalse(Bitacora.objects.filter(valor_nuevo='Aprobada').exists())

    def test_con_actor_invalido_no_se_aprueba(self):
        self.client.post(self.url(), {'actor': 'no-es-un-uuid'})
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'En Revisión')

    def test_no_se_aprueba_si_el_cliente_aun_debe_aceptar_el_escenario(self):
        self.s.fecha_limite_aprobacion = timezone.now() + datetime.timedelta(days=2)
        self.s.save()
        r = self.client.get(self.url(), follow=True)
        self.assertContains(r, 'No se puede aprobar y asignar')
        r = self.elegir()
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'En Revisión')
        self.assertFalse(Asignacion.objects.filter(solicitud=self.s).exists())
        det = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.s.uuid]))
        self.assertNotContains(det, 'Aprobar y asignar actor')

    def test_no_se_aprueba_con_la_fecha_pasada(self):
        pasada = self.crear_solicitud(estado='En Revisión', escenario=self.escenario, hora=12,
                                      fecha=timezone.localdate() - datetime.timedelta(days=2))
        # la lista/panel la cierra como cancelada; aquí se prueba el servicio directamente
        from . import asignacion_service as servicio
        self.assertIn('ya pasó', servicio.problema_para_aprobar_y_asignar(pasada))

    def test_una_solicitud_pendiente_no_se_aprueba_desde_aqui(self):
        p = self.crear_solicitud(estado='Pendiente', escenario=self.escenario, hora=14)
        r = self.client.get(self.url(p), follow=True)
        self.assertContains(r, 'no admite asignar')
        det = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[p.uuid]))
        self.assertNotContains(det, 'Aprobar y asignar actor')

    def test_una_solicitud_ya_aprobada_se_asigna_como_siempre(self):
        r = self.client.post(self.url(self.solicitud), {'actor': self.actor.uuid}, follow=True)
        self.assertContains(r, 'Actor asignado correctamente')
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, 'Actor Asignado')

    def test_solo_el_administrador(self):
        self.client.force_login(self.cliente)
        r = self.client.post(self.url(), {'actor': self.actor.uuid})
        self.assertNotEqual(r.status_code, 200)
        self.s.refresh_from_db()
        self.assertEqual(self.s.estado, 'En Revisión')
