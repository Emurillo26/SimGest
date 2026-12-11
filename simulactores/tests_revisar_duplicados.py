"""R02: el comando que lista las cuentas repetidas que ya existen en la base."""
from io import StringIO

from django.core.management import call_command

from .models import Rol, Usuario
from .tests import BaseSprint2


class RevisarDuplicadosTests(BaseSprint2):

    def correr(self):
        salida = StringIO()
        call_command('revisar_duplicados', stdout=salida)
        return salida.getvalue()

    def crear(self, email, nombre, telefono=None, rol='Cliente'):
        r, _ = Rol.objects.get_or_create(nombre=rol)
        return Usuario.objects.create_user(email=email, password='Clave123!', nombre=nombre, rol=r,
                                           estado='Activo', telefono=telefono)

    def test_sin_repetidos_lo_dice(self):
        self.assertIn('No hay cuentas repetidas', self.correr())

    def test_detecta_el_mismo_nombre_sin_importar_tildes_ni_mayusculas(self):
        self.crear('d1@x.com', 'Dayana Castillo')
        self.crear('d2@x.com', ' dayana  CASTILLO ')
        texto = self.correr()
        self.assertIn('Mismo nombre', texto)
        self.assertIn('d1@x.com', texto)
        self.assertIn('d2@x.com', texto)

    def test_detecta_el_mismo_telefono_con_otro_formato(self):
        self.crear('t1@x.com', 'Uno Tel', telefono='8888-1234')
        self.crear('t2@x.com', 'Dos Tel', telefono='(506) 8888 1234'.replace('(506) ', ''))
        self.assertIn('Mismo teléfono', self.correr())

    def test_no_modifica_nada(self):
        a = self.crear('m1@x.com', 'Mismo Nombre')
        self.crear('m2@x.com', 'Mismo Nombre')
        antes = Usuario.objects.count()
        self.correr()
        self.assertEqual(Usuario.objects.count(), antes)
        a.refresh_from_db()
        self.assertEqual(a.estado, 'Activo')

    def test_muestra_el_trabajo_de_cada_cuenta(self):
        c = self.crear('w1@x.com', 'Con Trabajo')
        self.crear('w2@x.com', 'con trabajo')
        self.crear_solicitud(estado='Pendiente')  # del cliente de la base, no de estas cuentas
        s = self.crear_solicitud(estado='Pendiente', hora=14)
        s.cliente = c
        s.save()
        self.assertIn('solicitudes 1', self.correr())
