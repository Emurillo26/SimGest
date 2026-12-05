"""HU-45: la exportación a PDF y Excel trae los mismos datos que el reporte en pantalla."""
import datetime
from decimal import Decimal
from io import BytesIO

from django.urls import reverse

from . import reporte_exportacion as exportacion
from .models import Escuela
from .pagos_views import ReportePeriodoForm, generar_reporte
from .tests_pagos import BasePagos


class ExportacionReporteTests(BasePagos):

    url_export = reverse('simulactores:exportar_reporte_mensual')

    def setUp(self):
        super().setUp()
        self.otro = self.crear_actor('otro.export@simgest.com', 'Otro Export')
        a = self.ejecutada(hora=9)
        a.solicitud.escuela = Escuela.objects.create(nombre='Escuela de Prueba')
        a.solicitud.save()
        self.ejecutada(actor=self.otro, hora=14)

    def resultado(self, **parametros):
        datos = {'mes': 11, 'anio': 2026}
        datos.update(parametros)
        form = ReportePeriodoForm(datos)
        self.assertTrue(form.is_valid(), form.errors)
        return generar_reporte(form)

    def exportar(self, formato, **parametros):
        datos = {'mes': 11, 'anio': 2026, 'formato': formato}
        datos.update(parametros)
        return self.client.get(self.url_export, datos)

    def test_filas_traen_el_detalle_completo(self):
        fila = exportacion.filas_exportacion(self.resultado(actor=self.actor.uuid))[0]
        self.assertEqual(fila['actor'], 'Actor Pago')
        self.assertEqual(fila['fecha'], datetime.date(2026, 11, 5))
        self.assertEqual(fila['inicio'], datetime.time(9))
        self.assertEqual(fila['escuela'], 'Escuela de Prueba')
        self.assertEqual(fila['horas'], Decimal('1'))
        self.assertEqual(fila['preparacion'], Decimal('1'))
        self.assertEqual(fila['horas_pago'], Decimal('2'))
        self.assertEqual(fila['tarifa'] * fila['horas_pago'], fila['monto'])
        self.assertEqual(fila['estado'], 'Pendiente')

    def test_el_estado_es_por_simulacion(self):
        self.pagar()
        filas = exportacion.filas_exportacion(self.resultado())
        estados = {f['actor']: f['estado'] for f in filas}
        self.assertEqual(estados, {'Actor Pago': 'Pagado', 'Otro Export': 'Pendiente'})

    def test_excel_tiene_resumen_y_detalle_con_los_datos_de_pantalla(self):
        from openpyxl import load_workbook
        r = self.exportar('excel', actor=self.actor.uuid)
        self.assertEqual(r.status_code, 200)
        libro = load_workbook(BytesIO(r.content))
        self.assertEqual(libro.sheetnames, ['Resumen', 'Detalle'])
        detalle = libro['Detalle']
        self.assertEqual([c.value for c in detalle[1]], exportacion.ENCABEZADOS)
        self.assertEqual(detalle['A2'].value, 'Actor Pago')
        self.assertEqual(detalle['L2'].value, 5000.0)
        self.assertEqual(detalle['A3'].value, 'Subtotal Actor Pago')
        self.assertEqual(detalle['A4'].value, 'Total')
        self.assertEqual(detalle['L4'].value, 5000.0)
        valores = [c.value for fila in libro['Resumen'].iter_rows() for c in fila]
        self.assertNotIn('Otro Export', valores)

    def test_pdf_se_genera(self):
        r = self.exportar('pdf')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertIn('reporte_horas_pagos_2026-11.pdf', r['Content-Disposition'])

    def test_exporta_por_trimestre_y_por_semana(self):
        r = self.exportar('excel', tipo='trimestre', trimestre=4, mes='')
        self.assertIn('reporte_horas_pagos_2026-T4.xlsx', r['Content-Disposition'])
        r = self.exportar('pdf', tipo='semana', semana='2026-11-05')
        self.assertIn('reporte_horas_pagos_semana_2026-11-02.pdf', r['Content-Disposition'])

    def test_periodo_sin_datos_no_genera_archivo(self):
        r = self.exportar('pdf', mes=1)
        self.assertEqual(r.status_code, 302)

    def test_formato_invalido_vuelve_al_reporte(self):
        r = self.exportar('word')
        self.assertRedirects(r, reverse('simulactores:reporte_mensual_actores'))
