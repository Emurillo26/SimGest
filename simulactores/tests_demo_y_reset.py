from django.core.management import call_command
from django.test import TestCase

from simulactores.models import Actor, Pago, Rol, Solicitud, Usuario


class DatosDemoYResetTests(TestCase):
    def test_demo_cubre_estados_y_requiere_atencion(self):
        call_command('cargar_datos_demo', stdout=open('/dev/null', 'w'))
        estados = set(Solicitud.objects.values_list('estado', flat=True))
        self.assertEqual(estados, {'Pendiente', 'En Revisión', 'Aprobada', 'Actor Asignado',
                                   'Confirmada', 'Completada', 'Cancelada'})
        self.assertTrue(any(s.requiere_atencion() for s in Solicitud.objects.all()))
        self.assertTrue(Pago.objects.filter(estado='Pagado').exists())
        self.assertTrue(any(s.esperando_aprobacion_cliente() for s in Solicitud.objects.all()))
        self.assertEqual(Actor.objects.filter(usuario__email__endswith='@demo.simulactores.test').count(), 6)
        for rol in ('Administrador', 'Cliente', 'Actor', 'Contador'):
            self.assertTrue(Usuario.objects.filter(rol__nombre=rol).exists(), rol)

    def test_demo_es_idempotente_y_reset_lo_recrea(self):
        call_command('cargar_datos_demo', stdout=open('/dev/null', 'w'))
        total = Solicitud.objects.count()
        call_command('cargar_datos_demo', stdout=open('/dev/null', 'w'))
        self.assertEqual(Solicitud.objects.count(), total)
        call_command('cargar_datos_demo', '--reset', stdout=open('/dev/null', 'w'))
        self.assertEqual(Solicitud.objects.count(), total)

    def test_resetear_limpio_conserva_solo_administradores(self):
        Usuario.objects.all().delete()
        admin = Usuario.objects.create_user(email='admin@real.com', password='x1X2y3Z4w5', nombre='Real',
                                            rol=Rol.objects.get(nombre='Administrador'), estado='Activo')
        call_command('cargar_datos_demo', stdout=open('/dev/null', 'w'))
        call_command('resetear_aplicacion', '--modo', 'limpio', '--si', stdout=open('/dev/null', 'w'))
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(Pago.objects.count(), 0)
        self.assertEqual(Actor.objects.count(), 0)
        self.assertEqual(list(Usuario.objects.values_list('email', flat=True)), ['admin@real.com'])
        self.assertTrue(Usuario.objects.get(pk=admin.pk).check_password('x1X2y3Z4w5'))

    def test_resetear_crea_admin_si_no_habia(self):
        Usuario.objects.all().delete()
        call_command('resetear_aplicacion', '--modo', 'limpio', '--si', stdout=open('/dev/null', 'w'))
        self.assertEqual(list(Usuario.objects.values_list('email', flat=True)), ['admin@simgest.com'])

    def test_resetear_demo_deja_datos_demo(self):
        call_command('resetear_aplicacion', '--modo', 'demo', '--si', stdout=open('/dev/null', 'w'))
        self.assertTrue(Solicitud.objects.filter(estado='Aprobada').exists())
        self.assertTrue(Usuario.objects.filter(email='admin@demo.simulactores.test').exists())
