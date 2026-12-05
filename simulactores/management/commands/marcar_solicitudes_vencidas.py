from django.core.management.base import BaseCommand

from simulactores.vencimiento import marcar_vencidas


class Command(BaseCommand):
    help = 'Marca como Vencidas las solicitudes pendientes, en revisión o aprobadas cuya fecha de evento ya pasó.'

    def handle(self, *args, **opciones):
        n = marcar_vencidas()
        self.stdout.write(self.style.SUCCESS(f'Solicitudes marcadas como vencidas: {n}'))
