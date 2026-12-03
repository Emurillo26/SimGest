"""
Pruebas: el administrador crea usuarios de cualquier rol.

Cómo correrlas:  python manage.py test simulactores.tests_crear_usuario
"""
from django.urls import reverse

from .models import Rol, Usuario
from .tests import BaseSprint2


class CrearUsuarioAdminTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.url = reverse('simulactores:crear_usuario')

    def datos(self, **extra):
        d = {'nombre': 'Laura Actriz', 'email': 'laura@t.com', 'telefono': '8888-0000',
             'rol': Rol.objects.get(nombre='Actor').pk, 'password': 'Clave12345', 'password2': 'Clave12345'}
        d.update(extra)
        return d

    def test_el_admin_ve_el_formulario_y_el_boton(self):
        self.assertContains(self.client.get(self.url), 'Crear usuario')
        self.assertContains(self.client.get(reverse('simulactores:listado_usuarios')), self.url)

    def test_crea_un_actor_activo_que_puede_ingresar(self):
        r = self.client.post(self.url, self.datos(), follow=True)
        usuario = Usuario.objects.get(email='laura@t.com')
        self.assertEqual(usuario.rol.nombre, 'Actor')
        self.assertEqual(usuario.estado, 'Activo')
        self.assertTrue(usuario.check_password('Clave12345'))
        self.assertContains(r, 'Cuenta creada para Laura Actriz')

    def test_correo_repetido_se_rechaza(self):
        self.client.post(self.url, self.datos())
        r = self.client.post(self.url, self.datos())
        self.assertContains(r, 'Este correo ya está en uso')
        self.assertEqual(Usuario.objects.filter(email='laura@t.com').count(), 1)

    def test_contrasenas_distintas_se_rechazan(self):
        r = self.client.post(self.url, self.datos(password2='Otra12345'))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Usuario.objects.filter(email='laura@t.com').exists())

    def test_un_cliente_no_puede_crear_usuarios(self):
        self.client.force_login(self.cliente)
        self.assertEqual(self.client.get(self.url).status_code, 403)