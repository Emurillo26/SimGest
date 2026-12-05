"""Feedback del sprint 3: cada estado exige sus condiciones en el servidor."""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Rol, Usuario
from .tests import BaseSprint2


class ReglasDeEstadoTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.futura = timezone.localdate() + datetime.timedelta(days=30)
        self.rol_actor, _ = Rol.objects.get_or_create(nombre='Actor')

    def actor(self, n):
        u = Usuario.objects.create_user(
            email=f'a{n}@simgest.com', password='Actor123!', nombre=f'Actor {n}',
            rol=self.rol_actor, estado='Activo')
        return Actor.objects.create(usuario=u)

    def solicitud(self, estado, **extra):
        s = self.crear_solicitud(estado=estado, fecha=self.futura, escenario=self.escenario)
        for k, v in extra.items():
            setattr(s, k, v)
        s.save()
        return s

    def cambiar(self, s, nuevo, motivo=''):
        r = self.client.post(
            reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]),
            {'estado': nuevo, 'motivo': motivo}, follow=True)
        s.refresh_from_db()
        return r

    # --- Aprobada -----------------------------------------------------------
    def test_no_se_aprueba_con_la_fecha_vencida(self):
        s = self.solicitud('En Revisión', fecha_evento=timezone.localdate() - datetime.timedelta(days=2),
                           fecha_limite_aprobacion=timezone.now() - datetime.timedelta(days=1))
        r = self.cambiar(s, 'Aprobada')
        self.assertEqual(s.estado, 'En Revisión')
        self.assertContains(r, 'La fecha del evento ya pasó')

    def test_no_se_aprueba_si_el_cliente_aun_no_acepta_el_escenario(self):
        s = self.solicitud('En Revisión')
        self.assertTrue(s.esperando_aprobacion_cliente())
        r = self.cambiar(s, 'Aprobada')
        self.assertEqual(s.estado, 'En Revisión')
        self.assertContains(r, 'todavía no ha aceptado el escenario')

    def test_no_se_aprueba_sin_escenario(self):
        s = self.solicitud('En Revisión', escenario=None)
        r = self.cambiar(s, 'Aprobada')
        self.assertEqual(s.estado, 'En Revisión')
        self.assertContains(r, 'asignar un escenario')

    def test_con_plazo_del_cliente_vencido_y_fecha_futura_el_admin_puede_aprobar(self):
        s = self.solicitud('En Revisión', fecha_limite_aprobacion=timezone.now() - datetime.timedelta(days=1))
        self.cambiar(s, 'Aprobada')
        self.assertEqual(s.estado, 'Aprobada')

    def test_el_cliente_tampoco_aprueba_con_la_fecha_vencida(self):
        s = self.solicitud('En Revisión', fecha_evento=timezone.localdate() - datetime.timedelta(days=1))
        self.client.force_login(self.cliente)
        self.client.post(reverse('simulactores:aprobar_escenario', args=[s.uuid]))
        s.refresh_from_db()
        self.assertEqual(s.estado, 'En Revisión')

    # --- Actor Asignado -----------------------------------------------------
    def test_no_pasa_a_actor_asignado_sin_actores(self):
        s = self.solicitud('Aprobada')
        r = self.cambiar(s, 'Actor Asignado')
        self.assertEqual(s.estado, 'Aprobada')
        self.assertContains(r, 'Faltan 1 actor(es)')

    def test_exige_la_cantidad_de_actores_pedida(self):
        s = self.solicitud('Aprobada', cantidad_interpretes=2)
        Asignacion.objects.create(solicitud=s, actor=self.actor(1), estado='Pendiente')
        self.cambiar(s, 'Actor Asignado')
        self.assertEqual(s.estado, 'Aprobada')
        Asignacion.objects.create(solicitud=s, actor=self.actor(2), estado='Pendiente')
        self.cambiar(s, 'Actor Asignado')
        self.assertEqual(s.estado, 'Actor Asignado')

    def test_los_actores_rechazados_no_cuentan(self):
        s = self.solicitud('Aprobada')
        Asignacion.objects.create(solicitud=s, actor=self.actor(1), estado='Rechazada')
        self.cambiar(s, 'Actor Asignado')
        self.assertEqual(s.estado, 'Aprobada')

    # --- Confirmada ---------------------------------------------------------
    def test_no_pasa_a_confirmada_sin_la_confirmacion_de_los_actores(self):
        s = self.solicitud('Actor Asignado')
        a = Asignacion.objects.create(solicitud=s, actor=self.actor(1), estado='Pendiente')
        r = self.cambiar(s, 'Confirmada')
        self.assertEqual(s.estado, 'Actor Asignado')
        self.assertContains(r, 'por confirmar su participación')
        a.estado = 'Confirmada'
        a.save()
        self.cambiar(s, 'Confirmada')
        self.assertEqual(s.estado, 'Confirmada')

    def test_no_pasa_a_confirmada_sin_ningun_actor(self):
        s = self.solicitud('Actor Asignado')
        self.cambiar(s, 'Confirmada')
        self.assertEqual(s.estado, 'Actor Asignado')

    # --- Completada ---------------------------------------------------------
    def test_no_se_completa_una_simulacion_futura(self):
        s = self.solicitud('Confirmada')
        r = self.cambiar(s, 'Completada')
        self.assertEqual(s.estado, 'Confirmada')
        self.assertContains(r, 'todavía no se realiza')

    def test_se_completa_si_el_evento_ya_ocurrio(self):
        s = self.solicitud('Confirmada', fecha_evento=timezone.localdate() - datetime.timedelta(days=1))
        self.cambiar(s, 'Completada')
        self.assertEqual(s.estado, 'Completada')

    # --- Cancelar siempre se puede (con motivo) -----------------------------
    def test_cancelar_no_exige_las_condiciones_de_otros_estados(self):
        s = self.solicitud('Aprobada', fecha_evento=timezone.localdate() - datetime.timedelta(days=2))
        self.cambiar(s, 'Cancelada', motivo='Ya no se hará')
        self.assertEqual(s.estado, 'Cancelada')

    # --- El flujo del caso SIM-0003 de la profesora -------------------------
    def test_no_se_puede_saltar_del_estado_en_espera_a_confirmada(self):
        s = self.solicitud('En Revisión')
        for destino in ('Aprobada', 'Actor Asignado', 'Confirmada'):
            self.cambiar(s, destino)
            self.assertEqual(s.estado, 'En Revisión', destino)
