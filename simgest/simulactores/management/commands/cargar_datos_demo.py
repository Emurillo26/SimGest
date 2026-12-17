"""
Datos para GRABAR EL VIDEO DE LA DEMO (y para que la profesora pruebe con el sistema «vivo»).

Todas las fechas son relativas a HOY, así que el sistema siempre se ve actual:
solicitudes en los 7 estados, una que «requiere atención», actores con disponibilidad
para las próximas dos semanas, simulaciones completadas y pagos hechos y por hacer.

Uso:
    python manage.py cargar_datos_demo            # crea los datos (si no existen)
    python manage.py cargar_datos_demo --reset    # borra los datos demo anteriores y los recrea

Todos los usuarios demo terminan en @demo.simulactores.test, tienen la contraseña Demo12345 y se
pueden borrar con --reset sin tocar los datos reales. No es una migración a propósito: una migración
correría también en producción con «python manage.py migrate» y llenaría la base real de datos falsos.
"""
import datetime
import io
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from simulactores.models import (
    Actor, Asignacion, Disponibilidad, Escuela, Habilidad, Notificacion, Pago, Rol, Solicitud,
    SolicitudDocumento, TarifaModalidad, Usuario,
)
from simulactores.pagos_service import desglose_asignacion

DOMINIO = '@demo.simulactores.test'
CLAVE = 'Demo12345'

ACTORES = [
    # nombre, género, nacimiento, habilidades, estatura, cabello, ojos, contextura, piel
    ('Laura Vargas Mora', 'Femenino', datetime.date(1994, 3, 12), ['Improvisación', 'Actuación clínica'], 165, 'Castaño oscuro', 'Café oscuro', 'Media', 'Trigueña'),
    ('Andrés Solano Rojas', 'Masculino', datetime.date(1988, 7, 2), ['Actuación clínica', 'Manejo de crisis'], 178, 'Negro', 'Café oscuro', 'Atlética/o', 'Media'),
    ('María José Cordero', 'Femenino', datetime.date(2001, 11, 25), ['Improvisación'], 160, 'Rubio', 'Miel', 'Delgada/o', 'Clara'),
    ('Esteban Quesada Brenes', 'Masculino', datetime.date(1975, 1, 30), ['Pacientes adultos mayores', 'Actuación clínica'], 172, 'Canoso', 'Café claro', 'Robusta/o', 'Media'),
    ('Daniela Chaves Umaña', 'Femenino', datetime.date(1997, 9, 8), ['Manejo de crisis', 'Improvisación'], 168, 'Negro', 'Negros', 'Media', 'Morena'),
    ('Ricardo Mora Salas', 'Masculino', datetime.date(1990, 5, 19), ['Actuación clínica'], 180, 'Castaño', 'Verdes', 'Media', 'Clara'),
]
CLIENTES = ['Carolina Jiménez (Medicina)', 'Marco Arias (Enfermería)', 'Sofía Ramírez (Psicología)']


def pdf_demo(titulo):
    """PDF mínimo (una página con el título) para adjuntar a las solicitudes de la demo."""
    texto = titulo.replace('(', '').replace(')', '')
    flujo = f'BT /F1 18 Tf 72 720 Td ({texto}) Tj ET'.encode('latin-1', 'replace')
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
            b'<< /Length %d >>\nstream\n' % len(flujo) + flujo + b'\nendstream',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    out, pos = b'%PDF-1.4\n', []
    for i, o in enumerate(objs, start=1):
        pos.append(len(out)); out += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)
    out += b''.join(b'%010d 00000 n \n' % x for x in pos)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)
    return out


def h(hh, mm=0):
    return datetime.time(hh, mm)


class Command(BaseCommand):
    help = 'Crea datos de demostración con fechas relativas a hoy (para grabar el video de la demo).'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Borra los datos demo anteriores y los recrea.')

    @transaction.atomic
    def handle(self, *args, **opciones):
        demo = Usuario.objects.filter(email__endswith=DOMINIO)
        if demo.exists() and not opciones['reset']:
            self.stdout.write(self.style.WARNING('Ya hay datos demo. Use --reset para recrearlos.'))
            return
        if opciones['reset']:
            self.borrar_demo(demo)

        hoy = timezone.localdate()
        d = lambda n: hoy + datetime.timedelta(days=n)

        rol = {n: Rol.objects.get_or_create(nombre=n)[0] for n in ('Administrador', 'Cliente', 'Actor', 'Contador')}
        for modalidad, monto in (('Virtual', Decimal('5500')), ('Presencial', Decimal('6500'))):
            TarifaModalidad.objects.update_or_create(modalidad=modalidad, defaults={'monto_hora': monto})
        call_command('cargar_escenarios_demo', stdout=io.StringIO())  # catálogo interno de escenarios
        escuelas = list(Escuela.objects.filter(activa=True)[:4]) or [Escuela.objects.create(nombre='Medicina')]

        # --- Usuarios ---
        admin = Usuario.objects.create_user(email=f'admin{DOMINIO}', password=CLAVE, nombre='Administrador Demo',
                                            rol=rol['Administrador'], estado='Activo')
        contador = Usuario.objects.create_user(email=f'contador{DOMINIO}', password=CLAVE, nombre='Contador Demo',
                                               rol=rol['Contador'], estado='Activo')
        clientes = [
            Usuario.objects.create_user(email=f'cliente{i}{DOMINIO}', password=CLAVE, nombre=n,
                                        telefono=f'8700-00{i:02d}', rol=rol['Cliente'], estado='Activo')
            for i, n in enumerate(CLIENTES, start=1)
        ]
        actores = []
        for i, (nombre, genero, nac, habs, est, cab, ojos, cont, piel) in enumerate(ACTORES, start=1):
            u = Usuario.objects.create_user(email=f'actor{i}{DOMINIO}', password=CLAVE, nombre=nombre,
                                            telefono=f'8800-00{i:02d}', rol=rol['Actor'], estado='Activo')
            a = Actor.objects.create(
                usuario=u, genero=genero, fecha_nacimiento=nac, estado='Activo',
                estatura_cm=est, peso_kg=Decimal('62.0') + i, color_cabello=cab, color_ojos=ojos,
                contextura=cont, tono_piel=piel, talla_ropa='M', talla_calzado=Decimal('38.0') + Decimal(i) / 2,
                otras_caracteristicas='Perfil de demostración.')
            for hab in habs:
                a.habilidades.add(Habilidad.objects.get_or_create(nombre=hab)[0])
            actores.append(a)
            # Disponibilidad de las próximas dos semanas (de lunes a sábado)
            for n in range(0, 15):
                if d(n).weekday() != 6:
                    Disponibilidad.objects.create(actor=a, fecha=d(n), hora_inicio=h(7), hora_fin=h(19),
                                                  tipo_bloque='Disponible')
        # Un bloque bloqueado (para mostrar que el sistema respeta la disponibilidad)
        Disponibilidad.objects.filter(actor=actores[3], fecha=d(6)).update(tipo_bloque='Bloqueado')

        tipos = ['Examen ECOE', 'Comunicación SPIKES', 'Manejo de Crisis', 'Seguridad del Paciente']

        def sol(cli, esc, fecha, ini, fin, estado, modalidad='Presencial', cupos=1, esc_idx=0, obs='', tipo=None):
            # El cliente envía escuela, tipo de simulación y documentos (guion y material); el
            # administrador no asigna escenario: aprueba y asigna actores.
            tipo = tipo or tipos[(esc_idx or 0) % len(tipos)]
            solicitud = Solicitud.objects.create(
                cliente=clientes[cli], tipo_simulacion=tipo,
                fecha_evento=fecha, hora_inicio=ini, hora_fin=fin, estado=estado, modalidad=modalidad,
                cantidad_interpretes=cupos, escuela=escuelas[esc % len(escuelas)],
                ubicacion='Sede central' if modalidad == 'Presencial' else 'Videollamada (enlace por correo)',
                observaciones=obs or 'Solicitud de demostración.')
            nombre = f'Guion_{tipo.split()[-1]}_{solicitud.numero_solicitud}.pdf'
            SolicitudDocumento.objects.create(
                solicitud=solicitud, nombre_original=nombre,
                archivo=ContentFile(pdf_demo(f'Guion de la simulacion: {tipo}'), name=nombre))
            return solicitud

        # --- Solicitudes próximas: una por estado, para recorrer el flujo en el video ---
        sol(0, 0, d(3), h(9), h(11), 'Pendiente', 'Virtual', tipo='Examen ECOE',
            obs='Recién creada: el administrador la revisa y aprueba.')
        sol(1, 1, d(5), h(8), h(12), 'Pendiente', cupos=2, tipo='Comunicación SPIKES')
        sol(2, 2, d(4), h(13), h(15), 'En Revisión', esc_idx=2, obs='Lista para «Aprobar y asignar actor» en un solo paso.')
        sol(0, 3, d(6), h(8), h(10), 'Aprobada', cupos=2, esc_idx=3, obs='Lista para asignar actores en vivo.')
        s_asig = sol(1, 0, d(7), h(9), h(12), 'Actor Asignado', esc_idx=0)
        Asignacion.objects.create(solicitud=s_asig, actor=actores[0], estado='Pendiente')
        s_conf = sol(2, 1, d(2), h(14), h(16), 'Confirmada', esc_idx=1)
        Asignacion.objects.create(solicitud=s_conf, actor=actores[1], estado='Confirmada')
        s_can = sol(0, 2, d(9), h(10), h(12), 'Cancelada', esc_idx=2)
        s_can.motivo_cancelacion = 'Cancelada por el cliente: cambió la fecha del examen.'
        s_can.save(update_fields=['motivo_cancelacion'])

        # --- Simulaciones de ayer que «requieren atención» (registrar el actor que sí participó) ---
        sol(1, 2, d(-1), h(8), h(10), 'Aprobada', esc_idx=2, obs='Ya pasó y no tiene actor: requiere atención.')
        s_ayer = sol(2, 3, d(-1), h(14), h(16), 'Confirmada', esc_idx=3)
        Asignacion.objects.create(solicitud=s_ayer, actor=actores[2], estado='Confirmada')

        # --- Completadas (últimas semanas) → alimentan pagos y reportes ---
        pasadas = [(-75, 0, 0, 'Virtual'), (-68, 1, 1, 'Presencial'), (-61, 2, 0, 'Presencial'),
                   (-33, 3, 1, 'Presencial'), (-26, 4, 2, 'Virtual'), (-19, 0, 3, 'Presencial'),
                   (-12, 5, 1, 'Presencial'), (-5, 1, 0, 'Virtual')]
        por_pago = {}
        for k, (dias, idx_actor, idx_cli, modalidad) in enumerate(pasadas):
            fecha = d(dias)
            s = sol(idx_cli % 3, k, fecha, h(8), h(8 + 2 + k % 3), 'Completada', modalidad, esc_idx=k,
                    obs='Simulación realizada.')
            a = Asignacion.objects.create(
                solicitud=s, actor=actores[idx_actor], estado='Ejecutada',
                hora_inicio_real=s.hora_inicio, hora_fin_real=s.hora_fin, tarifa_aplicada=s.tarifa_hora)
            if dias < -30:
                por_pago.setdefault((actores[idx_actor], fecha.year, fecha.month), []).append(a)
        for (actor, anio, mes), asigs in por_pago.items():  # lo de hace más de un mes ya está pagado
            total = sum((desglose_asignacion(a)['monto'] for a in asigs), Decimal('0.00'))
            pago = Pago.objects.create(
                actor=actor, periodo_mes=mes, periodo_anio=anio, monto_total=total, monto_calculado=total,
                metodo_pago='Transferencia', referencia=f'DEMO-{anio}{mes:02d}-{actor.pk}',
                fecha_pago=hoy - datetime.timedelta(days=20), estado='Pagado')
            pago.asignaciones.set(asigs)

        # --- Notificaciones sin leer ---
        for usuario, texto in (
            (admin, 'Nueva solicitud de simulación pendiente de revisión.'),
            (clientes[0], 'Su solicitud fue aprobada: pronto se asignará un actor.'),
            (actores[0].usuario, 'Tiene una nueva simulación asignada: confirme su participación.'),
            (contador, 'Hay pagos pendientes de registrar para el período anterior.'),
        ):
            Notificacion.objects.create(usuario=usuario, mensaje=texto)

        self.stdout.write(self.style.SUCCESS(
            f'Listo: {len(actores)} actores, {len(clientes)} clientes, 1 administrador, 1 contador y '
            f'{Solicitud.objects.filter(cliente__in=clientes).count()} solicitudes (fechas relativas a {hoy}).'))
        self.stdout.write(f'Correos: admin{DOMINIO}, contador{DOMINIO}, cliente1..3{DOMINIO}, actor1..6{DOMINIO}')
        self.stdout.write(f'Contraseña de todos los usuarios demo: {CLAVE}')

    def borrar_demo(self, demo):
        ids = list(demo.values_list('pk', flat=True))
        Pago.objects.filter(actor__usuario__in=ids).delete()
        Solicitud.objects.filter(cliente__in=ids).delete()
        Asignacion.objects.filter(actor__usuario__in=ids).delete()
        Usuario.objects.filter(pk__in=ids).delete()
