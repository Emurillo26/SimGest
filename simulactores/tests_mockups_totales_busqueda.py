"""
Mockups del equipo: totales en «Pagos a actores» y buscador en «Mis solicitudes».

Cómo correrlas:  python manage.py test simulactores.tests_mockups_totales_busqueda
"""
import datetime
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from .models import Pago
from .tests import BaseSprint2
from .tests_pagos import BasePagos


class TotalesPagosTests(BasePagos):

    url_lista = reverse('simulactores:pagos_admin')

    def pago(self, actor, mes, monto, estado):
        return Pago.objects.create(
            actor=actor, periodo_mes=mes, periodo_anio=2026, monto_total=Decimal(monto),
            fecha_pago=timezone.localdate(), metodo_pago='Transferencia', referencia=f'F-{mes}-{estado}',
            estado=estado)

    def test_totales_de_pagado_pendiente_y_total_sin_anulados(self):
        otro = self.crear_actor('otro.tot@simgest.com', 'Otro Total')
        self.pago(self.actor, 10, '6750', 'Pagado')
        self.pago(otro, 10, '2250', 'Pendiente')
        self.pago(otro, 9, '9999', 'Anulado')
        r = self.client.get(self.url_lista)
        self.assertContains(r, '₡9.000,00')   # total = pagado + pendiente
        self.assertContains(r, '₡6.750,00')
        self.assertContains(r, '₡2.250,00')
        self.assertNotContains(r, '₡9.999,00</strong>')

    def test_los_totales_respetan_los_filtros(self):
        self.pago(self.actor, 10, '6750', 'Pagado')
        self.pago(self.actor, 11, '1000', 'Pendiente')
        r = self.client.get(self.url_lista, {'mes': 11, 'anio': 2026})
        self.assertContains(r, 'Total del período')
        self.assertContains(r, '<span>Pagado</span><strong>₡0,00</strong>', html=False)
        self.assertContains(r, '<span>Pendiente</span><strong>₡1.000,00</strong>', html=False)


class BuscadorMisSolicitudesTests(BaseSprint2):

    url = reverse('simulactores:mis_solicitudes')

    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)
        self.a = self.crear_solicitud(estado='Pendiente')
        self.a.observaciones = 'Taller de comunicación clínica'
        self.a.save()
        self.b = self.crear_solicitud(estado='Pendiente', hora=13)

    def test_busca_por_folio(self):
        r = self.client.get(self.url, {'q': self.b.numero_solicitud})
        self.assertContains(r, self.b.numero_solicitud)
        self.assertNotContains(r, self.a.numero_solicitud)

    def test_busca_por_palabra_clave(self):
        r = self.client.get(self.url, {'q': 'comunicación'})
        self.assertContains(r, self.a.numero_solicitud)
        self.assertNotContains(r, self.b.numero_solicitud)

    def test_sin_resultados_lo_dice_y_conserva_la_busqueda(self):
        r = self.client.get(self.url, {'q': 'no existe nada así'})
        self.assertContains(r, 'No hay solicitudes que coincidan')
        self.assertContains(r, 'value="no existe nada así"')
