"""
R05: «Registrar pago» como en la pantalla de referencia de la profesora
(dos pasos, tabla de lo pendiente con su total y botón con el monto).

Cómo correrlas:  python manage.py test simulactores.tests_r05_registrar_pago
"""
from .models import Pago
from .tests_pagos import BasePagos


class R05RegistrarPagoTests(BasePagos):

    def consultar(self):
        return self.client.post(self.url, self.datos(accion='calcular', monto=''))

    def test_pantalla_en_dos_pasos_con_ruta(self):
        r = self.client.get(self.url)
        self.assertContains(r, '1. Consultar lo pendiente')
        self.assertContains(r, '2. Datos del pago')
        self.assertContains(r, 'Pagos a actores</a><span aria-hidden="true">›</span><span>Registrar pago')

    def test_lo_pendiente_sale_en_tabla_con_total_y_tarifa(self):
        a1 = self.ejecutada(hora=9)
        a2 = self.ejecutada(hora=13)
        r = self.consultar()
        self.assertContains(r, 'Simulaciones ejecutadas en noviembre')
        self.assertContains(r, 'Tarifa vigente en cada fecha: ₡2.500,00 por hora')
        self.assertContains(r, a1.solicitud.numero_solicitud)
        self.assertContains(r, a2.solicitud.numero_solicitud)
        self.assertContains(r, 'Total del período')
        self.assertContains(r, '4 h')            # (1 + 1) + (1 + 1) horas pagables
        self.assertContains(r, '₡10.000,00')
        self.assertFalse(Pago.objects.exists())

    def test_boton_repite_el_monto_a_registrar(self):
        self.ejecutada()
        r = self.consultar()
        self.assertContains(r, 'Registrar pago de ₡5.000,00')

    def test_sin_pendientes_lo_dice_sin_tabla(self):
        r = self.consultar()
        self.assertContains(r, 'no tiene monto pendiente')
        self.assertNotContains(r, 'Total del período')

    def test_modificar_pago_no_muestra_los_pasos(self):
        pago = self.pago_registrado()
        from django.urls import reverse
        r = self.client.get(reverse('simulactores:editar_pago', args=[pago.uuid]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, '1. Consultar lo pendiente')
        self.assertContains(r, 'Guardar cambios')
