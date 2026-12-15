"""
R03: el PDF y el Excel exportados llevan logo, datos de la empresa y número de documento.

Cómo correrlas:  python manage.py test simulactores.tests_r03_encabezado_pdf
"""
import re
from io import BytesIO

from . import reporte_exportacion as exportacion
from .models import Bitacora
from .tests_exportacion_reporte import ExportacionReporteTests


class R03EncabezadoTests(ExportacionReporteTests):

    def test_cada_exportacion_tiene_numero_consecutivo_y_queda_en_bitacora(self):
        self.exportar('pdf')
        self.exportar('excel', actor=self.actor.uuid)
        registros = Bitacora.objects.filter(accion='Exportación de reporte').order_by('pk')
        self.assertEqual(registros.count(), 2)
        numeros = [r.valor_nuevo for r in registros]
        for numero in numeros:
            self.assertRegex(numero, r'^SG-REP-\d{4}-\d{5}$')
        self.assertNotEqual(numeros[0], numeros[1])
        self.assertIn('PDF', registros[0].valor_anterior)
        self.assertIn('Actor Pago', registros[1].valor_anterior)

    def test_excel_trae_empresa_y_numero_de_documento(self):
        from openpyxl import load_workbook
        r = self.exportar('excel')
        hoja = load_workbook(BytesIO(r.content))['Resumen']
        texto = ' '.join(str(c.value) for fila in hoja.iter_rows(max_row=12) for c in fila if c.value)
        self.assertIn('Escénica la Semilla S.A.', texto)
        self.assertIn('simulactorescr.com', texto)
        numero = Bitacora.objects.get(accion='Exportación de reporte').valor_nuevo
        self.assertIn(numero, texto)

    def test_pdf_incluye_el_logo(self):
        r = self.exportar('pdf')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(exportacion.LOGO_PDF.exists())
        self.assertTrue(re.search(rb'/Subtype\s*/Image', r.content))

    def test_datos_de_empresa_se_pueden_cambiar_desde_settings(self):
        with self.settings(SIMGEST_EMPRESA={'telefono': '2222-3333'}):
            datos = exportacion.datos_empresa()
        self.assertEqual(datos['telefono'], '2222-3333')
        self.assertEqual(datos['sitio'], 'simulactorescr.com')

    def test_bitacora_muestra_la_exportacion_con_etiqueta_legible(self):
        from django.urls import reverse
        self.exportar('pdf')
        r = self.client.get(reverse('simulactores:bitacora_actividad'), {'tipo': 'cambio'})
        self.assertContains(r, 'Exportación de reporte')
        self.assertContains(r, 'N.º de documento:')


for _nombre in [n for n in dir(ExportacionReporteTests) if n.startswith('test_')]:
    setattr(R03EncabezadoTests, _nombre, None)
