from django.core.management.base import BaseCommand

from simulactores.vencimiento import (
    cerrar_vencidas, devolver_a_aprobada_sin_actor, solicitudes_que_requieren_atencion,
)


class Command(BaseCommand):
    help = (
        'Regla D-5: cierra como Canceladas las solicitudes Pendientes y En Revisión cuya hora de fin ya pasó, '
        'devuelve a Aprobada las que se quedaron sin actor vigente y avisa cuáles requieren atención.'
    )

    def handle(self, *args, **opciones):
        devueltas = devolver_a_aprobada_sin_actor()
        cerradas = cerrar_vencidas()
        self.stdout.write(self.style.SUCCESS(f'Solicitudes devueltas a Aprobada (sin actor vigente): {devueltas}'))
        self.stdout.write(self.style.SUCCESS(f'Solicitudes cerradas por hora de fin pasada: {cerradas}'))
        for s in solicitudes_que_requieren_atencion():
            self.stdout.write(self.style.WARNING(
                f'Requiere atención: {s.numero_solicitud} ({s.estado}, {s.fecha_evento:%d/%m/%Y}). '
                'Registra quién la realizó o cancélala.'
            ))
