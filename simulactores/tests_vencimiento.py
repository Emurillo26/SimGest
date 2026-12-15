"""Regla D-5: Pendiente y En Revisión se cierran como «Cancelada» al terminar la hora del evento; las Aprobadas,
con Actor Asignado o Confirmadas quedan «Requieren atención» (C-1 / M09: no existe «Vencida»)."""
import datetime
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Bitacora, Notificacion, Rol, Solicitud, Usuario
from .tests import BaseSprint2
from .vencimiento import cerrar_vencidas


class VencimientoTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.pasada = timezone.localdate() - datetime.timedelta(days=3)
        self.futura = timezone.localdate() + datetime.timedelta(days=10)

    def test_pendiente_y_en_revision_con_fecha_pasada_se_cierran(self):
        ids = [self.crear_solicitud(estado=e, fecha=self.pasada, hora=h).pk
               for h, e in enumerate(('Pendiente', 'En Revisión'), start=8)]
        self.assertEqual(cerrar_vencidas(), 2)
        self.assertEqual(set(Solicitud.objects.filter(pk__in=ids).values_list('estado', flat=True)), {'Cancelada'})
        self.assertEqual(set(Solicitud.objects.filter(pk__in=ids).values_list('motivo_cancelacion', flat=True)),
                         {Solicitud.MOTIVO_CIERRE_AUTOMATICO})

    def test_aprobada_asignada_y_confirmada_no_se_cancelan_solas_y_requieren_atencion(self):
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email='ra@simgest.com', password='Actor123!', nombre='Actor R',
                                        rol=rol, estado='Activo')
        actor = Actor.objects.create(usuario=u)
        for h, e in enumerate(('Aprobada', 'Actor Asignado', 'Confirmada'), start=8):
            s = self.crear_solicitud(estado=e, fecha=self.pasada, hora=h)
            if e != 'Aprobada':
                Asignacion.objects.create(solicitud=s, actor=actor, estado='Pendiente' if e == 'Actor Asignado' else 'Confirmada')
        self.assertEqual(cerrar_vencidas(), 0)
        self.assertEqual(sorted(Solicitud.objects.values_list('estado', flat=True)),
                         ['Actor Asignado', 'Aprobada', 'Confirmada'])
        self.assertTrue(all(x.requiere_atencion() for x in Solicitud.objects.all()))
        r = self.client.get(reverse('simulactores:solicitudes_admin'))
        self.assertContains(r, 'Requiere atención')

    def test_p1_4_se_cierra_al_terminar_la_hora_del_evento_no_al_dia_siguiente(self):
        """SIM-2026-0005: de 9:00 a 11:00 y a las 17:00 seguía Pendiente."""
        hoy = timezone.localdate()
        s = self.crear_solicitud(estado='Pendiente', fecha=hoy, hora=9)
        Solicitud.objects.filter(pk=s.pk).update(hora_fin=datetime.time(11, 0))
        a_las = lambda h, m=0: timezone.make_aware(datetime.datetime.combine(hoy, datetime.time(h, m)))
        with mock.patch('django.utils.timezone.localtime', return_value=a_las(10, 59)):
            self.assertEqual(cerrar_vencidas(), 0)
        s.refresh_from_db(); self.assertEqual(s.estado, 'Pendiente')
        with mock.patch('django.utils.timezone.localtime', return_value=a_las(11, 0)):
            self.assertEqual(cerrar_vencidas(), 1)
        s.refresh_from_db(); self.assertEqual(s.estado, 'Cancelada')

    def test_p1_6_sin_actor_vigente_vuelve_a_aprobada(self):
        """SIM-2026-0001 y 0002: todos sus actores rechazados y seguían en un estado activo."""
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email='rb@simgest.com', password='Actor123!', nombre='Actor B',
                                        rol=rol, estado='Activo')
        actor = Actor.objects.create(usuario=u)
        for e in ('Actor Asignado', 'Confirmada'):
            s = self.crear_solicitud(estado=e, fecha=self.futura, hora=8 if e == 'Confirmada' else 10)
            Asignacion.objects.create(solicitud=s, actor=actor, estado='Rechazada')
        con_actor = self.crear_solicitud(estado='Actor Asignado', fecha=self.futura, hora=12)
        Asignacion.objects.create(solicitud=con_actor, actor=actor, estado='Pendiente')
        cerrar_vencidas()
        self.assertEqual(sorted(Solicitud.objects.values_list('estado', flat=True)),
                         ['Actor Asignado', 'Aprobada', 'Aprobada'])
        self.assertTrue(Bitacora.objects.filter(accion__contains='devuelta a Aprobada').exists())

    def test_las_de_fecha_futura_u_hoy_no_se_tocan(self):
        hoy = self.crear_solicitud(estado='Pendiente', fecha=timezone.localdate(), hora=8)
        fut = self.crear_solicitud(estado='Aprobada', fecha=self.futura, hora=9)
        a_las_7 = timezone.make_aware(datetime.datetime.combine(timezone.localdate(), datetime.time(7, 0)))
        with mock.patch('django.utils.timezone.localtime', return_value=a_las_7):
            self.assertEqual(cerrar_vencidas(), 0)
        hoy.refresh_from_db(); fut.refresh_from_db()
        self.assertEqual((hoy.estado, fut.estado), ('Pendiente', 'Aprobada'))

    def test_las_ya_asignadas_o_cerradas_no_se_tocan(self):
        for e in ('Completada', 'Cancelada'):
            self.crear_solicitud(estado=e, fecha=self.pasada, hora=8 + len(e) % 5)
        self.assertEqual(cerrar_vencidas(), 0)

    def test_cerrar_libera_actores_apartados_y_avisa(self):
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email='a@simgest.com', password='Actor123!', nombre='Actor A',
                                        rol=rol, estado='Activo')
        actor = Actor.objects.create(usuario=u)
        s = self.crear_solicitud(estado='En Revisión', fecha=self.pasada)
        a = Asignacion.objects.create(solicitud=s, actor=actor, estado='Pendiente')
        mail.outbox.clear(); Notificacion.objects.all().delete()
        cerrar_vencidas()
        a.refresh_from_db(); s.refresh_from_db()
        self.assertEqual((s.estado, a.estado), ('Cancelada', 'Cancelada'))
        self.assertTrue(Notificacion.objects.filter(usuario=self.cliente, mensaje__contains='se cerró como cancelada').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=u, mensaje__contains='Ya no debes asistir').exists())

    def test_queda_en_bitacora(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        cerrar_vencidas()
        self.assertTrue(Bitacora.objects.filter(accion='Solicitud cerrada automáticamente al terminar la hora del evento',
                                                valor_nuevo='Cancelada').exists())

    def test_es_idempotente(self):
        self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        self.assertEqual(cerrar_vencidas(), 1)
        self.assertEqual(cerrar_vencidas(), 0)

    def test_una_cerrada_no_admite_cambios_de_estado(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        cerrar_vencidas()
        for destino in ('Pendiente', 'En Revisión', 'Aprobada', 'Cancelada'):
            self.client.post(reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]),
                             {'estado': destino, 'motivo': 'x'})
            s.refresh_from_db()
            self.assertEqual(s.estado, 'Cancelada', destino)

    def test_el_listado_del_administrador_las_cierra_al_abrirlo(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        r = self.client.get(reverse('simulactores:solicitudes_admin'))
        self.assertEqual(r.status_code, 200)
        s.refresh_from_db()
        self.assertEqual(s.estado, 'Cancelada')

    def test_el_cliente_la_ve_en_su_historial_y_no_como_activa(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        self.client.force_login(self.cliente)
        r = self.client.get(reverse('simulactores:dashboard_cliente'))
        self.assertEqual(len(r.context['solicitudes']), 0)
        self.assertNotIn('vencidas', r.context['resumen'])
        h = self.client.get(reverse('simulactores:historial_solicitudes'), {'estado': 'Cancelada'})
        self.assertEqual([x.pk for x in h.context['solicitudes']], [s.pk])
        self.assertNotContains(h, 'Vencidas')
        d = self.client.get(reverse('simulactores:detalle_solicitud', args=[s.uuid]))
        self.assertContains(d, 'Cerrada automáticamente')

    def test_el_estado_vencida_ya_no_existe(self):
        self.assertNotIn('Vencida', [e.value for e in Solicitud.Estado])
        self.assertFalse(hasattr(Solicitud.Estado, 'VENCIDA'))

    def test_la_migracion_convierte_las_vencidas_en_canceladas(self):
        import importlib
        from django.apps import apps
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        Solicitud.objects.filter(pk=s.pk).update(estado='Vencida')
        mig = importlib.import_module('simulactores.migrations.0019_quitar_estado_vencida')
        mig.vencidas_a_canceladas(apps, None)
        s.refresh_from_db()
        self.assertEqual((s.estado, s.motivo_cancelacion), ('Cancelada', Solicitud.MOTIVO_CIERRE_AUTOMATICO))

    def test_a_una_cerrada_automaticamente_no_se_le_registra_actor(self):
        """P2-1: se corrigió la excepción de C-1; solo Aprobada, Actor Asignado y Confirmada."""
        from . import asignacion_posterior
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        cerrar_vencidas()
        s.refresh_from_db()
        self.assertTrue(s.cerrada_automaticamente())
        self.assertFalse(asignacion_posterior.puede_registrar_posterior(s))

    def test_comando_para_tarea_programada(self):
        self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        self.crear_solicitud(estado='Aprobada', fecha=self.pasada, hora=15)
        salida = StringIO()
        call_command('marcar_solicitudes_vencidas', stdout=salida)
        self.assertIn('cerradas por hora de fin pasada: 1', salida.getvalue())
        self.assertIn('Requiere atención', salida.getvalue())
