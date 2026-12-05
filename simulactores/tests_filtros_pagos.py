"""HU-44: filtros de los reportes de pagos por actor, período y estado."""
from django.urls import reverse

from .models import Pago
from .tests_pagos import BasePagos


class HU44FiltrosPagosTests(BasePagos):

    url_listado = reverse('simulactores:pagos_admin')

    def setUp(self):
        super().setUp()
        self.otro = self.crear_actor('otro.filtro@simgest.com', 'Otro Filtro')
        self.p1 = Pago.objects.create(actor=self.actor, periodo_mes=10, periodo_anio=2026,
                                      monto_total=5000, estado='Pagado')
        self.p2 = Pago.objects.create(actor=self.actor, periodo_mes=11, periodo_anio=2026,
                                      monto_total=6000, estado='Pendiente')
        self.p3 = Pago.objects.create(actor=self.otro, periodo_mes=11, periodo_anio=2026,
                                      monto_total=7000, estado='Pagado')

    def listado(self, **filtros):
        r = self.client.get(self.url_listado, filtros)
        return r, set(p.pk for p in r.context['pagos'])

    def test_filtro_por_actor(self):
        _, ids = self.listado(actor=self.actor.uuid)
        self.assertEqual(ids, {self.p1.pk, self.p2.pk})

    def test_filtro_por_estado(self):
        _, ids = self.listado(estado='Pendiente')
        self.assertEqual(ids, {self.p2.pk})
        _, ids = self.listado(estado='Pagado')
        self.assertEqual(ids, {self.p1.pk, self.p3.pk})

    def test_filtro_por_periodo(self):
        _, ids = self.listado(mes=11, anio=2026)
        self.assertEqual(ids, {self.p2.pk, self.p3.pk})

    def test_filtros_combinados(self):
        _, ids = self.listado(actor=self.otro.uuid, estado='Pagado', mes=11)
        self.assertEqual(ids, {self.p3.pk})

    def test_estado_invalido_se_ignora(self):
        _, ids = self.listado(estado='Cualquiera')
        self.assertEqual(len(ids), 3)

    def test_sin_coincidencias_muestra_mensaje(self):
        r, ids = self.listado(actor=self.otro.uuid, estado='Pendiente')
        self.assertEqual(ids, set())
        self.assertContains(r, 'No se encontraron registros')
        self.assertNotContains(r, 'No hay pagos registrados')

    def test_el_estado_queda_seleccionado(self):
        r, _ = self.listado(estado='Pagado')
        self.assertContains(r, '<option value="Pagado" selected>')

    def test_reporte_mensual_filtrado_por_actor(self):
        self.ejecutada()
        self.ejecutada(actor=self.otro)
        url = reverse('simulactores:reporte_mensual_actores')
        r = self.client.get(url, {'mes': 11, 'anio': 2026, 'actor': self.otro.uuid})
        self.assertEqual([f['actor'] for f in r.context['resultado']['filas']], [self.otro])
        self.assertEqual(str(r.context['resultado']['total_monto']), '5000.00')

    def test_reporte_mensual_sin_coincidencias_para_el_actor(self):
        self.ejecutada()
        url = reverse('simulactores:reporte_mensual_actores')
        r = self.client.get(url, {'mes': 11, 'anio': 2026, 'actor': self.otro.uuid})
        self.assertContains(r, 'No se encontraron registros')
