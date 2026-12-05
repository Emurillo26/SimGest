"""
Pruebas del resumen del reporte mensual (tarjetas, gráfico por semana y resumen del mes).

Cómo correrlas:  python manage.py test simulactores.tests_reporte_resumen
"""
import datetime
from decimal import Decimal

from django.urls import reverse

from .models import Pago
from .tests_pagos import BasePagos


class ReporteResumenTests(BasePagos):

    url_reporte = reverse("simulactores:reporte_mensual_actores")

    def generar(self, **extra):
        return self.client.get(self.url_reporte, {'mes': 11, 'anio': 2026, **extra})

    def test_cuenta_simulaciones_actores_y_participaciones(self):
        otro = self.crear_actor('actor.resumen2@simgest.com', 'Actor Resumen Dos')
        self.ejecutada(hora=9)
        self.ejecutada(actor=otro, hora=14)

        resumen = self.generar().context['resultado']['resumen']

        self.assertEqual(resumen['simulaciones'], 2)
        self.assertEqual(resumen['actores'], 2)
        self.assertEqual(resumen['participaciones'], 2)

    def test_grafico_agrupa_por_semana_del_mes(self):
        self.ejecutada(fecha=datetime.date(2026, 11, 2), hora=9)    # semana 1
        self.ejecutada(fecha=datetime.date(2026, 11, 3), hora=11)   # semana 1
        self.ejecutada(fecha=datetime.date(2026, 11, 20), hora=9)   # semana 3

        semanas = self.generar().context['resultado']['resumen']['semanas']

        self.assertEqual([s['cantidad'] for s in semanas], [2, 0, 1, 0])
        self.assertEqual(semanas[0]['alto'], 100)
        self.assertEqual(semanas[2]['alto'], 50)

    def test_separa_lo_pagado_de_lo_pendiente(self):
        otro = self.crear_actor('actor.resumen3@simgest.com', 'Actor Resumen Tres')
        self.ejecutada(hora=9)
        self.ejecutada(actor=otro, hora=14)
        self.pagar()   # paga solo al primer actor (₡5000)

        resumen = self.generar().context['resultado']['resumen']

        self.assertEqual(resumen['pagado'], Decimal('5000.00'))
        self.assertEqual(resumen['pendiente'], Decimal('5000.00'))

    def test_respeta_el_filtro_por_actor(self):
        otro = self.crear_actor('actor.resumen4@simgest.com', 'Actor Resumen Cuatro')
        self.ejecutada(hora=9)
        self.ejecutada(actor=otro, hora=14)

        resumen = self.generar(actor=self.actor.uuid).context['resultado']['resumen']

        self.assertEqual(resumen['actores'], 1)
        self.assertEqual(resumen['simulaciones'], 1)

    def test_la_pagina_muestra_el_resumen_del_mes(self):
        self.ejecutada(hora=9)
        r = self.generar()
        self.assertContains(r, 'Simulaciones por semana')
        self.assertContains(r, 'Resumen del mes')
        self.assertContains(r, 'Total pendiente')

    def test_sin_registros_no_muestra_el_resumen(self):
        r = self.client.get(self.url_reporte, {'mes': 3, 'anio': 2026})
        self.assertNotContains(r, 'Simulaciones por semana')
        self.assertContains(r, 'Reporte sin registros')
