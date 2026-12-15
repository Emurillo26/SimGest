"""
R05: lista de solicitudes del administrador según la pantalla de referencia
(hora de Costa Rica, aviso «Requiere atención», fecha en 12 h y columna de actores).

Cómo correrlas:  python manage.py test simulactores.tests_r05_lista_solicitudes
"""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Rol, Usuario
from .tests import BaseSprint2


class R05ListaSolicitudesTests(BaseSprint2):

    url = reverse('simulactores:solicitudes_admin')

    def actor(self, email):
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        usuario = Usuario.objects.create_user(email=email, password='Actor123!', nombre=email.split('@')[0],
                                              rol=rol, estado='Activo')
        return Actor.objects.create(usuario=usuario)

    def test_muestra_la_hora_de_costa_rica(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'Hora de Costa Rica (GMT-6)')

    def test_fecha_con_dia_y_hora_en_12_horas(self):
        self.crear_solicitud(estado='Pendiente', fecha=datetime.date(2030, 12, 12), hora=14)
        r = self.client.get(self.url)
        self.assertContains(r, 'Jue 12 dic 2030')
        self.assertContains(r, '2:00 – 3:00 p.m.')

    def test_columna_actores_con_cupos_y_rechazos(self):
        s = self.crear_solicitud(estado='Aprobada', escenario=self.escenario)
        s.cantidad_interpretes = 2
        s.save()
        Asignacion.objects.create(solicitud=s, actor=self.actor('ana@simgest.com'), estado='Confirmada')
        Asignacion.objects.create(solicitud=s, actor=self.actor('beto@simgest.com'), estado='Rechazada',
                                  motivo_rechazo='No puedo')
        r = self.client.get(self.url)
        self.assertContains(r, '1 de 2')
        self.assertContains(r, '1 rechazó')

    def test_aviso_y_filtro_de_las_que_requieren_atencion(self):
        pasada = self.crear_solicitud(estado='Aprobada', escenario=self.escenario,
                                      fecha=timezone.localdate() - datetime.timedelta(days=3))
        futura = self.crear_solicitud(estado='Aprobada', escenario=self.escenario)
        r = self.client.get(self.url)
        self.assertContains(r, '1 solicitud requiere atención')
        self.assertContains(r, 'Requiere atención (1)')
        r = self.client.get(self.url, {'estado': 'atencion'})
        self.assertContains(r, pasada.numero_solicitud)
        self.assertNotContains(r, futura.numero_solicitud)
        self.assertNotContains(r, 'solicitud requiere atención:')  # el aviso no se repite dentro del filtro

    def test_sin_pendientes_de_atencion_no_hay_aviso(self):
        self.crear_solicitud(estado='Aprobada', escenario=self.escenario)
        r = self.client.get(self.url)
        self.assertNotContains(r, 'requiere atención:')
        self.assertNotContains(r, 'Requiere atención (')
