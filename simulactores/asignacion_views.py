"""Vistas para asignar y reasignar actores (HU-44 y HU-45)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from . import asignacion_service as servicio
from .asignacion_service import AsignacionError
from .filtros_fisicos import FiltroFisicoForm
from .models import Solicitud
from .permisos import modulo_requerido


def _ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def _volver(solicitud):
    return redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)


@modulo_requerido('gestion_solicitudes')
@require_POST
def resolver_cambio_actor_view(request, solicitud_uuid, asignacion_uuid):
    """C-2 / R04: aprueba o deniega la solicitud de cambio que envió un actor."""
    solicitud = get_object_or_404(Solicitud.objects.select_related('cliente'), uuid=solicitud_uuid)
    aprobar = request.POST.get('decision') == 'aprobar'
    if request.POST.get('decision') not in ('aprobar', 'denegar'):
        messages.error(request, 'Elige si apruebas o denegas la solicitud de cambio.')
        return _volver(solicitud)
    try:
        servicio.resolver_cambio(
            solicitud, asignacion_uuid, aprobar, respuesta=request.POST.get('respuesta', ''),
            realizado_por=request.user, ip_origen=_ip(request),
        )
    except AsignacionError as error:
        messages.error(request, str(error))
        return _volver(solicitud)
    if aprobar:
        messages.success(request, 'Aprobaste el cambio. La simulación quedó sin ese actor: asigna un reemplazo.')
        return redirect('simulactores:asignar_actor', solicitud_uuid=solicitud.uuid)
    messages.success(request, 'Denegaste el cambio. El actor sigue asignado y le avisamos.')
    return _volver(solicitud)


@modulo_requerido('gestion_solicitudes')
@require_http_methods(['GET', 'POST'])
def asignar_actor_view(request, solicitud_uuid):
    """HU-44: el administrador elige un actor disponible para la solicitud."""
    solicitud = get_object_or_404(Solicitud.objects.select_related('cliente', 'escenario'), uuid=solicitud_uuid)

    # M08: una solicitud «En Revisión» se aprueba y se le asigna el actor en este mismo paso.
    aprueba_al_asignar = solicitud.estado == Solicitud.Estado.EN_REVISION
    if aprueba_al_asignar:
        problema = servicio.problema_para_aprobar_y_asignar(solicitud)
        if problema:
            messages.error(request, f'No se puede aprobar y asignar: {problema}')
            return _volver(solicitud)
    elif solicitud.estado not in servicio.ESTADOS_PARA_ASIGNAR or servicio.cupos_libres(solicitud) == 0:
        messages.error(
            request,
            'Esta solicitud no admite asignar un actor en este momento '
            f'(estado: {solicitud.estado}). Debe estar Aprobada y con cupos libres.',
        )
        return _volver(solicitud)

    if request.method == 'POST':
        try:
            if aprueba_al_asignar:
                asignacion = servicio.aprobar_y_asignar(
                    solicitud, request.POST.get('actor'),
                    realizado_por=request.user, ip_origen=_ip(request),
                )
            else:
                asignacion = servicio.asignar_actor(
                    solicitud, request.POST.get('actor'),
                    realizado_por=request.user, ip_origen=_ip(request),
                    excepcion_manual=request.POST.get('excepcion') == '1',
                    motivo_excepcion=request.POST.get('motivo_excepcion', ''),
                )
        except AsignacionError as error:
            messages.error(request, str(error))
        else:
            if aprueba_al_asignar:
                messages.success(request, 'Solicitud aprobada y actor asignado correctamente. Se notificó al actor y al cliente.')
            else:
                messages.success(request, _mensaje_exito('Actor asignado', asignacion))
            return _volver(solicitud)

    return _pantalla(request, solicitud, modo='asignar', aprueba_al_asignar=aprueba_al_asignar)


@modulo_requerido('gestion_solicitudes')
@require_http_methods(['GET', 'POST'])
def reasignar_actor_view(request, solicitud_uuid):
    """HU-45: el administrador reemplaza a un actor ya asignado."""
    solicitud = get_object_or_404(Solicitud.objects.select_related('cliente', 'escenario'), uuid=solicitud_uuid)

    vigentes = list(servicio.asignaciones_vigentes(solicitud))

    # Si el actor rechazó, ya no hay a quién reemplazar: lo que falta es asignar a otro.
    if not vigentes and servicio.rechazos(solicitud) and servicio.cupos_libres(solicitud) > 0 \
            and solicitud.estado in servicio.ESTADOS_PARA_ASIGNAR:
        return redirect('simulactores:asignar_actor', solicitud_uuid=solicitud.uuid)

    if solicitud.estado not in servicio.ESTADOS_PARA_REASIGNAR or not vigentes:
        messages.error(
            request,
            'Esta solicitud no tiene un actor asignado que se pueda reemplazar '
            f'(estado: {solicitud.estado}).',
        )
        return _volver(solicitud)

    if request.method == 'POST':
        try:
            asignacion = servicio.reasignar_actor(
                solicitud, request.POST.get('asignacion'), request.POST.get('actor'),
                realizado_por=request.user, ip_origen=_ip(request),
                excepcion_manual=request.POST.get('excepcion') == '1',
                motivo_excepcion=request.POST.get('motivo_excepcion', ''),
            )
        except AsignacionError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, _mensaje_exito('Actor reasignado', asignacion))
            return _volver(solicitud)

    return _pantalla(request, solicitud, modo='reasignar', vigentes=vigentes)


def _mensaje_exito(accion, asignacion):
    extra = ' como excepción manual' if asignacion.excepcion_manual else ''
    return f'{accion} correctamente{extra}. Se notificó al actor y al cliente.'


def _pantalla(request, solicitud, modo, vigentes=(), aprueba_al_asignar=False):
    # Al reasignar, el actor que sale no se vuelve a ofrecer.
    salientes = [a.actor_id for a in vigentes]
    filtro = FiltroFisicoForm(request.GET or None)
    filtrando = False
    filtro_aplicado = None
    if filtro.is_bound:
        if filtro.is_valid():
            filtro_aplicado = filtro
            filtrando = filtro.hay_criterios_fisicos()
        else:
            messages.error(request, 'Revisa los filtros: hay datos que no son válidos.')
    filas = servicio.candidatos(solicitud, excluir_actor_ids=salientes, filtro=filtro_aplicado)
    rechazos = servicio.rechazos(solicitud)
    es_reemplazo = modo == 'reasignar' or bool(rechazos)
    # En un reemplazo (T08) también se ofrecen los que solo no marcaron disponibilidad.
    for f in filas:
        f['seleccionable'] = f['disponible'] or (es_reemplazo and f['exceptuable'])
    hay_disponibles = any(f['seleccionable'] for f in filas)
    hay_excepciones = any(not f['disponible'] and f['seleccionable'] for f in filas)
    solo_excepciones = hay_excepciones and not any(f['disponible'] for f in filas)
    return render(request, 'simulactores/asignar_actor.html', {
        'solicitud': solicitud,
        'modo': modo,
        'filas': filas,
        'filtro': filtro,
        'filtrando': filtrando,
        'hay_disponibles': hay_disponibles,
        'mensaje_sin_actores': servicio.MENSAJE_SIN_ACTORES,
        'vigentes': vigentes,
        'rechazos': rechazos,
        'es_reemplazo': es_reemplazo,
        'aprueba_al_asignar': aprueba_al_asignar,
        'hay_excepciones': hay_excepciones,
        'solo_excepciones': solo_excepciones,
        'excepcion_marcada': request.POST.get('excepcion') == '1',
        'motivo_excepcion': request.POST.get('motivo_excepcion', ''),
        'max_motivo_excepcion': servicio.MAX_MOTIVO_EXCEPCION,
        'asignacion_elegida': request.POST.get('asignacion') or (str(vigentes[0].uuid) if len(vigentes) == 1 else ''),
        'actor_elegido': request.POST.get('actor', ''),
    })