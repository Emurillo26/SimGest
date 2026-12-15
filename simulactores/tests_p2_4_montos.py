"""
P2-4 / D-6: un solo formato de montos, «₡123.500,00», en pantallas, avisos y PDF.

Cómo correrlas:  python manage.py test simulactores.tests_p2_4_montos
"""
from decimal import Decimal

from django.template import Context, Template
from django.test import SimpleTestCase

from .montos import formato_colones
from .reporte_exportacion import _fuentes_pdf


class FormatoColonesTests(SimpleTestCase):

    def test_miles_con_punto_y_decimales_con_coma(self):
        self.assertEqual(formato_colones(Decimal('123500')), '₡123.500,00')
        self.assertEqual(formato_colones(Decimal('99999')), '₡99.999,00')
        self.assertEqual(formato_colones(Decimal('1234567.5')), '₡1.234.567,50')

    def test_montos_chicos_negativos_y_redondeo(self):
        self.assertEqual(formato_colones(0), '₡0,00')
        self.assertEqual(formato_colones(Decimal('950.5')), '₡950,50')
        self.assertEqual(formato_colones(Decimal('-2500')), '-₡2.500,00')
        self.assertEqual(formato_colones(Decimal('10.005')), '₡10,01')

    def test_sin_valor_muestra_raya(self):
        self.assertEqual(formato_colones(None), '—')
        self.assertEqual(formato_colones(''), '—')

    def test_filtro_de_plantilla_usa_el_mismo_formato(self):
        html = Template('{% load simulactores_extras %}{{ m|colones }}').render(Context({'m': Decimal('123500')}))
        self.assertEqual(html, '₡123.500,00')

    def test_pdf_usa_una_fuente_con_el_simbolo_de_colon(self):
        normal, negrita = _fuentes_pdf()
        self.assertEqual((normal, negrita), ('SimGest', 'SimGest-Negrita'))
