"""Vistas para asignar y reasignar actores (HU-44 y HU-45)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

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
@require_http_methods(['GET', 'POST'])
def asignar_actor_view(request, solicitud_uuid):
    """HU-44: el administrador elige un actor disponible para la solicitud."""
    solicitud = get_object_or_404(Solicitud.objects.select_related('cliente', 'escenario'), uuid=solicitud_uuid)

    if solicitud.estado not in servicio.ESTADOS_PARA_ASIGNAR or servicio.cupos_libres(solicitud) == 0:
        messages.error(
            request,
            'Esta solicitud no admite asignar un actor en este momento '
            f'(estado: {solicitud.estado}). Debe estar Aprobada y con cupos libres.',
        )
        return _volver(solicitud)

    if request.method == 'POST':
        try:
            asignacion = servicio.asignar_actor(
                solicitud, request.POST.get('actor'),
                realizado_por=request.user, ip_origen=_ip(request),
                excepcion_manual=request.POST.get('excepcion') == '1',
                motivo_excepcion=request.POST.get('motivo_excepcion', ''),
            )
        except AsignacionError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, _mensaje_exito('Actor asignado', asignacion))
            return _volver(solicitud)

    return _pantalla(request, solicitud, modo='asignar')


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


def _pantalla(request, solicitud, modo, vigentes=()):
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
        'hay_excepciones': hay_excepciones,
        'solo_excepciones': solo_excepciones,
        'excepcion_marcada': request.POST.get('excepcion') == '1',
        'motivo_excepcion': request.POST.get('motivo_excepcion', ''),
        'max_motivo_excepcion': servicio.MAX_MOTIVO_EXCEPCION,
        'asignacion_elegida': request.POST.get('asignacion') or (str(vigentes[0].uuid) if len(vigentes) == 1 else ''),
        'actor_elegido': request.POST.get('actor', ''),
    })