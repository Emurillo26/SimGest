"""T11: reporte de horas y pagos por semana, mes (por defecto) o trimestre."""
import datetime
from decimal import Decimal

from django.urls import reverse

from . import pagos_service as servicio
from .tests_pagos import BasePagos


class PeriodosReporteTests(BasePagos):

    url_reporte = reverse('simulactores:reporte_mensual_actores')

    def generar(self, **parametros):
        return self.client.get(self.url_reporte, parametros)

    def test_rangos_de_cada_periodo(self):
        self.assertEqual(servicio.rango_mes(2, 2028), (datetime.date(2028, 2, 1), datetime.date(2028, 2, 29)))
        self.assertEqual(servicio.rango_trimestre(4, 2026), (datetime.date(2026, 10, 1), datetime.date(2026, 12, 31)))
        self.assertEqual(servicio.rango_semana(datetime.date(2026, 11, 5)),
                         (datetime.date(2026, 11, 2), datetime.date(2026, 11, 8)))

    def test_mensual_por_defecto(self):
        self.ejecutada()
        r = self.generar(mes=11, anio=2026)
        self.assertEqual(r.context['resultado']['tipo'], 'mes')
        self.assertEqual(r.context['resultado']['total_monto'], Decimal('5000.00'))

    def test_semanal_solo_cuenta_esa_semana(self):
        self.ejecutada(fecha=datetime.date(2026, 11, 3))
        self.ejecutada(fecha=datetime.date(2026, 11, 10))
        r = self.generar(tipo='semana', semana='2026-11-05')
        resultado = r.context['resultado']
        self.assertEqual(resultado['participaciones'], 1)
        self.assertContains(r, 'Semana del 02/11/2026 al 08/11/2026')

    def test_trimestral_suma_los_tres_meses(self):
        for fecha in (datetime.date(2026, 10, 5), datetime.date(2026, 11, 5), datetime.date(2026, 12, 5)):
            self.ejecutada(fecha=fecha)
        self.ejecutada(fecha=datetime.date(2027, 1, 5))
        resultado = self.generar(tipo='trimestre', trimestre=4, anio=2026).context['resultado']
        self.assertEqual(resultado['participaciones'], 3)
        self.assertEqual(resultado['total_monto'], Decimal('15000.00'))
        self.assertEqual([b['cantidad'] for b in resultado['resumen']['semanas']], [1, 1, 1])

    def test_trimestre_es_la_suma_de_sus_meses(self):
        for fecha in (datetime.date(2026, 10, 5), datetime.date(2026, 11, 20)):
            self.ejecutada(fecha=fecha)
        trimestre = servicio.reporte_periodo(*servicio.rango_trimestre(4, 2026))['total_monto']
        meses = sum(servicio.reporte_mensual(m, 2026)['total_monto'] for m in (10, 11, 12))
        self.assertEqual(trimestre, meses)

    def test_horas_pagables_incluyen_la_preparacion(self):
        self.ejecutada()
        self.ejecutada(hora=14)
        resultado = self.generar(mes=11, anio=2026).context['resultado']
        self.assertEqual(resultado['total_horas'], Decimal('2'))
        self.assertEqual(resultado['total_horas_pago'], Decimal('4'))

    def test_estado_parcial_cuando_se_pago_un_mes_del_trimestre(self):
        self.ejecutada()
        self.pagar()
        self.ejecutada(fecha=datetime.date(2026, 12, 3))
        fila = self.generar(tipo='trimestre', trimestre=4, anio=2026).context['resultado']['filas'][0]
        self.assertEqual(fila['pagado'], Decimal('5000.00'))
        self.assertEqual(fila['pendiente'], Decimal('5000.00'))
        self.assertEqual(fila['estado_pago'], 'Parcial')

    def test_registrar_pago_solo_en_vista_mensual(self):
        self.ejecutada()
        r = self.generar(mes=11, anio=2026)
        self.assertContains(r, f'?actor={self.actor.uuid}&mes=11&anio=2026')
        r = self.generar(tipo='trimestre', trimestre=4, anio=2026)
        self.assertNotContains(r, 'Registrar pago</a>')

    def test_exportar_y_ver_detalle_conservan_el_periodo_y_el_actor(self):
        self.ejecutada()
        r = self.generar(tipo='trimestre', trimestre=4, anio=2026, actor=self.actor.uuid)
        self.assertContains(r, f'tipo=trimestre&amp;trimestre=4&amp;anio=2026&amp;actor={self.actor.uuid}&formato=pdf')
        detalle = reverse('simulactores:detalle_horas_actor', args=[self.actor.uuid])
        self.assertContains(r, f'{detalle}?tipo=trimestre&amp;trimestre=4&amp;anio=2026"')

    def test_semana_sin_fecha_muestra_error(self):
        r = self.generar(tipo='semana')
        self.assertIsNone(r.context['resultado'])
        self.assertContains(r, 'Elige un día de la semana')

    def test_detalle_del_actor_por_trimestre(self):
        self.ejecutada(fecha=datetime.date(2026, 10, 5))
        self.ejecutada(fecha=datetime.date(2026, 12, 5))
        url = reverse('simulactores:detalle_horas_actor', args=[self.actor.uuid])
        r = self.client.get(url, {'tipo': 'trimestre', 'trimestre': 4, 'anio': 2026})
        self.assertEqual(len(r.context['filas']), 2)
        self.assertEqual(r.context['total_monto'], Decimal('10000.00'))

    def test_sin_tipo_el_formulario_queda_en_mensual(self):
        r = self.generar(mes=11, anio=2026)
        self.assertContains(r, '<option value="mes" selected>')
