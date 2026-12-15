"""T09: registrar, ya pasada la simulación, qué actor la realizó.

Cómo correrlas:  python manage.py test simulactores.tests_asignacion_posterior
"""
import datetime
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from . import pagos_service
from .asignacion_posterior import puede_registrar_posterior, simulacion_terminada
from .models import Asignacion, Bitacora, Solicitud
from .tests_asignacion import BaseAsignacion

AYER = timezone.localdate() - datetime.timedelta(days=1)


class T09RegistrarActorPosteriorTests(BaseAsignacion):

    def setUp(self):
        super().setUp()
        # Simulación de ayer (9:00 a 10:00), Aprobada, que se quedó sin actor (D-5: «Requiere atención»).
        self.pasada = self.crear_solicitud(estado='Aprobada', fecha=AYER, escenario=self.escenario)

    def url(self, solicitud=None):
        return reverse('simulactores:registrar_actor_posterior', args=[(solicitud or self.pasada).uuid])

    def registrar(self, actor=None, solicitud=None, **extra):
        datos = {'actor': (actor or self.actor).uuid, 'hora_inicio': '09:00', 'hora_fin': '10:00'}
        datos.update(extra)
        return self.client.post(self.url(solicitud), datos, follow=True)

    # --- Pantalla -------------------------------------------------------------

    def test_el_detalle_ofrece_registrar_actor_en_simulacion_pasada(self):
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.pasada.uuid]))
        self.assertContains(r, 'Registrar actor que la realizó')

    def test_el_detalle_no_lo_ofrece_en_simulacion_futura(self):
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.solicitud.uuid]))
        self.assertNotContains(r, 'Registrar actor que la realizó')

    def test_la_pantalla_lista_actores_aunque_no_tengan_disponibilidad(self):
        sin_disp = self.crear_actor('sindisp@simgest.com', 'Actor Sin Disponibilidad', disponible=False)
        r = self.client.get(self.url())
        self.assertContains(r, 'Actor Uno')
        self.assertContains(r, sin_disp.usuario.nombre)
        self.assertContains(r, 'value="09:00"')

    # --- Registro -------------------------------------------------------------

    def test_registra_la_asignacion_como_ejecutada_y_completa_la_solicitud(self):
        r = self.registrar(hora_inicio='09:00', hora_fin='11:30')
        self.assertContains(r, 'Sus horas ya cuentan')
        a = Asignacion.objects.get(solicitud=self.pasada, actor=self.actor)
        self.assertEqual(a.estado, 'Ejecutada')
        self.assertEqual(a.hora_inicio_real, datetime.time(9))
        self.assertEqual(a.hora_fin_real, datetime.time(11, 30))
        self.pasada.refresh_from_db()
        self.assertEqual(self.pasada.estado, 'Completada')

    def test_las_horas_cuentan_en_el_reporte_de_pagos_del_mes(self):
        self.registrar()
        reporte = pagos_service.reporte_periodo(AYER, AYER, actor=self.actor)
        self.assertEqual(reporte['filas'][0]['horas'], Decimal('1'))
        total, filas = pagos_service.monto_pendiente(self.actor, AYER.month, AYER.year)
        self.assertEqual(len(filas), 1)
        self.assertGreater(total, 0)

    def test_las_horas_aparecen_en_el_panel_del_actor(self):
        # Simulación de hoy de 0:00 a 1:00, para que caiga en el mes actual del panel.
        de_hoy = self.crear_solicitud(estado='Aprobada', fecha=timezone.localdate(), hora=0,
                                      escenario=self.escenario)
        if not simulacion_terminada(de_hoy):
            self.skipTest('Todavía no es la 1:00 a. m.; la simulación de prueba no ha terminado.')
        self.registrar(solicitud=de_hoy, hora_inicio='00:00', hora_fin='01:00')
        self.client.force_login(self.actor.usuario)
        r = self.client.get(reverse('simulactores:dashboard_actor'))
        self.assertEqual(r.context['horas_mes'], Decimal('1'))

    def test_notifica_al_actor_y_queda_en_la_bitacora(self):
        self.registrar()
        self.assertTrue(self.actor.usuario.notificaciones.filter(
            mensaje__contains='Registramos tu participación').exists())
        self.assertTrue(Bitacora.objects.filter(
            accion='Actor registrado después de la simulación',
            campo_modificado='actor_registrado_posterior', valor_nuevo='Actor Uno').exists())

    def test_con_dos_actores_la_solicitud_sigue_abierta_hasta_registrar_ambos(self):
        self.pasada.cantidad_interpretes = 2
        self.pasada.save()
        otro = self.crear_actor('dos@simgest.com', 'Actor Dos')
        self.registrar()
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[self.pasada.uuid]))
        self.assertContains(r, 'Registrar actor que la realizó')
        self.registrar(actor=otro)
        self.assertEqual(Asignacion.objects.filter(solicitud=self.pasada, estado='Ejecutada').count(), 2)
        r = self.client.get(self.url(), follow=True)
        self.assertContains(r, 'Solo se puede registrar')

    # --- Reglas ---------------------------------------------------------------

    def test_no_se_puede_en_una_simulacion_futura(self):
        r = self.registrar(solicitud=self.solicitud)
        self.assertContains(r, 'Solo se puede registrar')
        self.assertFalse(Asignacion.objects.filter(solicitud=self.solicitud).exists())

    def test_no_se_puede_en_una_solicitud_cancelada(self):
        self.pasada.estado = 'Cancelada'
        self.pasada.motivo_cancelacion = 'El cliente desistió'
        self.pasada.save()
        self.registrar()
        self.assertFalse(Asignacion.objects.filter(solicitud=self.pasada).exists())

    def test_si_se_puede_en_una_solicitud_aprobada_asignada_o_confirmada(self):
        for hora, estado in enumerate(('Aprobada', 'Actor Asignado', 'Confirmada'), start=11):
            s = self.crear_solicitud(estado=estado, fecha=AYER, hora=hora, escenario=self.escenario)
            self.assertTrue(puede_registrar_posterior(s), estado)
            self.registrar(solicitud=s, hora_inicio=f'{hora}:00', hora_fin=f'{hora + 1}:00')
            s.refresh_from_db()
            self.assertEqual(s.estado, 'Completada', estado)
            self.assertTrue(Asignacion.objects.filter(solicitud=s, estado='Ejecutada').exists(), estado)

    def test_p2_1_no_se_puede_en_pendiente_en_revision_ni_cerrada_automaticamente(self):
        # SIM-2026-0005 de la profesora: Pendiente con fecha pasada ofrecía «Registrar actor que la realizó».
        cerrada = self.crear_solicitud(estado='Cancelada', fecha=AYER, hora=12, escenario=self.escenario)
        cerrada.motivo_cancelacion = Solicitud.MOTIVO_CIERRE_AUTOMATICO
        cerrada.save()
        for s in (self.crear_solicitud(estado='Pendiente', fecha=AYER, hora=13),
                  self.crear_solicitud(estado='En Revisión', fecha=AYER, hora=14),
                  cerrada):
            self.assertFalse(puede_registrar_posterior(s), s.estado)
            detalle = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[s.uuid]))
            self.assertNotContains(detalle, 'Registrar actor que la realizó')
            r = self.registrar(solicitud=s, hora_inicio='09:00', hora_fin='10:00')
            self.assertContains(r, 'Solo se puede registrar')
            self.assertFalse(Asignacion.objects.filter(solicitud=s).exists(), s.estado)

    def test_hoy_solo_se_puede_despues_de_la_hora_de_fin(self):
        hoy = timezone.localdate()
        de_hoy = self.crear_solicitud(estado='Aprobada', fecha=hoy, hora=9, escenario=self.escenario)  # 9-10
        a_las = lambda h, m=0: timezone.make_aware(datetime.datetime.combine(hoy, datetime.time(h, m)))
        self.assertFalse(simulacion_terminada(de_hoy, ahora=a_las(9, 30)))
        self.assertTrue(simulacion_terminada(de_hoy, ahora=a_las(10)))

    def test_hora_de_fin_anterior_al_inicio_se_rechaza(self):
        r = self.registrar(hora_inicio='10:00', hora_fin='09:00')
        self.assertContains(r, 'posterior a la hora de inicio')
        self.assertFalse(Asignacion.objects.filter(solicitud=self.pasada).exists())

    def test_no_se_puede_registrar_dos_veces_al_mismo_actor(self):
        self.pasada.cantidad_interpretes = 2
        self.pasada.save()
        self.registrar()
        r = self.registrar()
        self.assertContains(r, 'ya está registrado')
        self.assertEqual(Asignacion.objects.filter(solicitud=self.pasada).count(), 1)

    def test_actor_con_otra_simulacion_a_la_misma_hora_se_rechaza(self):
        otra = self.crear_solicitud(estado='Completada', fecha=AYER, escenario=self.escenario)
        Asignacion.objects.create(solicitud=otra, actor=self.actor, estado='Ejecutada')
        r = self.registrar()
        self.assertContains(r, otra.numero_solicitud)
        self.assertFalse(Asignacion.objects.filter(solicitud=self.pasada).exists())

    def test_una_simulacion_aprobada_ya_pasada_tambien_se_puede(self):
        aprobada = self.crear_solicitud(estado='Aprobada', fecha=AYER, hora=14, escenario=self.escenario)
        self.registrar(solicitud=aprobada, hora_inicio='14:00', hora_fin='15:00')
        aprobada.refresh_from_db()
        self.assertEqual(aprobada.estado, Solicitud.Estado.COMPLETADA)

    def test_solo_el_administrador_puede_registrar(self):
        self.client.force_login(self.cliente)
        r = self.client.post(self.url(), {'actor': self.actor.uuid})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Asignacion.objects.filter(solicitud=self.pasada).exists())
