"""HU-42: detalle de horas de cada actor en el reporte mensual."""
import uuid
import datetime
from decimal import Decimal

from django.urls import reverse

from .models import Rol, Usuario
from .tests_pagos import BasePagos


class HU42DetalleHorasTests(BasePagos):

    def url(self, actor=None, mes=11, anio=2026):
        base = reverse('simulactores:detalle_horas_actor', args=[(actor or self.actor).uuid])
        return f'{base}?mes={mes}&anio={anio}'

    def test_muestra_cada_simulacion_con_sus_datos(self):
        a = self.ejecutada(hora=9)
        r = self.client.get(self.url())
        self.assertEqual(r.status_code, 200)
        for texto in (a.solicitud.numero_solicitud, '05/11/2026', '9:00 a.m.', '10:00 a.m.',
                      '1,00 h', '₡2.500,00', '₡5.000,00'):
            self.assertContains(r, texto)

    def test_usa_las_horas_reales_si_existen(self):
        a = self.ejecutada(hora=9)
        a.hora_inicio_real, a.hora_fin_real = datetime.time(9, 15), datetime.time(10, 45)
        a.save()
        r = self.client.get(self.url())
        self.assertContains(r, '9:15 a.m.')
        self.assertContains(r, '10:45 a.m.')
        self.assertContains(r, '1,50 h')

    def test_suma_horas_y_usa_la_tarifa_vigente_en_cada_fecha(self):
        self.ejecutada(fecha=datetime.date(2026, 11, 3), hora=9)
        cara = self.ejecutada(fecha=datetime.date(2026, 11, 20), hora=14)
        cara.solicitud.tarifa_hora = Decimal('3000')
        cara.solicitud.save()

        r = self.client.get(self.url())
        self.assertEqual(r.context['total_horas'], Decimal('2'))
        self.assertEqual(r.context['total_monto'], Decimal('11000.00'))
        self.assertContains(r, '₡2.500,00')
        self.assertContains(r, '₡3.000,00')
        self.assertContains(r, '₡11.000,00')

    def test_solo_incluye_al_actor_y_el_periodo(self):
        otro = self.crear_actor('otro.detalle@simgest.com', 'Otro Actor')
        self.ejecutada(actor=otro)
        self.ejecutada(fecha=datetime.date(2026, 10, 5))
        self.ejecutada(estado='Aceptada')
        r = self.client.get(self.url())
        self.assertEqual(len(r.context['filas']), 0)
        self.assertContains(r, 'Sin simulaciones ejecutadas')

    def test_es_solo_lectura(self):
        self.ejecutada()
        r = self.client.get(self.url())
        self.assertNotContains(r, '<form')
        self.assertNotContains(r, '<input')
        self.assertEqual(self.client.post(self.url(), {'monto': '1'}).status_code, 405)

    def test_el_reporte_enlaza_al_detalle(self):
        self.ejecutada()
        r = self.client.get(reverse('simulactores:reporte_mensual_actores') + '?mes=11&anio=2026')
        self.assertContains(r, 'Ver detalle')
        self.assertContains(r, reverse('simulactores:detalle_horas_actor', args=[self.actor.uuid]))

    def test_periodo_invalido_vuelve_al_reporte(self):
        r = self.client.get(self.url(mes=13))
        self.assertRedirects(r, reverse('simulactores:reporte_mensual_actores'))

    def test_actor_inexistente_da_404(self):
        r = self.client.get(reverse('simulactores:detalle_horas_actor', args=[uuid.uuid4()]) + '?mes=11&anio=2026')
        self.assertEqual(r.status_code, 404)

    def test_el_contador_puede_verlo_y_el_actor_no(self):
        rol, _ = Rol.objects.get_or_create(nombre='Contador')
        contador = Usuario.objects.create_user(
            email='conta.detalle@simgest.com', password='Conta123!',
            nombre='Contador', rol=rol, estado='Activo')
        self.client.force_login(contador)
        self.assertEqual(self.client.get(self.url()).status_code, 200)
        self.client.force_login(self.actor.usuario)
        self.assertEqual(self.client.get(self.url()).status_code, 403)