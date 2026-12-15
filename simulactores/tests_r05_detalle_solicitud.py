"""
R05: detalle de solicitud del administrador según la pantalla de referencia
(título «tipo · cliente», etapas, respuesta del cliente y panel «Siguiente paso»).

Cómo correrlas:  python manage.py test simulactores.tests_r05_detalle_solicitud
"""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Rol, Usuario
from .tests import BaseSprint2


class R05DetalleSolicitudTests(BaseSprint2):

    def detalle(self, s):
        return self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[s.uuid]))

    def actor(self, email, estado, s):
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email=email, password='Actor123!', nombre=email.split('@')[0],
                                        rol=rol, estado='Activo')
        return Asignacion.objects.create(solicitud=s, actor=Actor.objects.create(usuario=u), estado=estado)

    def test_titulo_tipo_y_cliente_con_fecha_larga_y_hora_de_costa_rica(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=datetime.date(2030, 12, 12), hora=14)
        r = self.detalle(s)
        self.assertContains(r, 'Otro · Cliente Prueba')
        self.assertContains(r, 'Jueves 12 de diciembre de 2030')
        self.assertContains(r, '(hora de Costa Rica)')
        self.assertContains(r, f'<span>{s.numero_solicitud}</span></nav>')

    def test_etapas_marcan_la_actual(self):
        s = self.crear_solicitud(estado='Aprobada', escenario=self.escenario)
        r = self.detalle(s)
        self.assertContains(r, 'sd-etapa sd-etapa-hecha', count=2)
        self.assertContains(r, 'sd-etapa sd-etapa-actual" aria-current="step"', count=1)
        self.assertContains(r, 'escenario aceptado')

    def test_en_revision_esperando_al_cliente_bloquea_aprobar(self):
        s = self.crear_solicitud(estado='En Revisión', escenario=self.escenario)
        r = self.detalle(s)
        self.assertContains(r, 'Esperando aprobación del escenario.')
        self.assertContains(r, 'Para aprobar falta que el cliente acepte el escenario.')
        self.assertContains(r, 'disabled aria-describedby="titulo-siguiente-paso">Aprobar solicitud')
        self.assertContains(r, 'Cancelar solicitud…')

    def test_aprobada_ofrece_asignar_actor_y_cuenta_actores(self):
        s = self.crear_solicitud(estado='Aprobada', escenario=self.escenario)
        s.cantidad_interpretes = 2
        s.save()
        self.actor('ana@simgest.com', 'Pendiente', s)
        r = self.detalle(s)
        self.assertContains(r, 'Actores asignados (1 de 2)')
        self.assertContains(r, 'Falta asignar 1 de 2 actores.')
        self.assertContains(r, reverse('simulactores:asignar_actor', args=[s.uuid]))

    def test_pendiente_pasa_a_revision_desde_el_panel(self):
        s = self.crear_solicitud(estado='Pendiente')
        r = self.detalle(s)
        self.assertContains(r, 'Pasar a revisión')
        self.client.post(reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]), {'estado': 'En Revisión'})
        s.refresh_from_db()
        self.assertEqual(s.estado, 'En Revisión')

    def test_confirmada_con_fecha_futura_no_deja_completar(self):
        s = self.crear_solicitud(estado='Confirmada', escenario=self.escenario)
        self.actor('beto@simgest.com', 'Confirmada', s)
        r = self.detalle(s)
        self.assertContains(r, 'disabled aria-describedby="titulo-siguiente-paso">Marcar como completada')

    def test_cancelada_no_ofrece_acciones(self):
        s = self.crear_solicitud(estado='Cancelada')
        r = self.detalle(s)
        self.assertContains(r, 'La solicitud está cancelada y ya no admite cambios.')
        self.assertNotContains(r, 'Cancelar solicitud…')
        self.assertContains(r, 'sd-etapa-cancelada', count=6)

    def test_simulacion_pasada_sin_actor_pide_registrar_quien_la_realizo(self):
        s = self.crear_solicitud(estado='Aprobada', escenario=self.escenario,
                                 fecha=timezone.localdate() - datetime.timedelta(days=2))
        r = self.detalle(s)
        self.assertContains(r, 'falta registrar quién la realizó')
        self.assertContains(r, reverse('simulactores:registrar_actor_posterior', args=[s.uuid]))
