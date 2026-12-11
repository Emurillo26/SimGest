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

class F01PerfilYCorreoTests(BaseSprint2):
    """Prueba de usabilidad U2: el actor creado no tenía perfil y no llegaba el correo."""

    def setUp(self):
        super().setUp()
        self.url = reverse('simulactores:crear_usuario')

    def datos(self, rol='Actor', **extra):
        d = {'nombre': 'Laura Actriz', 'email': 'laura@t.com', 'telefono': '8888-0000',
             'rol': Rol.objects.get(nombre=rol).pk, 'password': 'Clave12345', 'password2': 'Clave12345'}
        d.update(extra)
        return d

    def test_al_crear_un_actor_se_crea_su_perfil(self):
        from .models import Actor
        self.client.post(self.url, self.datos())
        usuario = Usuario.objects.get(email='laura@t.com')
        self.assertTrue(Actor.objects.filter(usuario=usuario, estado='Activo').exists())

    def test_el_actor_creado_entra_a_su_panel_sin_errores(self):
        self.client.post(self.url, self.datos())
        self.client.logout()
        self.assertTrue(self.client.login(email='laura@t.com', password='Clave12345'))
        r = self.client.get(reverse('simulactores:dashboard_actor'), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'no tiene perfil')

    def test_un_cliente_no_recibe_perfil_de_actor(self):
        from .models import Actor
        self.client.post(self.url, self.datos(rol='Cliente'))
        usuario = Usuario.objects.get(email='laura@t.com')
        self.assertFalse(Actor.objects.filter(usuario=usuario).exists())

    def test_llega_el_correo_con_los_datos_de_acceso(self):
        from django.core import mail
        self.client.post(self.url, self.datos())
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ['laura@t.com'])
        self.assertIn('Clave12345', correo.body)
        self.assertIn('laura@t.com', correo.body)
        self.assertIn(reverse('simulactores:login'), correo.body)

    def test_si_el_correo_falla_la_cuenta_se_crea_y_se_avisa(self):
        from unittest import mock
        from .models import Actor, Bitacora
        with mock.patch('simulactores.views.send_mail', side_effect=OSError('SMTP caído')):
            r = self.client.post(self.url, self.datos(), follow=True)
        usuario = Usuario.objects.get(email='laura@t.com')
        self.assertTrue(Actor.objects.filter(usuario=usuario).exists())
        self.assertContains(r, 'no se pudo enviar el correo')
        self.assertTrue(Bitacora.objects.filter(usuario=usuario, accion='Fallo de envío de correo').exists())

    def test_cambiar_el_rol_a_actor_crea_el_perfil(self):
        from .models import Actor
        self.client.post(self.url, self.datos(rol='Cliente'))
        usuario = Usuario.objects.get(email='laura@t.com')
        self.client.post(reverse('simulactores:actualizar_rol', args=[usuario.uuid]),
                         {'rol': 'Actor', 'estado': 'Activo'})
        self.assertTrue(Actor.objects.filter(usuario=usuario).exists())

    def test_cambiar_el_rol_a_actor_dos_veces_no_duplica_el_perfil(self):
        from .models import Actor
        self.client.post(self.url, self.datos())
        usuario = Usuario.objects.get(email='laura@t.com')
        for _ in range(2):
            self.client.post(reverse('simulactores:actualizar_rol', args=[usuario.uuid]),
                             {'rol': 'Actor', 'estado': 'Activo'})
        self.assertEqual(Actor.objects.filter(usuario=usuario).count(), 1)
