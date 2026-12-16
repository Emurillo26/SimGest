import calendar
import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from decimal import Decimal

from .forms import SolicitudForm
from .models import Actor, Asignacion, Disponibilidad, Pago, Solicitud
from .pagos_service import desglose_asignacion
from .permisos import modulo_requerido
from .utils import notificar_administradores, registrar_cambios


def _agregar_a_meses(meses, asignacion, desglose, pagada):
    """M06: agrupa por mes las simulaciones ejecutadas del actor, con el detalle de cada una."""
    solicitud = asignacion.solicitud
    clave = (solicitud.fecha_evento.year, solicitud.fecha_evento.month)
    mes = meses.setdefault(clave, {
        'etiqueta': f'{MESES_ES[clave[1]]} {clave[0]}',
        'simulaciones': [],
        'horas': Decimal('0'), 'horas_pago': Decimal('0'),
        'monto': Decimal('0.00'), 'pagado': Decimal('0.00'), 'pendiente': Decimal('0.00'),
    })
    mes['simulaciones'].append({
        'solicitud': solicitud,
        'nombre': solicitud.escenario.nombre if solicitud.escenario else solicitud.get_tipo_simulacion_display(),
        'escuela': solicitud.escuela.nombre if solicitud.escuela_id else '—',
        'inicio': asignacion.hora_inicio_real or solicitud.hora_inicio,
        'fin': asignacion.hora_fin_real or solicitud.hora_fin,
        'desglose': desglose,
        'pagada': pagada,
    })
    mes['horas'] += desglose['horas']
    mes['horas_pago'] += desglose['horas_pago']
    mes['monto'] += desglose['monto']
    mes['pagado' if pagada else 'pendiente'] += desglose['monto']
    mes['estado'] = ('Pagado' if not mes['pendiente']
                     else 'Parcial' if mes['pagado'] else 'Pendiente')


@modulo_requerido('dashboard_actor')
def dashboard_actor_view(request):
    """
    HU-26:
    Como actor quiero visualizar mi dashboard para consultar
    rápidamente mis próximas simulaciones y su estado.

    Criterios:
    - Muestra únicamente las simulaciones del actor autenticado.
    - Muestra solo simulaciones actuales o futuras.
    - Muestra fecha, horario y estado.
    - Si no hay simulaciones futuras, muestra un mensaje informativo.
    """

    actor = (
        Actor.objects
        .filter(usuario=request.user)
        .select_related('usuario')
        .first()
    )

    asignaciones = Asignacion.objects.none()

    resumen = {
        'total': 0,
        'pendientes': 0,
        'confirmadas': 0,
    }

    realizadas = 0
    del_mes = 0
    horas_mes = Decimal('0')
    horas_total = Decimal('0')
    por_cobrar = Decimal('0.00')
    pagado = Decimal('0.00')
    meses_horas = {}

    if actor:
        ahora = timezone.localtime()
        hoy = ahora.date()
        realizadas = Asignacion.objects.filter(
            actor=actor, estado=Asignacion.Estado.EJECUTADA).count()
        del_mes = Asignacion.objects.filter(
            actor=actor,
            estado__in=[Asignacion.Estado.PENDIENTE, Asignacion.Estado.CONFIRMADA,
                        Asignacion.Estado.EJECUTADA],
            solicitud__fecha_evento__year=hoy.year,
            solicitud__fecha_evento__month=hoy.month,
        ).exclude(solicitud__estado=Solicitud.Estado.CANCELADA).count()
        hora_actual = ahora.time()

        # Lo que le interesa al actor: horas trabajadas y plata (por cobrar / ya pagada).
        ya_pagadas = set(
            Asignacion.objects.filter(actor=actor, pagos__estado=Pago.Estado.PAGADO)
            .values_list('pk', flat=True)
        )
        ejecutadas = (
            Asignacion.objects
            .filter(actor=actor, estado=Asignacion.Estado.EJECUTADA)
            .select_related('solicitud__escenario', 'solicitud__escuela', 'actor')
            .order_by('-solicitud__fecha_evento', '-solicitud__hora_inicio')
        )
        for ejecutada in ejecutadas:
            d = desglose_asignacion(ejecutada)
            horas_total += d['horas']
            fecha = ejecutada.solicitud.fecha_evento
            if fecha.year == hoy.year and fecha.month == hoy.month:
                horas_mes += d['horas']
            pagada = ejecutada.pk in ya_pagadas
            if pagada:
                pagado += d['monto']
            else:
                por_cobrar += d['monto']
            _agregar_a_meses(meses_horas, ejecutada, d, pagada)

        asignaciones = (
            Asignacion.objects
            .filter(
                actor=actor,
                estado__in=[
                    Asignacion.Estado.PENDIENTE,
                    Asignacion.Estado.CONFIRMADA,
                ],
            )
            .filter(
                Q(solicitud__fecha_evento__gt=hoy)
                |
                Q(
                    solicitud__fecha_evento=hoy,
                    solicitud__hora_fin__gte=hora_actual,
                )
            )
            .exclude(
                solicitud__estado=Solicitud.Estado.CANCELADA
            )
            .select_related(
                'solicitud',
                'solicitud__escenario',
            )
            .order_by(
                'solicitud__fecha_evento',
                'solicitud__hora_inicio',
            )
        )

        resumen = {
            'total': asignaciones.count(),
            'pendientes': asignaciones.filter(
                estado=Asignacion.Estado.PENDIENTE
            ).count(),
            'confirmadas': asignaciones.filter(
                estado=Asignacion.Estado.CONFIRMADA
            ).count(),
        }

    proxima = asignaciones.first() if actor else None
    pagina = Paginator(asignaciones, 10).get_page(request.GET.get('pagina'))

    return render(
        request,
        'simulactores/dashboard_actor.html',
        {
            'actor': actor,
            'asignaciones': pagina,
            'pagina': pagina,
            'resumen': resumen,
            'proxima': proxima,
            'realizadas': realizadas,
            'asignadas_mes': del_mes,
            'horas_mes': horas_mes,
            'horas_total': horas_total,
            'por_cobrar': por_cobrar,
            'pagado': pagado,
            'meses_horas': list(meses_horas.values()),
            'horas_pago_total': sum((m['horas_pago'] for m in meses_horas.values()), Decimal('0')),
        }
    )


ESTADOS_CON_ACCESO_AL_DETALLE = [
    Asignacion.Estado.PENDIENTE,
    Asignacion.Estado.CONFIRMADA,
    Asignacion.Estado.EJECUTADA,
]


MENSAJE_NO_MODIFICABLE = (
    'Esta simulación ya fue ejecutada o cancelada, por lo que '
    'ya no es posible modificar tu participación.'
)
MAX_MOTIVO = 500


def participacion_modificable(asignacion):
    """HU-29: el actor solo responde mientras la simulación siga vigente."""
    if asignacion.estado not in (
        Asignacion.Estado.PENDIENTE,
        Asignacion.Estado.CONFIRMADA,
    ):
        return False
    return asignacion.solicitud.estado not in (
        Solicitud.Estado.CANCELADA,
        Solicitud.Estado.COMPLETADA,
    )


def puede_responder(asignacion):
    """El actor responde solo si la asignación sigue vigente y no tiene un cambio pendiente de revisión."""
    return participacion_modificable(asignacion) and not asignacion.cambio_solicitado


def _asignacion_del_actor(request, solicitud_uuid, estados=None):
    consulta = Asignacion.objects.filter(
        solicitud__uuid=solicitud_uuid,
        actor__usuario=request.user,
    )
    if estados is not None:
        consulta = consulta.filter(estado__in=estados)
    return consulta.select_related('solicitud', 'solicitud__escenario').first()


def _pantalla_detalle(request, asignacion, **extra):
    solicitud = asignacion.solicitud
    inicio = datetime.datetime.combine(solicitud.fecha_evento, solicitud.hora_inicio)
    fin = datetime.datetime.combine(solicitud.fecha_evento, solicitud.hora_fin)
    contexto = {
        'asignacion': asignacion,
        'solicitud': solicitud,
        'escenario': solicitud.escenario,
        'documentos': solicitud.documentos.all(),
        'max_documentos': SolicitudForm.MAX_DOCUMENTOS,
        'max_mb': SolicitudForm.MAX_MB,
        'duracion_horas': (fin - inicio).total_seconds() / 3600,
        'puede_responder': puede_responder(asignacion),
    }
    contexto.update(extra)
    return render(request, 'simulactores/detalle_simulacion_actor.html', contexto)


@modulo_requerido('dashboard_actor')
def detalle_simulacion_actor_view(request, solicitud_uuid):
    """HU-28: detalle de una simulación asignada al actor."""

    asignacion = _asignacion_del_actor(
        request, solicitud_uuid, estados=ESTADOS_CON_ACCESO_AL_DETALLE)

    if asignacion is None:
        return render(request, 'simulactores/simulacion_no_autorizada.html', status=403)

    return _pantalla_detalle(request, asignacion)


# ----------------------------------------------------------------------
# HU-29 - Confirmar o rechazar la participación en una simulación
# ----------------------------------------------------------------------

def _ip(request):
    reenviada = request.META.get('HTTP_X_FORWARDED_FOR')
    if reenviada:
        return reenviada.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def _resumen_simulacion(solicitud):
    return f'{solicitud.numero_solicitud} del {solicitud.fecha_evento.strftime("%d/%m/%Y")}'


def _recortar(texto, limite=255):
    """La notificación guarda máximo 255 caracteres."""
    return texto if len(texto) <= limite else texto[:limite - 1].rstrip() + '…'


def _bloqueada(request, asignacion):
    """Cambio no permitido: simulación ejecutada o cancelada (u otra asignación cerrada)."""
    messages.error(request, MENSAJE_NO_MODIFICABLE)
    if asignacion.estado in ESTADOS_CON_ACCESO_AL_DETALLE:
        return redirect('simulactores:detalle_simulacion_actor', solicitud_uuid=asignacion.solicitud.uuid)
    return redirect('simulactores:dashboard_actor')


@modulo_requerido('dashboard_actor')
@require_POST
def confirmar_participacion_view(request, solicitud_uuid):
    """HU-29 escenario 1: el actor confirma una simulación pendiente."""
    asignacion = _asignacion_del_actor(request, solicitud_uuid)
    if asignacion is None:
        return render(request, 'simulactores/simulacion_no_autorizada.html', status=403)

    destino = redirect('simulactores:detalle_simulacion_actor', solicitud_uuid=solicitud_uuid)

    with transaction.atomic():
        asignacion = (
            Asignacion.objects.select_for_update()
            .select_related('solicitud', 'actor__usuario')
            .get(pk=asignacion.pk)
        )
        if not participacion_modificable(asignacion):
            return _bloqueada(request, asignacion)
        if asignacion.cambio_solicitado:
            messages.info(request, 'Tienes una solicitud de cambio pendiente: espera la respuesta del administrador.')
            return destino

        if asignacion.estado == Asignacion.Estado.CONFIRMADA:
            messages.info(request, 'Ya habías confirmado tu participación en esta simulación.')
            return destino

        asignacion.estado = Asignacion.Estado.CONFIRMADA
        asignacion.save(update_fields=['estado'])
        registrar_cambios(
            request.user, 'Respuesta a asignación',
            [('estado_asignacion', Asignacion.Estado.PENDIENTE, Asignacion.Estado.CONFIRMADA)],
            ip_origen=_ip(request),
        )

    solicitud = asignacion.solicitud
    notificar_administradores(
        _recortar(f'{request.user.nombre} confirmó su participación en la simulación {_resumen_simulacion(solicitud)}.'),
        asunto='Actor confirmó su participación',
        enlace=reverse('simulactores:solicitud_admin_detalle', args=[solicitud.uuid]),
    )
    messages.success(request, 'Confirmaste tu participación. Avisamos al administrador.')
    return destino


@modulo_requerido('dashboard_actor')
@require_POST
def rechazar_participacion_view(request, solicitud_uuid):
    """C-2 / R04: el actor pide dejar la simulación indicando un motivo obligatorio.

    No cambia nada por sí solo: la asignación y la solicitud siguen igual hasta que el
    administrador aprueba la solicitud de cambio (ver `aprobar_cambio_actor_view`).
    """
    asignacion = _asignacion_del_actor(request, solicitud_uuid)
    if asignacion is None:
        return render(request, 'simulactores/simulacion_no_autorizada.html', status=403)

    motivo = (request.POST.get('motivo') or '').strip()
    if not motivo or len(motivo) > MAX_MOTIVO:
        if not participacion_modificable(asignacion):
            return _bloqueada(request, asignacion)
        error = (
            'Indica el motivo por el que no puedes asistir.' if not motivo
            else f'El motivo no puede superar los {MAX_MOTIVO} caracteres.'
        )
        return _pantalla_detalle(
            request, asignacion, error_motivo=error, motivo_previo=motivo, abrir_rechazo=True)

    with transaction.atomic():
        asignacion = (
            Asignacion.objects.select_for_update()
            .select_related('solicitud', 'actor__usuario')
            .get(pk=asignacion.pk)
        )
        if not participacion_modificable(asignacion):
            return _bloqueada(request, asignacion)
        if asignacion.cambio_solicitado:
            messages.info(request, 'Ya enviaste una solicitud de cambio para esta simulación. El administrador la está revisando.')
            return redirect('simulactores:detalle_simulacion_actor', solicitud_uuid=solicitud_uuid)

        asignacion.cambio_solicitado = True
        asignacion.motivo_cambio = motivo
        asignacion.fecha_cambio_solicitado = timezone.now()
        asignacion.respuesta_cambio = None
        asignacion.save(update_fields=[
            'cambio_solicitado', 'motivo_cambio', 'fecha_cambio_solicitado', 'respuesta_cambio'])

        solicitud = asignacion.solicitud
        registrar_cambios(
            request.user, 'Solicitud de cambio de actor',
            [('cambio_solicitado', None, 'Sí'), ('motivo_cambio', None, motivo)],
            ip_origen=_ip(request))

    cabecera = (
        f'{request.user.nombre} pidió dejar la simulación {_resumen_simulacion(solicitud)}. '
        'Revisa la solicitud de cambio. Motivo: '
    )
    notificar_administradores(
        _recortar(cabecera + motivo),
        asunto='Un actor pidió un cambio en una simulación',
        enlace=reverse('simulactores:solicitud_admin_detalle', args=[solicitud.uuid]),
    )
    messages.success(
        request,
        'Enviamos tu solicitud de cambio al administrador. Sigues asignado a la simulación hasta que la apruebe.')
    return redirect('simulactores:detalle_simulacion_actor', solicitud_uuid=solicitud_uuid)


# ----------------------------------------------------------------------
# HU-27 - Calendario de simulaciones del actor
# ----------------------------------------------------------------------

MESES_ES = [
    '', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
]
DIAS_SEMANA_ES = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
DIAS_LARGOS_ES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']

# Mismos estados que dan acceso al detalle (HU-28), para que todo evento
# del calendario se pueda abrir con un clic.
ESTADOS_EN_CALENDARIO = ESTADOS_CON_ACCESO_AL_DETALLE


def _leer_mes(valor, hoy):
    """Convierte '2026-11' en (2026, 11). Si es inválido, usa el mes actual."""
    try:
        anio_txt, mes_txt = (valor or '').split('-')
        anio, mes = int(anio_txt), int(mes_txt)
        if 2000 <= anio <= 2100 and 1 <= mes <= 12:
            return anio, mes
    except (ValueError, AttributeError):
        pass
    return hoy.year, hoy.month


def _mes_vecino(anio, mes, delta):
    indice = anio * 12 + (mes - 1) + delta
    return indice // 12, indice % 12 + 1


def _clave_mes(anio, mes):
    return f'{anio:04d}-{mes:02d}'


@modulo_requerido('dashboard_actor')
def calendario_actor_view(request):
    """
    HU-27:
    Como actor quiero consultar mi calendario de simulaciones para
    organizar mi disponibilidad y preparación.

    Criterios:
    - Visualización: muestra los eventos en sus fechas con hora y estado.
    - Cambio de período: mes anterior / siguiente actualiza el calendario.
    - Selección: al hacer clic en un evento se abre su detalle.
    """

    hoy = timezone.localdate()
    anio, mes = _leer_mes(request.GET.get('mes'), hoy)

    actor = (
        Actor.objects
        .filter(usuario=request.user)
        .select_related('usuario')
        .first()
    )

    semanas_fechas = calendar.Calendar(firstweekday=0).monthdatescalendar(anio, mes)
    primer_dia = semanas_fechas[0][0]
    ultimo_dia = semanas_fechas[-1][-1]

    eventos_por_fecha = {}
    bloques_por_fecha = {}
    total_mes = 0

    if actor:
        asignaciones = (
            Asignacion.objects
            .filter(
                actor=actor,
                estado__in=ESTADOS_EN_CALENDARIO,
                solicitud__fecha_evento__range=(primer_dia, ultimo_dia),
            )
            .exclude(solicitud__estado=Solicitud.Estado.CANCELADA)
            .select_related('solicitud', 'solicitud__escenario')
            .order_by('solicitud__fecha_evento', 'solicitud__hora_inicio')
        )
        for asignacion in asignaciones:
            fecha = asignacion.solicitud.fecha_evento
            eventos_por_fecha.setdefault(fecha, []).append(asignacion)
            if fecha.month == mes and fecha.year == anio:
                total_mes += 1

        # HU-36: los bloques de disponibilidad también viven en este calendario.
        bloques = (
            Disponibilidad.objects
            .filter(actor=actor, fecha__range=(primer_dia, ultimo_dia))
            .order_by('fecha', 'hora_inicio')
        )
        for bloque in bloques:
            bloques_por_fecha.setdefault(bloque.fecha, []).append(bloque)

    semanas = []
    agenda = []
    for semana in semanas_fechas:
        fila = []
        for fecha in semana:
            eventos = eventos_por_fecha.get(fecha, [])
            bloques_dia = bloques_por_fecha.get(fecha, [])
            en_mes = fecha.month == mes
            fila.append({
                'fecha': fecha,
                'en_mes': en_mes,
                'es_hoy': fecha == hoy,
                'eventos': eventos,
                'bloques': bloques_dia,
                # Solo se puede registrar o editar disponibilidad de hoy en adelante.
                'puede_registrar': fecha >= hoy,
            })
            if en_mes and (eventos or bloques_dia):
                agenda.append({
                    'fecha': fecha,
                    'etiqueta': f'{DIAS_LARGOS_ES[fecha.weekday()]} {fecha.day}',
                    'eventos': eventos,
                    'bloques': bloques_dia,
                    'puede_registrar': fecha >= hoy,
                })
        semanas.append(fila)

    anio_ant, mes_ant = _mes_vecino(anio, mes, -1)
    anio_sig, mes_sig = _mes_vecino(anio, mes, 1)

    return render(request, 'simulactores/calendario_actor.html', {
        'actor': actor,
        'semanas': semanas,
        'agenda': agenda,
        'dias_semana': DIAS_SEMANA_ES,
        'nombre_mes': f'{MESES_ES[mes]} {anio}',
        'total_mes': total_mes,
        'mes_anterior': _clave_mes(anio_ant, mes_ant),
        'mes_siguiente': _clave_mes(anio_sig, mes_sig),
        'es_mes_actual': (anio, mes) == (hoy.year, hoy.month),
    })