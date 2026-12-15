"""P2-3: crea un usuario de prueba por rol (Cliente, Actor y Contador) para que la profesora verifique.

Las contraseñas se generan al azar y se muestran UNA sola vez en pantalla; no quedan escritas en el
repositorio. Si la cuenta ya existe, no se toca (usa --reset para generar una contraseña nueva).
Después de la presentación se inactivan desde «Usuarios y accesos» (las cuentas no se borran).

Uso en el servidor:  python manage.py crear_usuarios_revision [--reset]
"""
import secrets
import string

from django.core.management.base import BaseCommand

from simulactores.models import Actor, Rol, Usuario

CUENTAS = (
    ('Cliente', 'Cliente de revisión', 'revision.cliente@simulactorescr.com'),
    ('Actor', 'Actor de revisión', 'revision.actor@simulactorescr.com'),
    ('Contador', 'Contador de revisión', 'revision.contador@simulactorescr.com'),
)


def generar_contrasena(largo=14):
    alfabeto = string.ascii_letters + string.digits
    while True:
        c = ''.join(secrets.choice(alfabeto) for _ in range(largo))
        if any(x.islower() for x in c) and any(x.isupper() for x in c) and any(x.isdigit() for x in c):
            return c


class Command(BaseCommand):
    help = 'Crea un usuario de prueba por rol (Cliente, Actor y Contador) con contraseña aleatoria.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true',
                            help='Genera una contraseña nueva para las cuentas que ya existen y las reactiva.')

    def handle(self, *args, **opciones):
        for nombre_rol, nombre, email in CUENTAS:
            rol = Rol.objects.get(nombre=nombre_rol)
            usuario = Usuario.objects.filter(email__iexact=email).first()
            if usuario and not opciones['reset']:
                self.stdout.write(f'{nombre_rol}: {email} ya existe (usa --reset para una contraseña nueva).')
                continue
            contrasena = generar_contrasena()
            if usuario:
                usuario.rol, usuario.estado = rol, 'Activo'
                usuario.set_password(contrasena)
                usuario.save()
            else:
                usuario = Usuario.objects.create_user(
                    email=email, password=contrasena, nombre=nombre, rol=rol, estado='Activo',
                )
            if nombre_rol == 'Actor':
                Actor.objects.get_or_create(usuario=usuario, defaults={'estado': Actor.EstadoActor.ACTIVO})
            self.stdout.write(self.style.SUCCESS(f'{nombre_rol}: {email}  contraseña: {contrasena}'))
        self.stdout.write(self.style.WARNING('Guarda estas contraseñas ahora: no se vuelven a mostrar.'))
