"""M06: en el panel del actor cada mes de horas se abre con el detalle de cada simulación."""
import datetime
from decimal import Decimal

from django.urls import reverse

from .models import Escuela
from .tests_pagos import BasePagos


class M06PanelActorHorasTests(BasePagos):

    def setUp(self):
        super().setUp()
        self.a1 = self.ejecutada(fecha=datetime.date(2026, 11, 5), hora=9)
        self.a1.solicitud.escuela = Escuela.objects.create(nombre='Escuela de Enfermería')
        self.a1.solicitud.save()
        self.a2 = self.ejecutada(fecha=datetime.date(2026, 11, 20), hora=14)
        self.a3 = self.ejecutada(fecha=datetime.date(2026, 10, 8), hora=8)
        self.client.force_login(self.actor.usuario)

    def panel(self):
        return self.client.get(reverse('simulactores:dashboard_actor'))

    def test_agrupa_por_mes_del_mas_reciente_al_mas_viejo(self):
        meses = self.panel().context['meses_horas']
        self.assertEqual([m['etiqueta'] for m in meses], ['Noviembre 2026', 'Octubre 2026'])
        self.assertEqual(len(meses[0]['simulaciones']), 2)

    def test_cada_fila_trae_simulacion_escuela_fecha_y_horas(self):
        r = self.panel()
        self.assertContains(r, '<details class="mes-horas"', count=2)
        self.assertContains(r, self.a1.solicitud.numero_solicitud)
        self.assertContains(r, 'Escuela de Enfermería')
        self.assertContains(r, '05/11/2026')
        self.assertContains(r, '09:00 - 10:00')

    def test_el_resumen_suma_lo_mismo_que_los_meses(self):
        r = self.panel()
        meses = r.context['meses_horas']
        self.assertEqual(sum(m['horas'] for m in meses), r.context['horas_total'])
        self.assertEqual(sum(m['monto'] for m in meses), r.context['pagado'] + r.context['por_cobrar'])
        self.assertEqual(r.context['horas_pago_total'], Decimal('6'))

    def test_estado_del_mes_segun_los_pagos(self):
        self.client.force_login(self.admin)
        self.pagar(monto='10000.00')   # paga noviembre
        self.client.force_login(self.actor.usuario)
        meses = {m['etiqueta']: m for m in self.panel().context['meses_horas']}
        self.assertEqual(meses['Noviembre 2026']['estado'], 'Pagado')
        self.assertEqual(meses['Octubre 2026']['estado'], 'Pendiente')

    def test_solo_ve_sus_horas(self):
        otro = self.crear_actor('otro.m06@simgest.com', 'Otro M06')
        self.ejecutada(actor=otro)
        meses = self.panel().context['meses_horas']
        self.assertEqual(sum(len(m['simulaciones']) for m in meses), 3)
