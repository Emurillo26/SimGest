"""
Carga datos de prueba para ver el sistema funcionando: actores con perfil,
clientes y solicitudes en todos los estados (pendientes, asignadas, completadas
y pagos de ejemplo).

Uso:
    python manage.py cargar_datos_prueba            # crea los datos (si no existen)
    python manage.py cargar_datos_prueba --reset    # borra los de prueba y los vuelve a crear

Los usuarios de prueba terminan en @demo.simulactores.test y se pueden borrar
con --reset sin tocar los datos reales.
"""
import datetime
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from simulactores.pagos_service import desglose_asignacion
from simulactores.models import (
    Actor, Asignacion, Disponibilidad, Escuela, Habilidad, Pago, Rol, Solicitud,
    TarifaActor, TarifaModalidad, Usuario,
)

DOMINIO = '@demo.simulactores.test'
CLAVE = 'Demo12345'

ACTORES = [
    # nombre, genero, nacimiento, habilidades, estatura, cabello, ojos, contextura, piel, tarifa
    ('Laura Vargas Mora', 'Femenino', datetime.date(1994, 3, 12), ['Improvisación', 'Actuación clínica'], 165, 'Castaño oscuro', 'Café oscuro', 'Media', 'Trigueña', 6500),
    ('Andrés Solano Rojas', 'Masculino', datetime.date(1988, 7, 2), ['Actuación clínica', 'Manejo de crisis'], 178, 'Negro', 'Café oscuro', 'Atlética/o', 'Media', 7000),
    ('María José Cordero', 'Femenino', datetime.date(2001, 11, 25), ['Improvisación'], 160, 'Rubio', 'Miel', 'Delgada/o', 'Clara', 6000),
    ('Esteban Quesada Brenes', 'Masculino', datetime.date(1975, 1, 30), ['Pacientes adultos mayores', 'Actuación clínica'], 172, 'Canoso', 'Café claro', 'Robusta/o', 'Media', 7500),
    ('Daniela Chaves Umaña', 'Femenino', datetime.date(1997, 9, 8), ['Manejo de crisis', 'Improvisación'], 168, 'Negro', 'Negros', 'Media', 'Morena', 6800),
]


def hora(h, m=0):
    return datetime.time(h, m)


class Command(BaseCommand):
    help = 'Crea actores, clientes y solicitudes de prueba (todos los estados) para probar el sistema.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Borra los datos de prueba anteriores y los recrea.')

    @transaction.atomic
    def handle(self, *args, **opciones):
        demo = Usuario.objects.filter(email__endswith=DOMINIO)
        if demo.exists() and not opciones['reset']:
            self.stdout.write(self.style.WARNING('Ya hay datos de prueba. Use --reset para recrearlos.'))
            return
        if opciones['reset']:
            self._borrar(demo)

        rol_actor, _ = Rol.objects.get_or_create(nombre='Actor')
        rol_cliente, _ = Rol.objects.get_or_create(nombre='Cliente')
        for modalidad, monto in (('Presencial', Decimal('6500')), ('Virtual', Decimal('5000'))):
            TarifaModalidad.objects.get_or_create(modalidad=modalidad, defaults={'monto_hora': monto})
        escuelas = list(Escuela.objects.filter(activa=True)[:4]) or [Escuela.objects.create(nombre='Medicina')]

        # --- Actores con perfil completo ---
        actores = []
        for i, (nombre, genero, nac, habs, est, cab, ojos, cont, piel, tarifa) in enumerate(ACTORES, start=1):
            usuario = Usuario.objects.create_user(
                email=f'actor{i}{DOMINIO}', password=CLAVE, nombre=nombre,
                telefono=f'8800-00{i:02d}', rol=rol_actor, estado='Activo')
            actor = Actor.objects.create(
                usuario=usuario, genero=genero, fecha_nacimiento=nac,
                tarifa=Decimal(tarifa), tipo_tarifa='Por Hora', estado='Activo',
                estatura_cm=est, peso_kg=Decimal('65.0') + i, color_cabello=cab, color_ojos=ojos,
                contextura=cont, tono_piel=piel, talla_ropa='M', talla_calzado=Decimal('38.0') + Decimal(i) / 2,
                otras_caracteristicas='Perfil de prueba.')
            for h in habs:
                actor.habilidades.add(Habilidad.objects.get_or_create(nombre=h)[0])
            TarifaActor.objects.create(actor=actor, monto=Decimal(tarifa), tipo_tarifa='Por Hora',
                                       vigente_desde=datetime.date(2026, 1, 1))
            actores.append(actor)
            # Disponibilidad futura (para probar la asignación)
            for d in (datetime.date(2026, 12, 10), datetime.date(2026, 12, 11), datetime.date(2026, 12, 15)):
                Disponibilidad.objects.create(actor=actor, fecha=d, hora_inicio=hora(7), hora_fin=hora(18),
                                              tipo_bloque='Disponible')

        # --- Clientes ---
        clientes = [
            Usuario.objects.create_user(email=f'cliente{i}{DOMINIO}', password=CLAVE, nombre=n,
                                        rol=rol_cliente, estado='Activo')
            for i, n in enumerate(('Carolina Jiménez (Medicina)', 'Marco Arias (Enfermería)'), start=1)
        ]

        def solicitud(n, cliente, tipo, fecha, ini, fin, estado, modalidad='Presencial', actores_req=1, escuela=0):
            return Solicitud.objects.create(
                cliente=cliente, tipo_simulacion=tipo, fecha_evento=fecha, hora_inicio=ini, hora_fin=fin,
                estado=estado, modalidad=modalidad, cantidad_interpretes=actores_req,
                escuela=escuelas[escuela % len(escuelas)], ubicacion='Sede central',
                observaciones='Solicitud de prueba.')

        c1, c2 = clientes
        # Pendientes y en gestión (próximas)
        solicitud(1, c1, 'Examen ECOE', datetime.date(2026, 12, 10), hora(8), hora(10), 'Pendiente', actores_req=2)
        solicitud(2, c2, 'Comunicación SPIKES', datetime.date(2026, 12, 11), hora(9), hora(11), 'Pendiente', 'Virtual')
        solicitud(3, c1, 'Manejo de Crisis', datetime.date(2026, 12, 15), hora(13), hora(15), 'En Revisión')
        solicitud(4, c2, 'Seguridad del Paciente', datetime.date(2026, 12, 16), hora(8), hora(10), 'Aprobada', actores_req=2, escuela=1)
        # Actor asignado (pendiente de confirmación) y confirmada
        s5 = solicitud(5, c1, 'Examen ECOE', datetime.date(2026, 12, 12), hora(8), hora(11), 'Actor Asignado', escuela=2)
        Asignacion.objects.create(solicitud=s5, actor=actores[0], estado='Pendiente')
        s6 = solicitud(6, c2, 'Comunicación SPIKES', datetime.date(2026, 12, 14), hora(14), hora(16), 'Confirmada', escuela=3)
        Asignacion.objects.create(solicitud=s6, actor=actores[1], estado='Confirmada')
        # Cancelada
        s7 = solicitud(7, c1, 'Otro', datetime.date(2026, 12, 8), hora(10), hora(12), 'Cancelada')
        s7.motivo_cancelacion = 'Cancelada por el cliente (prueba).'
        s7.save(update_fields=['motivo_cancelacion'])

        # Completadas (octubre y noviembre) con asignaciones ejecutadas → alimentan pagos y reporte
        pasadas = [
            (datetime.date(2026, 10, 6), 'Examen ECOE', 0, hora(8), hora(11)),
            (datetime.date(2026, 10, 20), 'Manejo de Crisis', 1, hora(9), hora(12)),
            (datetime.date(2026, 11, 3), 'Comunicación SPIKES', 0, hora(8), hora(10)),
            (datetime.date(2026, 11, 10), 'Seguridad del Paciente', 2, hora(13), hora(16)),
            (datetime.date(2026, 11, 17), 'Examen ECOE', 3, hora(8), hora(12)),
            (datetime.date(2026, 11, 24), 'Manejo de Crisis', 4, hora(9), hora(11)),
            (datetime.date(2026, 11, 26), 'Comunicación SPIKES', 1, hora(14), hora(17)),
        ]
        octubre = {}
        for k, (fecha, tipo, idx, ini, fin) in enumerate(pasadas):
            s = solicitud(10 + k, clientes[k % 2], tipo, fecha, ini, fin, 'Completada', escuela=k)
            a = Asignacion.objects.create(
                solicitud=s, actor=actores[idx], estado='Ejecutada',
                hora_inicio_real=ini, hora_fin_real=fin, tarifa_aplicada=actores[idx].tarifa)
            if fecha.month == 10:
                octubre.setdefault(actores[idx], []).append(a)

        # Pagos de octubre ya pagados (para ver el reporte con pagos hechos)
        for actor, asigs in octubre.items():
            total = sum((desglose_asignacion(a)['monto'] for a in asigs), Decimal('0.00'))
            pago = Pago.objects.create(
                actor=actor, periodo_mes=10, periodo_anio=2026, monto_total=total,
                metodo_pago='Transferencia', referencia='PRUEBA-OCT', fecha_pago=datetime.date(2026, 11, 5),
                estado='Pagado')
            pago.asignaciones.set(asigs)

        self.stdout.write(self.style.SUCCESS(
            f'Listo: {len(actores)} actores, {len(clientes)} clientes y {Solicitud.objects.filter(cliente__in=clientes).count()} solicitudes de prueba.'))
        self.stdout.write(f'Correos: actor1..actor5{DOMINIO}  y  cliente1..cliente2{DOMINIO}')
        self.stdout.write(f'Contraseña de todos los de prueba: {CLAVE}')

    def _borrar(self, demo):
        ids = list(demo.values_list('pk', flat=True))
        Pago.objects.filter(actor__usuario__in=ids).delete()
        Solicitud.objects.filter(cliente__in=ids).delete()
        Asignacion.objects.filter(actor__usuario__in=ids).delete()
        Usuario.objects.filter(pk__in=ids).delete()