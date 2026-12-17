"""
Deja la aplicación como recién instalada (o con los datos de la demo), como lo pide la profesora.

BORRA todos los datos de trabajo: solicitudes, documentos adjuntos, asignaciones, pagos, disponibilidad,
actores, clientes, contadores, notificaciones, bitácora, historial de accesos y sesiones.

NO borra: la estructura de la base, las migraciones, los datos de referencia (roles, categorías,
habilidades, escuelas, tarifas por modalidad) ni los usuarios Administrador (para no quedarse sin acceso).
Los escenarios se conservan; use --borrar-escenarios para quitarlos también.

Uso:
    python manage.py resetear_aplicacion --modo limpio          # sistema vacío, solo administradores
    python manage.py resetear_aplicacion --modo demo            # vacío + datos de la demo (fechas de hoy)
    python manage.py resetear_aplicacion --modo limpio --si     # sin preguntar (scripts)

Antes de correrlo en el servidor haga un respaldo:  bash deploy/exportar_sql.sh --completo -o /tmp/respaldo.sql
(o use deploy/resetear.sh, que lo hace por usted).
"""
import os
import secrets
import string

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from simulactores.models import (
    Actor, Asignacion, Bitacora, Disponibilidad, Escenario, HistorialAcceso, Notificacion, Pago, Rol,
    Solicitud, SolicitudDocumento, TarifaActor, Usuario,
)


DOMINIO_DEMO = '@demo.simulactores.test'


def _borrar_archivo(campo):
    try:
        if campo and campo.name:
            campo.storage.delete(campo.name)
    except Exception:
        pass


class Command(BaseCommand):
    help = 'Borra los datos de trabajo y deja la aplicación vacía o con los datos de la demo.'

    def add_arguments(self, parser):
        parser.add_argument('--modo', choices=('limpio', 'demo'), required=True,
                            help='limpio: sin datos; demo: sin datos + datos de demostración.')
        parser.add_argument('--si', action='store_true', help='No pedir confirmación.')
        parser.add_argument('--borrar-escenarios', action='store_true',
                            help='Borra también los escenarios (por defecto se conservan).')

    def handle(self, *args, **o):
        nombre_bd = connection.settings_dict['NAME']
        admins = Usuario.objects.filter(rol__nombre='Administrador').exclude(email__endswith=DOMINIO_DEMO)
        self.stdout.write(self.style.WARNING(
            f'Se BORRARÁN los datos de trabajo de la base «{nombre_bd}»: '
            f'{Solicitud.objects.count()} solicitudes, {Pago.objects.count()} pagos, '
            f'{Actor.objects.count()} actores y {Usuario.objects.exclude(pk__in=admins).count()} usuarios no administradores.'))
        if not o['si']:
            if input('Escriba RESETEAR para continuar: ').strip() != 'RESETEAR':
                raise CommandError('Cancelado: no se borró nada.')
        if not settings.DEBUG:
            self.stdout.write('Modo producción (DEBUG=False): confirmado.')

        with transaction.atomic():
            self._borrar(o['borrar_escenarios'])
            claves = self._asegurar_admin()
        self._reiniciar_secuencias()

        if o['modo'] == 'demo':
            call_command('cargar_datos_demo', stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS(f'Aplicación reseteada (modo {o["modo"]}).'))
        if claves:
            self.stdout.write(self.style.WARNING(
                f'No había administradores: se creó admin@simgest.com con contraseña {claves}. Guárdela ahora.'))
        self.stdout.write('Administradores que se conservaron: ' + (
            ', '.join(Usuario.objects.filter(rol__nombre='Administrador').exclude(
                email__endswith=DOMINIO_DEMO).values_list('email', flat=True)) or 'ninguno'))

    def _borrar(self, borrar_escenarios):
        for doc in SolicitudDocumento.objects.all():
            _borrar_archivo(doc.archivo)
        no_admin = Usuario.objects.exclude(rol__nombre='Administrador') | Usuario.objects.filter(
            email__endswith=DOMINIO_DEMO)
        for u in no_admin:
            _borrar_archivo(u.foto)
        Pago.objects.all().delete()
        Asignacion.objects.all().delete()
        SolicitudDocumento.objects.all().delete()
        Solicitud.objects.all().delete()
        Disponibilidad.objects.all().delete()
        TarifaActor.objects.all().delete()
        Notificacion.objects.all().delete()
        Bitacora.objects.all().delete()
        HistorialAcceso.objects.all().delete()
        Actor.objects.filter(usuario__in=no_admin).delete()
        no_admin.delete()
        Session.objects.all().delete()
        if borrar_escenarios:
            Escenario.objects.all().delete()

    def _asegurar_admin(self):
        if Usuario.objects.filter(rol__nombre='Administrador').exclude(email__endswith=DOMINIO_DEMO).exists():
            return None
        clave = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(14)) + 'a1A'
        rol, _ = Rol.objects.get_or_create(nombre='Administrador')
        Usuario.objects.create_user(email='admin@simgest.com', password=clave, nombre='Administrador',
                                    rol=rol, estado='Activo', is_staff=True)
        return clave

    def _reiniciar_secuencias(self):
        """Hace que los números (ids) vuelvan a empezar desde 1 en las tablas vaciadas."""
        from django.apps import apps
        from django.core.management.color import no_style
        modelos = list(apps.get_app_config('simulactores').get_models())
        sql = connection.ops.sequence_reset_sql(no_style(), modelos)
        with connection.cursor() as c:
            for s in sql:
                c.execute(s)
