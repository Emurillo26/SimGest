"""
M01: actores asignados en su propia sección del detalle del cliente.
R01 y P2-7: la bitácora muestra fecha con formato, hora en 12 h y nombres legibles.

Cómo correrlas:  python manage.py test simulactores.tests_m01_r01_bitacora
"""
import datetime

from django.urls import reverse
from django.utils import timezone

from .etiquetas_bitacora import etiqueta_campo, valor_legible
from .models import Actor, Asignacion, Bitacora, Rol, Usuario
from .tests import BaseSprint2


class M01ActoresDelClienteTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        rol_actor, _ = Rol.objects.get_or_create(nombre='Actor')
        self.rol_actor = rol_actor
        self.solicitud = self.crear_solicitud(estado='Actor Asignado', escenario=self.escenario)
        self.client.force_login(self.cliente)

    def crear_actor(self, email, nombre):
        usuario = Usuario.objects.create_user(
            email=email, password='Actor123!', nombre=nombre,
            rol=self.rol_actor, estado='Activo')
        return Actor.objects.create(usuario=usuario)

    def detalle(self):
        return self.client.get(reverse('simulactores:detalle_solicitud', args=[self.solicitud.uuid]))

    def test_actores_en_seccion_propia_y_no_dentro_del_escenario(self):
        actor = self.crear_actor('ana.m01@simgest.com', 'Ana Vigente')
        Asignacion.objects.create(solicitud=self.solicitud, actor=actor, estado='Pendiente')
        r = self.detalle()
        self.assertContains(r, 'Actores asignados')
        self.assertContains(r, 'Ana Vigente')
        html = r.content.decode()
        bloque_escenario = html.split('Escenario propuesto / asignado', 1)[1].split('</section>', 1)[0]
        self.assertNotIn('Ana Vigente', bloque_escenario)
        self.assertNotIn('Perfil del actor asignado', html)

    def test_no_muestra_actores_rechazados_ni_cancelados(self):
        vigente = self.crear_actor('vigente.m01@simgest.com', 'Actor Vigente')
        rechazo = self.crear_actor('rechazo.m01@simgest.com', 'Actor Que Rechazo')
        cancelado = self.crear_actor('cancelado.m01@simgest.com', 'Actor Cancelado')
        Asignacion.objects.create(solicitud=self.solicitud, actor=vigente, estado='Confirmada')
        Asignacion.objects.create(solicitud=self.solicitud, actor=rechazo, estado='Rechazada',
                                  motivo_rechazo='No puedo')
        Asignacion.objects.create(solicitud=self.solicitud, actor=cancelado, estado='Cancelada')
        r = self.detalle()
        self.assertContains(r, 'Actor Vigente')
        self.assertNotContains(r, 'Actor Que Rechazo')
        self.assertNotContains(r, 'Actor Cancelado')

    def test_sin_actores_no_muestra_la_seccion(self):
        r = self.detalle()
        self.assertNotContains(r, 'Actores asignados')


class R01BitacoraTests(BaseSprint2):

    def url(self):
        return reverse('simulactores:bitacora_actividad')

    def crear_cambio(self, campo, antes, despues, cuando):
        b = Bitacora.objects.create(
            usuario=self.cliente, realizado_por=self.admin, accion='Edición por administrador',
            campo_modificado=campo, valor_anterior=antes, valor_nuevo=despues)
        Bitacora.objects.filter(pk=b.pk).update(fecha=cuando)
        return b

    def test_fecha_con_formato_y_hora_en_12_horas(self):
        cuando = timezone.make_aware(datetime.datetime(2026, 12, 10, 15, 30))
        self.crear_cambio('estado', 'Activo', 'Inactivo', cuando)
        r = self.client.get(self.url(), {'tipo': 'cambio'})
        self.assertContains(r, '10/12/2026')
        self.assertContains(r, '3:30')
        self.assertNotContains(r, '15:30')

    def test_muestra_etiquetas_legibles_y_no_nombres_tecnicos(self):
        cuando = timezone.now()
        self.crear_cambio('estado_asignacion', 'Pendiente', 'Confirmada', cuando)
        self.crear_cambio('excepcion_manual', 'False', 'True', cuando)
        r = self.client.get(self.url(), {'tipo': 'cambio'})
        self.assertContains(r, 'Estado de la asignación: Pendiente → Confirmada')
        self.assertContains(r, 'Excepción manual: No → Sí')
        self.assertNotContains(r, 'estado_asignacion')
        self.assertNotContains(r, 'excepcion_manual')

    def test_etiqueta_desconocida_se_humaniza(self):
        self.assertEqual(etiqueta_campo('campo_nuevo_raro'), 'Campo nuevo raro')
        self.assertEqual(etiqueta_campo('motivo_cambio'), 'Motivo del cambio')
        self.assertEqual(etiqueta_campo('rol'), 'Rol')
        self.assertEqual(valor_legible(None), '—')
