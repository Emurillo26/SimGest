"""
Pruebas: la consulta del monto pendiente es una pantalla aparte del registro del pago.

Cómo correrlas:  python manage.py test simulactores.tests_consulta_pagos
"""
from django.urls import reverse

from .models import Actor, Asignacion, Rol, Usuario
from .tests import BaseSprint2


class ConsultaPagosTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(
            email='ac@t.com', password='Pass12345!', nombre='Actor Consulta', rol=rol, estado='Activo')
        self.actor = Actor.objects.create(usuario=u)
        self.solicitud = self.crear_solicitud(estado='Completada')
        Asignacion.objects.create(
            solicitud=self.solicitud, actor=self.actor, estado='Ejecutada',
            hora_inicio_real=self.solicitud.hora_inicio, hora_fin_real=self.solicitud.hora_fin)
        self.url = reverse('simulactores:consulta_pagos')
        self.periodo = {'mes': self.solicitud.fecha_evento.month, 'anio': self.solicitud.fecha_evento.year}

    def test_consulta_muestra_el_monto_pendiente_sin_registrar_nada(self):
        r = self.client.get(self.url, self.periodo)
        self.assertContains(r, 'Actor Consulta')
        self.assertContains(r, 'Registrar pago')
        self.assertEqual(r.context['filas'][0]['situacion'], 'Pendiente')
        self.assertGreater(r.context['total_pendiente'], 0)

    def test_periodo_sin_movimientos(self):
        r = self.client.get(self.url, {'mes': 1, 'anio': 2030})
        self.assertContains(r, 'Sin movimientos')

    def test_el_listado_de_pagos_enlaza_a_la_consulta(self):
        self.assertContains(self.client.get(reverse('simulactores:pagos_admin')), self.url)

    def test_un_cliente_no_puede_consultar(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(self.url).status_code, 403)