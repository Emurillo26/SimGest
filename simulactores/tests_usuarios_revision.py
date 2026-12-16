"""P2-3: un usuario de prueba por rol, con contraseña aleatoria."""
from io import StringIO

from django.core.management import call_command

from .models import Actor, Usuario
from .tests import BaseSprint2


class UsuariosDeRevisionTests(BaseSprint2):
    """P2-3: un usuario de prueba por rol, con contraseña aleatoria."""

    def test_crea_cliente_actor_y_contador(self):
        salida = StringIO()
        call_command('crear_usuarios_revision', stdout=salida, no_color=True)
        texto = salida.getvalue()
        for email, rol in (('revision.cliente@simulactorescr.com', 'Cliente'),
                           ('revision.actor@simulactorescr.com', 'Actor'),
                           ('revision.contador@simulactorescr.com', 'Contador')):
            u = Usuario.objects.get(email=email)
            self.assertEqual((u.rol.nombre, u.estado), (rol, 'Activo'))
            clave = texto.split(f'{email}  contraseña: ')[1].split()[0]
            self.assertTrue(u.check_password(clave))
        self.assertTrue(Actor.objects.filter(usuario__email='revision.actor@simulactorescr.com').exists())

    def test_no_pisa_las_cuentas_existentes_salvo_con_reset(self):
        call_command('crear_usuarios_revision', stdout=StringIO())
        salida = StringIO()
        call_command('crear_usuarios_revision', stdout=salida, no_color=True)
        self.assertIn('ya existe', salida.getvalue())
        self.assertNotIn('contraseña:', salida.getvalue())
        salida = StringIO()
        call_command('crear_usuarios_revision', '--reset', stdout=salida, no_color=True)
        self.assertIn('contraseña:', salida.getvalue())

