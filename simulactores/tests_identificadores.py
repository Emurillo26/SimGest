"""Feedback del sprint 3: no exponer las llaves primarias consecutivas en URLs ni formularios."""
import re
import uuid

from django.urls import reverse

from .models import Actor, Escenario, Notificacion, Rol, Usuario
from .tests import BaseSprint2


class IdentificadoresPublicosTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        rol, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email='a@simgest.com', password='Actor123!', nombre='Actor A',
                                        rol=rol, estado='Activo')
        self.actor = Actor.objects.create(usuario=u)
        self.escenario = Escenario.objects.first()

    def test_las_urls_con_numero_ya_no_existen(self):
        for ruta in (f'/actores/{self.actor.pk}/perfil/', f'/actores/{self.actor.pk}/historial/',
                     f'/usuarios/{self.admin.pk}/rol/', f'/pagos/reporte/actor/{self.actor.pk}/'):
            self.assertEqual(self.client.get(ruta).status_code, 404, ruta)

    def test_la_url_con_uuid_si_funciona(self):
        r = self.client.get(reverse('simulactores:editar_perfil_actor', args=[self.actor.uuid]))
        self.assertEqual(r.status_code, 200)

    def test_un_uuid_inexistente_da_404(self):
        r = self.client.get(reverse('simulactores:historial_actor', args=[uuid.uuid4()]))
        self.assertEqual(r.status_code, 404)

    def test_los_uuid_son_distintos_por_fila(self):
        self.assertNotEqual(self.actor.uuid, Actor.objects.create(
            usuario=Usuario.objects.create_user(email='b@simgest.com', password='Actor123!', nombre='B',
                                                rol=self.actor.usuario.rol, estado='Activo')).uuid)

    def test_el_listado_de_usuarios_no_muestra_ids_numericos_en_las_acciones(self):
        r = self.client.get(reverse('simulactores:listado_usuarios'))
        self.assertNotRegex(r.content.decode(), r'/usuarios/\d+/rol/')
        self.assertContains(r, f'/usuarios/{self.cliente.uuid}/rol/')

    def test_el_cambio_de_rol_usa_el_nombre_del_rol(self):
        r = self.client.post(reverse('simulactores:actualizar_rol', args=[self.cliente.uuid]),
                             {'rol': 'Contador', 'estado': 'Activo'})
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.rol.nombre, 'Contador')

    def test_el_filtro_por_rol_usa_el_nombre(self):
        r = self.client.get(reverse('simulactores:listado_usuarios'), {'rol': 'Cliente'})
        self.assertEqual(r.status_code, 200)
        self.assertNotRegex(r.content.decode(), r'\?rol=\d+')

    def test_un_valor_de_filtro_invalido_se_ignora(self):
        for ruta in ('simulactores:pagos_admin', 'simulactores:bitacora_actividad'):
            r = self.client.get(reverse(ruta), {'actor': 'abc', 'usuario': 'abc'})
            self.assertEqual(r.status_code, 200, ruta)

    def test_el_selector_de_pagos_envia_uuid(self):
        r = self.client.get(reverse('simulactores:pagos_admin'))
        self.assertContains(r, f'value="{self.actor.uuid}"')
