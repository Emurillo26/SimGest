"""R02: lista las cuentas repetidas que ya existen en la base (no modifica nada).

Agrupa las cuentas por nombre (sin importar tildes, mayúsculas ni espacios), por teléfono
(solo dígitos) y por correo (sin importar mayúsculas), y para cada una muestra el rol, el estado,
el último ingreso y cuánto trabajo tiene (solicitudes, asignaciones, pagos). Con eso la persona
administradora decide cuál queda activa y cuál se inactiva desde «Usuarios y accesos».

Uso en el servidor:  python manage.py revisar_duplicados
"""
from collections import defaultdict

from django.core.management.base import BaseCommand

from simulactores.forms import _normalizar_nombre, _solo_digitos
from simulactores.models import Actor, Asignacion, Pago, Solicitud, Usuario


def agrupar_duplicados():
    """[(criterio, valor, [Usuario, ...])] para cada grupo con más de una cuenta."""
    por_nombre, por_telefono, por_correo = defaultdict(list), defaultdict(list), defaultdict(list)
    for usuario in Usuario.objects.select_related('rol').order_by('pk'):
        nombre = _normalizar_nombre(usuario.nombre)
        if nombre:
            por_nombre[nombre].append(usuario)
        telefono = _solo_digitos(usuario.telefono)
        if len(telefono) >= 7:
            por_telefono[telefono].append(usuario)
        por_correo[(usuario.email or '').strip().lower()].append(usuario)

    grupos = []
    for criterio, indice in (('nombre', por_nombre), ('teléfono', por_telefono), ('correo', por_correo)):
        for valor, cuentas in sorted(indice.items()):
            if len(cuentas) > 1:
                grupos.append((criterio, valor, cuentas))
    return grupos


def trabajo_de(usuario):
    """Cuánto tiene asociada la cuenta, para decidir cuál conservar."""
    actor = Actor.objects.filter(usuario=usuario).first()
    return {
        'solicitudes': Solicitud.objects.filter(cliente=usuario).count(),
        'asignaciones': Asignacion.objects.filter(actor=actor).count() if actor else 0,
        'pagos': Pago.objects.filter(actor=actor).count() if actor else 0,
    }


class Command(BaseCommand):
    help = 'Muestra las cuentas repetidas (mismo nombre, teléfono o correo). No modifica nada.'

    def handle(self, *args, **opciones):
        grupos = agrupar_duplicados()
        if not grupos:
            self.stdout.write(self.style.SUCCESS('No hay cuentas repetidas.'))
            return

        self.stdout.write(self.style.WARNING(f'Grupos de cuentas repetidas: {len(grupos)}'))
        for criterio, valor, cuentas in grupos:
            self.stdout.write(f'\nMismo {criterio}: «{valor}»')
            for u in cuentas:
                t = trabajo_de(u)
                ultimo = f'{u.last_login:%d/%m/%Y %H:%M}' if u.last_login else 'nunca'
                self.stdout.write(
                    f'  - id {u.pk} · {u.email} · {u.nombre} · rol {u.rol.nombre} · {u.estado} · '
                    f'último ingreso: {ultimo} · solicitudes {t["solicitudes"]}, '
                    f'asignaciones {t["asignaciones"]}, pagos {t["pagos"]}'
                )
        self.stdout.write(
            '\nQué hacer: conserva la cuenta con más historial o la que la persona usa, e inactiva la otra '
            'desde «Usuarios y accesos» (las cuentas no se borran). Este comando no cambia nada.')
