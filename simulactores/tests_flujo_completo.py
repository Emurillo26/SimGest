"""Flujo completo: de la solicitud aprobada hasta las horas del actor y el pago.

Al marcar la solicitud como «Completada», las participaciones confirmadas pasan a
«Ejecutada»; si no, las horas nunca llegaban al panel del actor, al reporte ni a pagos.
"""
import datetime
from decimal import Decimal

from django.urls import reverse

from . import pagos_service
from .models import Asignacion, Bitacora, Solicitud
from .tests_asignacion import BaseAsignacion


class FlujoCompletoTests(BaseAsignacion):

    def llevar_a_completada(self):
        s = self.solicitud
        self.client.post(self.url_asignar(), {'actor': self.actor.uuid})
        self.client.force_login(self.actor.usuario)
        self.client.post(reverse('simulactores:confirmar_participacion', args=[s.uuid]))
        self.client.force_login(self.admin)
        self.client.post(reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]), {'estado': 'Confirmada'})
        self.fecha = datetime.date.today() - datetime.timedelta(days=2)
        Solicitud.objects.filter(pk=s.pk).update(fecha_evento=self.fecha)
        self.client.post(reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]), {'estado': 'Completada'})
        s.refresh_from_db()
        return s, Asignacion.objects.get(solicitud=s, actor=self.actor)

    def test_completar_deja_la_participacion_ejecutada(self):
        s, a = self.llevar_a_completada()
        self.assertEqual(s.estado, 'Completada')
        self.assertEqual(a.estado, 'Ejecutada')
        self.assertEqual((a.hora_inicio_real, a.hora_fin_real), (s.hora_inicio, s.hora_fin))
        self.assertTrue(Bitacora.objects.filter(campo_modificado='asignaciones_ejecutadas').exists())

    def test_las_horas_llegan_al_panel_del_actor(self):
        s, a = self.llevar_a_completada()
        self.client.force_login(self.actor.usuario)
        r = self.client.get(reverse('simulactores:dashboard_actor'))
        horas = pagos_service.desglose_asignacion(a)['horas']
        self.assertGreater(horas, 0)
        self.assertEqual(r.context['horas_total'], horas)
        self.assertEqual(len(r.context['meses_horas']), 1)

    def test_y_quedan_pendientes_de_pago_en_el_reporte(self):
        s, a = self.llevar_a_completada()
        total, filas = pagos_service.monto_pendiente(self.actor, self.fecha.month, self.fecha.year)
        self.assertEqual([x for x, _ in filas], [a])
        self.assertGreater(total, Decimal('0'))
        reporte = pagos_service.reporte_mensual(self.fecha.month, self.fecha.year)
        self.assertEqual(reporte['participaciones'], 1)

    def test_cancelar_no_las_ejecuta(self):
        s = self.solicitud
        self.client.post(self.url_asignar(), {'actor': self.actor.uuid})
        self.client.post(reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]),
                         {'estado': 'Cancelada', 'motivo': 'Prueba'})
        self.assertEqual(Asignacion.objects.get(solicitud=s).estado, 'Cancelada')


class CompletarSoloCuandoTerminoTests(BaseAsignacion):

    def test_no_se_completa_antes_de_la_hora_de_fin(self):
        from unittest import mock
        from django.utils import timezone
        s = self.solicitud
        hoy = timezone.localdate()
        Solicitud.objects.filter(pk=s.pk).update(
            estado='Confirmada', fecha_evento=hoy,
            hora_inicio=datetime.time(9), hora_fin=datetime.time(11))
        s.refresh_from_db()
        a_las_10 = timezone.make_aware(datetime.datetime.combine(hoy, datetime.time(10)))
        with mock.patch('django.utils.timezone.localtime', return_value=a_las_10):
            self.assertIn('todavía no termina', s.motivo_no_puede_pasar_a('Completada'))
        a_las_12 = timezone.make_aware(datetime.datetime.combine(hoy, datetime.time(12)))
        with mock.patch('django.utils.timezone.localtime', return_value=a_las_12):
            self.assertIsNone(s.motivo_no_puede_pasar_a('Completada'))


class ArregloCompletadasViejasTests(BaseAsignacion):

    def test_la_migracion_pasa_a_ejecutada_las_confirmadas_de_completadas(self):
        from importlib import import_module
        from django.apps import apps
        migracion = import_module('simulactores.migrations.0021_ejecutar_participaciones_de_completadas')
        s = self.solicitud
        vieja = Asignacion.objects.create(solicitud=s, actor=self.actor, estado='Confirmada')
        otra = self.crear_solicitud(estado='Confirmada', escenario=self.escenario)
        vigente = Asignacion.objects.create(solicitud=otra, actor=self.actor, estado='Confirmada')
        Solicitud.objects.filter(pk=s.pk).update(estado='Completada')
        migracion.ejecutar_confirmadas(apps, None)
        vieja.refresh_from_db(); vigente.refresh_from_db()
        self.assertEqual(vieja.estado, 'Ejecutada')
        self.assertEqual(vieja.hora_inicio_real, s.hora_inicio)
        self.assertEqual(vigente.estado, 'Confirmada')
