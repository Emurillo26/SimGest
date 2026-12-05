"""Feedback del sprint 3: las solicitudes con fecha pasada ya no quedan activas."""
import datetime
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Bitacora, Notificacion, Rol, Solicitud, Usuario
from .tests import BaseSprint2
from .vencimiento import marcar_vencidas


class VencimientoTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.pasada = timezone.localdate() - datetime.timedelta(days=3)
        self.futura = timezone.localdate() + datetime.timedelta(days=10)

    def test_pendiente_en_revision_y_aprobada_con_fecha_pasada_vencen(self):
        ids = [self.crear_solicitud(estado=e, fecha=self.pasada, hora=h).pk
               for h, e in enumerate(('Pendiente', 'En Revisión', 'Aprobada'), start=8)]
        self.assertEqual(marcar_vencidas(), 3)
        self.assertEqual(set(Solicitud.objects.filter(pk__in=ids).values_list('estado', flat=True)), {'Vencida'})

    def test_las_de_fecha_futura_u_hoy_no_se_tocan(self):
        hoy = self.crear_solicitud(estado='Pendiente', fecha=timezone.localdate(), hora=8)
        fut = self.crear_solicitud(estado='Aprobada', fecha=self.futura, hora=9)
        self.assertEqual(marcar_vencidas(), 0)
        hoy.refresh_from_db(); fut.refresh_from_db()
        self.assertEqual((hoy.estado, fut.estado), ('Pendiente', 'Aprobada'))

    def test_las_ya_asignadas_o_cerradas_no_se_tocan(self):
        for e in ('Actor Asignado', 'Confirmada', 'Completada', 'Cancelada'):
            self.crear_solicitud(estado=e, fecha=self.pasada, hora=8 + len(e) % 5)
        self.assertEqual(marcar_vencidas(), 0)

    def test_vencer_libera_actores_apartados_y_avisa(self):
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email='a@simgest.com', password='Actor123!', nombre='Actor A',
                                        rol=rol, estado='Activo')
        actor = Actor.objects.create(usuario=u)
        s = self.crear_solicitud(estado='Aprobada', fecha=self.pasada)
        a = Asignacion.objects.create(solicitud=s, actor=actor, estado='Pendiente')
        mail.outbox.clear(); Notificacion.objects.all().delete()
        marcar_vencidas()
        a.refresh_from_db(); s.refresh_from_db()
        self.assertEqual((s.estado, a.estado), ('Vencida', 'Cancelada'))
        self.assertTrue(Notificacion.objects.filter(usuario=self.cliente, mensaje__contains='venció').exists())
        self.assertTrue(Notificacion.objects.filter(usuario=u, mensaje__contains='Ya no debes asistir').exists())

    def test_queda_en_bitacora(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        marcar_vencidas()
        self.assertTrue(Bitacora.objects.filter(accion='Solicitud vencida automáticamente',
                                                valor_nuevo='Vencida').exists())

    def test_es_idempotente(self):
        self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        self.assertEqual(marcar_vencidas(), 1)
        self.assertEqual(marcar_vencidas(), 0)

    def test_una_vencida_no_admite_cambios_de_estado(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        marcar_vencidas()
        for destino in ('Pendiente', 'En Revisión', 'Aprobada', 'Cancelada'):
            self.client.post(reverse('simulactores:cambiar_estado_solicitud', args=[s.uuid]),
                             {'estado': destino, 'motivo': 'x'})
            s.refresh_from_db()
            self.assertEqual(s.estado, 'Vencida', destino)

    def test_el_listado_del_administrador_las_cierra_al_abrirlo(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        r = self.client.get(reverse('simulactores:solicitudes_admin'))
        self.assertEqual(r.status_code, 200)
        s.refresh_from_db()
        self.assertEqual(s.estado, 'Vencida')

    def test_el_cliente_la_ve_en_su_historial_y_no_como_activa(self):
        s = self.crear_solicitud(estado='Pendiente', fecha=self.pasada)
        self.client.force_login(self.cliente)
        r = self.client.get(reverse('simulactores:dashboard_cliente'))
        self.assertEqual(len(r.context['solicitudes']), 0)
        self.assertEqual(r.context['resumen']['vencidas'], 1)
        h = self.client.get(reverse('simulactores:historial_solicitudes'), {'estado': 'Vencida'})
        self.assertEqual([x.pk for x in h.context['solicitudes']], [s.pk])
        self.assertContains(h, 'Vencidas')
        d = self.client.get(reverse('simulactores:detalle_solicitud', args=[s.uuid]))
        self.assertContains(d, 'venció porque la fecha del evento ya pasó')

    def test_comando_para_tarea_programada(self):
        self.crear_solicitud(estado='Aprobada', fecha=self.pasada)
        salida = StringIO()
        call_command('marcar_solicitudes_vencidas', stdout=salida)
        self.assertIn('vencidas: 1', salida.getvalue())
