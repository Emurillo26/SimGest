"""T12: simulaciones por escuela en el panel del administrador (mes o cuatrimestre).

Cómo correrlas:  python manage.py test simulactores.tests_reporte_escuelas
"""
import datetime

from django.urls import reverse

from . import reporte_escuelas
from .models import Escuela
from .tests import BaseSprint2

FECHA_BASE = datetime.date(2030, 5, 10)  # mayo 2030 -> II cuatrimestre


class T12ReportePorEscuelaTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.medicina = Escuela.objects.get_or_create(nombre='Medicina')[0]
        self.nutricion = Escuela.objects.get_or_create(nombre='Nutrición')[0]
        self.url = reverse('simulactores:dashboard_administrador')

    def sim(self, escuela, fecha=FECHA_BASE, estado='Aprobada'):
        s = self.crear_solicitud(estado=estado, fecha=fecha)
        s.escuela = escuela
        s.save()
        return s

    def ver(self, **params):
        return self.client.get(self.url, params)

    def test_cuenta_por_escuela_en_el_mes_elegido(self):
        self.sim(self.medicina)
        self.sim(self.medicina)
        self.sim(self.nutricion)
        self.sim(self.nutricion, fecha=datetime.date(2030, 6, 3))  # otro mes
        r = self.ver(esc_periodo='mes', esc_mes='2030-05')
        filas = {f['escuela']: f['cantidad'] for f in r.context['por_escuela']}
        self.assertEqual(filas, {'Medicina': 2, 'Nutrición': 1})
        self.assertEqual(r.context['por_escuela'][0]['escuela'], 'Medicina')
        self.assertContains(r, 'Mayo 2030')

    def test_el_cuatrimestre_suma_sus_cuatro_meses(self):
        self.sim(self.medicina, fecha=datetime.date(2030, 5, 1))
        self.sim(self.medicina, fecha=datetime.date(2030, 8, 31))
        self.sim(self.nutricion, fecha=datetime.date(2030, 4, 30))  # I cuatrimestre
        self.sim(self.nutricion, fecha=datetime.date(2030, 9, 1))   # III cuatrimestre
        r = self.ver(esc_periodo='cuatrimestre', esc_cuatri='2', esc_anio='2030')
        filas = {f['escuela']: f['cantidad'] for f in r.context['por_escuela']}
        self.assertEqual(filas, {'Medicina': 2})
        self.assertContains(r, 'II cuatrimestre 2030')

    def test_la_suma_es_igual_al_total_de_solicitudes_del_periodo(self):
        self.sim(self.medicina)
        self.sim(self.nutricion)
        self.sim(None)  # solicitud vieja sin escuela
        r = self.ver(esc_periodo='mes', esc_mes='2030-05')
        suma = sum(f['cantidad'] for f in r.context['por_escuela'])
        self.assertEqual(suma, r.context['total_solicitudes_periodo'])
        self.assertEqual(suma, 3)
        self.assertContains(r, 'Sin escuela')

    def test_no_cuenta_canceladas_ni_vencidas(self):
        self.sim(self.medicina)
        self.sim(self.medicina, estado='Cancelada')
        self.sim(self.nutricion, estado='Vencida')
        r = self.ver(esc_periodo='mes', esc_mes='2030-05')
        self.assertEqual(r.context['total_por_escuela'], 1)

    def test_sin_datos_en_el_periodo_muestra_mensaje(self):
        r = self.ver(esc_periodo='mes', esc_mes='2031-01')
        self.assertEqual(r.context['por_escuela'], [])
        self.assertContains(r, 'No hay simulaciones en enero 2031')

    def test_parametros_invalidos_usan_el_mes_actual(self):
        hoy = datetime.date(2030, 11, 15)
        periodo = reporte_escuelas.leer_periodo({'esc_periodo': 'mes', 'esc_mes': 'abc'}, hoy=hoy)
        self.assertEqual((periodo['desde'], periodo['hasta']), (datetime.date(2030, 11, 1), datetime.date(2030, 11, 30)))
        periodo = reporte_escuelas.leer_periodo({'esc_periodo': 'cuatrimestre', 'esc_cuatri': '9'}, hoy=hoy)
        self.assertEqual(periodo['cuatri'], 3)
        self.assertEqual(periodo['desde'], datetime.date(2030, 9, 1))

    def test_el_panel_muestra_la_tarjeta_por_defecto(self):
        r = self.ver()
        self.assertContains(r, 'Simulaciones por escuela')
        self.assertEqual(r.context['periodo_escuelas']['tipo'], 'mes')

    def test_un_cliente_no_ve_el_panel(self):
        self.client.force_login(self.cliente)
        r = self.ver()
        self.assertNotEqual(r.status_code, 200)
