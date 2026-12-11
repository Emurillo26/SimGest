from django.core.management.base import BaseCommand

from simulactores.vencimiento import cerrar_vencidas


class Command(BaseCommand):
    help = 'Cierra como Canceladas las solicitudes pendientes, en revisión o aprobadas cuya fecha de evento ya pasó.'

    def handle(self, *args, **opciones):
        n = cerrar_vencidas()
        self.stdout.write(self.style.SUCCESS(f'Solicitudes cerradas por fecha pasada: {n}'))
