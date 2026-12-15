"""El registro le dice al usuario qué falló, arriba del formulario."""
from django.urls import reverse

from .models import Rol, Usuario
from .tests import BaseSprint2


class RegistroMuestraErroresTests(BaseSprint2):

    def post(self, **extra):
        datos = {'nombre': 'Persona Nueva', 'email': 'nueva@gmail.com', 'telefono': '',
                 'password': 'Clave12345x', 'password2': 'Clave12345x'}
        datos.update(extra)
        self.client.logout()
        return self.client.post(reverse('simulactores:registro'), datos)

    def test_correo_mal_escrito_se_explica_arriba(self):
        r = self.post(email='nueva@gmmail.com')
        self.assertContains(r, 'No se pudo crear la cuenta')
        self.assertContains(r, 'nueva@gmail.com')
        self.assertFalse(Usuario.objects.filter(email='nueva@gmmail.com').exists())

    def test_nombre_repetido_se_explica_arriba(self):
        self.post()
        r = self.post(email='otra@gmail.com')
        self.assertContains(r, 'No se pudo crear la cuenta')
        self.assertContains(r, 'Ya existe una cuenta con ese nombre')

    def test_contrasenas_distintas_se_explican_arriba(self):
        r = self.post(password2='Otra12345x')
        self.assertContains(r, 'No se pudo crear la cuenta')

    def test_registro_correcto_redirige_al_login(self):
        r = self.post()
        self.assertRedirects(r, reverse('simulactores:login'))
        self.assertTrue(Usuario.objects.filter(email='nueva@gmail.com', estado='Pendiente').exists())
