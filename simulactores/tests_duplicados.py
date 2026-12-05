"""Feedback del sprint 3: no permitir cuentas duplicadas de la misma persona."""
from django.urls import reverse

from .forms import PerfilForm, RegistroClienteForm, UsuarioAdminForm
from .models import Rol, Usuario
from .tests import BaseSprint2


def datos(**extra):
    base = {'nombre': 'Nuevo Cliente', 'email': 'nuevo@simgest.com', 'telefono': '',
            'password': 'Clave12345!', 'password2': 'Clave12345!'}
    base.update(extra)
    return base


class DuplicadosTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.cliente.nombre = 'José Pérez Mora'
        self.cliente.telefono = '8888-1234'
        self.cliente.save()

    def test_mismo_nombre_con_otro_correo_se_rechaza(self):
        f = RegistroClienteForm(datos(nombre='José Pérez Mora'))
        self.assertFalse(f.is_valid())
        self.assertIn('nombre', f.errors)

    def test_no_importan_tildes_mayusculas_ni_espacios(self):
        for variante in ('jose perez mora', 'JOSE  PEREZ   MORA', ' José Pérez Mora '):
            self.assertFalse(RegistroClienteForm(datos(nombre=variante)).is_valid(), variante)

    def test_mismo_telefono_con_otro_formato_se_rechaza(self):
        for tel in ('88881234', '8888 1234', '(+506) 8888-1234'[-9:]):
            f = RegistroClienteForm(datos(telefono=tel))
            self.assertFalse(f.is_valid(), tel)
            self.assertIn('telefono', f.errors)

    def test_un_nombre_distinto_se_acepta(self):
        self.assertTrue(RegistroClienteForm(datos(nombre='Ana Rojas Solís', telefono='7777-0000')).is_valid())

    def test_el_correo_repetido_sigue_rechazado(self):
        f = RegistroClienteForm(datos(email=self.cliente.email.upper()))
        self.assertFalse(f.is_valid())
        self.assertIn('email', f.errors)

    def test_el_administrador_tampoco_puede_crear_un_duplicado(self):
        rol = Rol.objects.get(nombre='Cliente')
        f = UsuarioAdminForm(datos(nombre='josé pérez mora', rol=rol.pk))
        self.assertFalse(f.is_valid())
        self.assertIn('nombre', f.errors)

    def test_el_registro_publico_no_crea_la_cuenta_duplicada(self):
        self.client.logout()
        antes = Usuario.objects.count()
        self.client.post(reverse('simulactores:registro'), datos(nombre='José Pérez Mora'))
        self.assertEqual(Usuario.objects.count(), antes)

    def test_editar_el_propio_perfil_sin_cambiar_el_nombre_es_valido(self):
        f = PerfilForm({'nombre': 'José Pérez Mora', 'telefono': '8888-1234'}, usuario=self.cliente)
        self.assertTrue(f.is_valid(), f.errors)

    def test_el_perfil_no_puede_tomar_el_nombre_ni_telefono_de_otro(self):
        f = PerfilForm({'nombre': self.admin.nombre, 'telefono': ''}, usuario=self.cliente)
        self.assertFalse(f.is_valid())
        self.assertIn('nombre', f.errors)
        self.admin.telefono = '6000-1111'
        self.admin.save()
        f = PerfilForm({'nombre': 'Otro Nombre Distinto', 'telefono': '60001111'}, usuario=self.cliente)
        self.assertFalse(f.is_valid())
        self.assertIn('telefono', f.errors)
