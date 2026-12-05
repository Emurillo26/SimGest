"""Pagos complementarios y pagos por un monto distinto al calculado."""
import datetime
from decimal import Decimal

from django.urls import reverse

from . import pagos_service as servicio
from .models import Bitacora, Pago
from .tests_pagos import BasePagos


class PagoComplementarioTests(BasePagos):

    def test_simulacion_registrada_despues_del_pago_queda_pendiente(self):
        self.pago_registrado()
        self.ejecutada(fecha=datetime.date(2026, 11, 20))
        total, filas = servicio.monto_pendiente(self.actor, 11, 2026)
        self.assertEqual(total, Decimal('5000.00'))
        self.assertEqual(len(filas), 1)

    def test_se_puede_pagar_como_complementario(self):
        self.pago_registrado()
        tardia = self.ejecutada(fecha=datetime.date(2026, 11, 20))
        r = self.client.post(self.url, self.datos(referencia='TRF-0002'), follow=True)
        self.assertContains(r, 'Pago registrado (complementario)')
        complementario = Pago.objects.get(actor=self.actor, referencia='TRF-0002')
        self.assertTrue(complementario.complementario)
        self.assertEqual(list(complementario.asignaciones.all()), [tardia])
        self.assertEqual(Pago.objects.filter(actor=self.actor, estado='Pagado').count(), 2)

    def test_con_todo_pagado_se_sigue_bloqueando(self):
        self.pago_registrado()
        r = self.pagar(referencia='TRF-0003')
        self.assertContains(r, 'ya está pagado')
        self.assertEqual(Pago.objects.filter(actor=self.actor).count(), 1)

    def test_el_reporte_suma_ambos_pagos(self):
        self.pago_registrado()
        self.ejecutada(fecha=datetime.date(2026, 11, 20))
        self.pagar(referencia='TRF-0002')
        resultado = servicio.reporte_mensual(11, 2026)
        self.assertEqual(resultado['total_pagado'], Decimal('10000.00'))
        self.assertEqual(resultado['total_pendiente'], Decimal('0.00'))

    def test_la_consulta_muestra_pendiente_lo_registrado_despues(self):
        self.pago_registrado()
        self.ejecutada(fecha=datetime.date(2026, 11, 20))
        r = self.client.get(reverse('simulactores:consulta_pagos'), {'mes': 11, 'anio': 2026})
        self.assertEqual(r.context['filas'][0]['situacion'], 'Pendiente')
        self.assertEqual(r.context['total_pendiente'], Decimal('5000.00'))


class PagoMontoDistintoTests(BasePagos):

    def test_monto_distinto_pide_confirmacion(self):
        self.ejecutada()
        r = self.pagar(monto='4500.00')
        self.assertContains(r, 'es distinto al calculado')
        self.assertContains(r, 'name="confirmo_diferencia"')
        self.assertFalse(Pago.objects.exists())

    def test_confirmado_se_registra_con_el_calculado(self):
        self.ejecutada()
        self.pagar(monto='4500.00', confirmo_diferencia='on')
        pago = Pago.objects.get(actor=self.actor)
        self.assertEqual(pago.monto_total, Decimal('4500.00'))
        self.assertEqual(pago.monto_calculado, Decimal('5000.00'))
        self.assertTrue(Bitacora.objects.filter(campo_modificado='diferencia_confirmada').exists())

    def test_el_reporte_muestra_la_diferencia(self):
        self.ejecutada()
        self.pagar(monto='4500.00', confirmo_diferencia='on')
        r = self.client.get(reverse('simulactores:reporte_mensual_actores'), {'mes': 11, 'anio': 2026})
        resultado = r.context['resultado']
        self.assertEqual(len(resultado['diferencias']), 1)
        self.assertEqual(resultado['total_diferencia'], Decimal('-500.00'))
        self.assertContains(r, 'monto distinto al calculado')

    def test_la_exportacion_incluye_la_diferencia(self):
        from io import BytesIO
        from openpyxl import load_workbook
        self.ejecutada()
        self.pagar(monto='4500.00', confirmo_diferencia='on')
        r = self.client.get(reverse('simulactores:exportar_reporte_mensual'),
                            {'mes': 11, 'anio': 2026, 'formato': 'excel'})
        valores = [c.value for fila in load_workbook(BytesIO(r.content))['Resumen'].iter_rows() for c in fila]
        self.assertIn('Pagos registrados con un monto distinto al calculado', valores)
        self.assertIn(-500.0, valores)
        r = self.client.get(reverse('simulactores:exportar_reporte_mensual'),
                            {'mes': 11, 'anio': 2026, 'formato': 'pdf'})
        self.assertTrue(r.content.startswith(b'%PDF'))

    def test_monto_igual_no_pide_nada(self):
        self.ejecutada()
        self.pagar()
        self.assertEqual(Pago.objects.get(actor=self.actor).monto_calculado, Decimal('5000.00'))
