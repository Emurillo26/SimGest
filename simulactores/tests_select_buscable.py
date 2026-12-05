"""Buscador dentro del filtro de actor en pagos y reportes."""
from django.urls import reverse

from .tests_pagos import BasePagos


class SelectBuscableTests(BasePagos):

    def test_los_filtros_de_actor_tienen_buscador(self):
        for nombre in ('pagos_admin', 'reporte_mensual_actores', 'registrar_pago', 'consulta_pagos'):
            r = self.client.get(reverse(f'simulactores:{nombre}'))
            self.assertContains(r, 'data-buscable', msg_prefix=nombre)
            self.assertContains(r, 'select_buscable.js', msg_prefix=nombre)

    def test_el_filtro_sigue_enviando_el_actor(self):
        self.ejecutada()
        otro = self.crear_actor('otro.buscable@simgest.com', 'Otro Buscable')
        self.ejecutada(actor=otro)
        r = self.client.get(reverse('simulactores:reporte_mensual_actores'),
                            {'mes': 11, 'anio': 2026, 'actor': otro.uuid})
        self.assertEqual([f['actor'] for f in r.context['resultado']['filas']], [otro])

    def test_los_campos_de_anio_usan_la_rueda(self):
        for nombre in ('pagos_admin', 'reporte_mensual_actores', 'registrar_pago', 'consulta_pagos'):
            r = self.client.get(reverse(f'simulactores:{nombre}'))
            self.assertContains(r, 'data-anio', msg_prefix=nombre)
            self.assertContains(r, 'selector_anio.js', msg_prefix=nombre)
