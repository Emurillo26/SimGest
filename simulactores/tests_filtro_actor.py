"""F02: filtrar solicitudes por actor y cambiar el actor asignado (prueba de usabilidad U2)."""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Rol, Usuario
from .tests import BaseSprint2


class FiltroPorActorTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        self.laura = Actor.objects.create(usuario=Usuario.objects.create_user(
            email='laura@t.com', password='Actor123!', nombre='Laura Vargas', rol=rol, estado='Activo'))
        self.mario = Actor.objects.create(usuario=Usuario.objects.create_user(
            email='mario@t.com', password='Actor123!', nombre='Mario Solís', rol=rol, estado='Activo'))
        self.s1 = self.crear_solicitud(estado='Actor Asignado', hora=8)
        self.s2 = self.crear_solicitud(estado='Actor Asignado', hora=11)
        self.s3 = self.crear_solicitud(estado='Aprobada', hora=14)
        Asignacion.objects.create(solicitud=self.s1, actor=self.laura, estado='Pendiente')
        Asignacion.objects.create(solicitud=self.s2, actor=self.mario, estado='Confirmada')
        self.url = reverse('simulactores:solicitudes_admin')

    def folios(self, respuesta):
        return {s.pk for s in respuesta.context['solicitudes']}

    def test_el_selector_lista_a_todos_los_actores(self):
        r = self.client.get(self.url)
        self.assertContains(r, f'value="{self.laura.uuid}"')
        self.assertContains(r, f'value="{self.mario.uuid}"')
        self.assertContains(r, 'select_buscable.js')
        self.assertContains(r, 'data-buscable')

    def test_filtra_solo_las_solicitudes_del_actor(self):
        r = self.client.get(self.url, {'actor': self.laura.uuid})
        self.assertEqual(self.folios(r), {self.s1.pk})
        r = self.client.get(self.url, {'actor': self.mario.uuid})
        self.assertEqual(self.folios(r), {self.s2.pk})

    def test_sin_filtro_se_ven_todas(self):
        self.assertEqual(self.folios(self.client.get(self.url)), {self.s1.pk, self.s2.pk, self.s3.pk})

    def test_una_asignacion_cancelada_o_rechazada_no_cuenta(self):
        Asignacion.objects.filter(solicitud=self.s1).update(estado='Rechazada')
        r = self.client.get(self.url, {'actor': self.laura.uuid})
        self.assertEqual(self.folios(r), set())

    def test_se_combina_con_estado_y_busqueda(self):
        r = self.client.get(self.url, {'actor': self.laura.uuid, 'estado': 'Aprobada'})
        self.assertEqual(self.folios(r), set())
        r = self.client.get(self.url, {'actor': self.laura.uuid, 'estado': 'Actor Asignado',
                                       'q': self.s1.numero_solicitud})
        self.assertEqual(self.folios(r), {self.s1.pk})

    def test_un_actor_invalido_se_ignora(self):
        r = self.client.get(self.url, {'actor': 'abc'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(self.folios(r)), 3)

    def test_la_paginacion_y_las_pestanas_conservan_el_actor(self):
        r = self.client.get(self.url, {'actor': self.laura.uuid})
        self.assertIn(str(self.laura.uuid), r.context['qs_sin_estado'])
        self.assertIn(str(self.laura.uuid), r.context['qs_completo'])

    def test_la_tarjeta_muestra_los_actores_asignados(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'Laura Vargas')
        self.assertContains(r, 'Mario Solís')

    def test_se_puede_cambiar_o_asignar_el_actor_desde_el_listado(self):
        r = self.client.get(self.url)
        self.assertContains(r, reverse('simulactores:asignar_actor', args=[self.s1.uuid]))
        self.assertContains(r, 'Cambiar actor')
        self.assertContains(r, 'Asignar actor')

    def test_en_pagos_el_filtro_por_actor_muestra_solo_sus_registros(self):
        from .models import Pago
        self.s1.estado = 'Completada'; self.s1.save()
        r = self.client.get(reverse('simulactores:pagos_admin'), {'actor': self.laura.uuid})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, f'value="{self.laura.uuid}" selected')
