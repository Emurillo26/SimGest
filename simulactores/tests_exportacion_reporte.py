"""HU-45: pruebas de la generación de archivos (no requieren base de datos)."""
import datetime
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from . import reporte_exportacion as exportacion


def _resultado():
    actor = SimpleNamespace(usuario=SimpleNamespace(nombre='Ana Pérez'))
    asignacion = SimpleNamespace(solicitud=SimpleNamespace(fecha_evento=datetime.date(2026, 11, 5)))
    detalle = [{
        'asignacion': asignacion, 'horas': Decimal('2.00'),
        'desglose': {'tarifa': Decimal('5000.00')}, 'monto': Decimal('15000.00'),
    }]
    return {
        'mes': 11, 'anio': 2026,
        'filas': [{'actor': actor, 'horas': Decimal('2.00'), 'monto': Decimal('15000.00'), 'detalle': detalle}],
        'total_horas': Decimal('2.00'), 'total_monto': Decimal('15000.00'), 'hay_registros': True,
    }


class ExportacionReporteTests(SimpleTestCase):
    def setUp(self):
        patcher = mock.patch.object(exportacion, 'estado_pago', return_value='Pagado')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.resultado = _resultado()
        self.filas = exportacion.filas_exportacion(self.resultado)

    def test_filas_traen_actor_horas_tarifa_monto_y_estado(self):
        fila = self.filas[0]
        self.assertEqual(fila['actor'], 'Ana Pérez')
        self.assertEqual(fila['horas'], Decimal('2.00'))
        self.assertEqual(fila['tarifa'], Decimal('5000.00'))
        self.assertEqual(fila['monto'], Decimal('15000.00'))
        self.assertEqual(fila['estado'], 'Pagado')

    def test_excel_tiene_encabezados_datos_y_total(self):
        from openpyxl import load_workbook
        libro = load_workbook(BytesIO(exportacion.generar_excel(self.resultado, self.filas)))
        hoja = libro.active
        encabezados = [hoja.cell(row=3, column=c).value for c in range(1, 7)]
        self.assertEqual(encabezados, exportacion.ENCABEZADOS)
        self.assertEqual(hoja['A4'].value, 'Ana Pérez')
        self.assertEqual(hoja['E4'].value, 15000.0)
        self.assertEqual(hoja['F4'].value, 'Pagado')
        self.assertEqual(hoja['A5'].value, 'Total')
        self.assertEqual(hoja['E5'].value, 15000.0)

    def test_pdf_se_genera_y_es_un_pdf(self):
        contenido = exportacion.generar_pdf(self.resultado, self.filas)
        self.assertTrue(contenido.startswith(b'%PDF'))

    def test_nombre_del_archivo(self):
        self.assertEqual(exportacion.nombre_archivo(self.resultado, 'pdf'), 'reporte_horas_pagos_2026-11.pdf')
