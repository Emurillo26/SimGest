"""
M04: los pagos hablan de «N.º de factura», no de «Referencia».

Cómo correrlas:  python manage.py test simulactores.tests_m04_factura
"""
from django.urls import reverse

from .reporte_exportacion import ENCABEZADOS_DIFERENCIAS
from .tests import BaseSprint2


class M04NumeroDeFacturaTests(BaseSprint2):

    def test_listado_de_pagos_dice_numero_de_factura(self):
        r = self.client.get(reverse('simulactores:pagos_admin'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'su número de factura')
        self.assertNotContains(r, 'Referencia')

    def test_formulario_de_pago_dice_numero_de_factura(self):
        r = self.client.get(reverse('simulactores:registrar_pago'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'N.º de factura')
        self.assertNotContains(r, '>Referencia<')

    def test_exportacion_usa_numero_de_factura(self):
        self.assertIn('N.º de factura', ENCABEZADOS_DIFERENCIAS)
        self.assertNotIn('Referencia', ENCABEZADOS_DIFERENCIAS)
