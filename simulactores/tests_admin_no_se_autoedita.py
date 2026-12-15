"""P1-3: el administrador no puede cambiar su propio rol ni desactivarse (también en el servidor)."""
from django.urls import reverse

from .models import Bitacora, Usuario
from .tests import BaseSprint2


class AdministradorNoSeAutoEditaTests(BaseSprint2):
    """P1-3: el administrador no puede cambiar su propio rol ni desactivarse (también en el servidor)."""

    def setUp(self):
        super().setUp()
        self.admin = Usuario.objects.get(email='admin@simgest.com') if Usuario.objects.filter(email='admin@simgest.com').exists() \
            else next(u for u in Usuario.objects.all() if u.rol.nombre == 'Administrador')
        self.client.force_login(self.admin)

    def post(self, usuario, rol, estado):
        return self.client.post(reverse('simulactores:actualizar_rol', args=[usuario.uuid]),
                                {'rol': rol, 'estado': estado}, follow=True)

    def test_no_puede_cambiar_su_propio_rol(self):
        r = self.post(self.admin, 'Cliente', 'Activo')
        self.assertContains(r, 'No puedes cambiar tu propio rol')
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol.nombre, 'Administrador')

    def test_no_puede_desactivarse(self):
        r = self.post(self.admin, 'Administrador', 'Desactivado')
        self.assertContains(r, 'No puedes cambiar tu propio rol')
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.estado, 'Activo')

    def test_si_puede_editar_a_otro_usuario(self):
        self.post(self.cliente, 'Cliente', 'Desactivado')
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.estado, 'Desactivado')
        self.assertTrue(Bitacora.objects.filter(campo_modificado='estado', valor_nuevo='Desactivado').exists())

    def test_el_estado_debe_ser_valido(self):
        r = self.post(self.cliente, 'Cliente', 'cualquier cosa')
        self.assertContains(r, 'El estado recibido no es válido')
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.estado, 'Activo')

    def test_un_usuario_activo_no_puede_quedar_pendiente_por_esta_via(self):
        self.post(self.cliente, 'Cliente', 'Pendiente')
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.estado, 'Activo')

    def test_la_pantalla_no_ofrece_editar_la_propia_cuenta(self):
        r = self.client.get(reverse('simulactores:listado_usuarios'))
        self.assertContains(r, 'Tu cuenta')
