"""T09: pantalla para registrar el actor que realizó una simulación ya pasada."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from . import asignacion_posterior as servicio
from .asignacion_posterior import RegistroPosteriorError
from .models import Solicitud
from .permisos import modulo_requerido


def _ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


@modulo_requerido('gestion_solicitudes')
@require_http_methods(['GET', 'POST'])
def registrar_actor_posterior_view(request, solicitud_uuid):
    solicitud = get_object_or_404(
        Solicitud.objects.select_related('cliente', 'escenario', 'escuela'), uuid=solicitud_uuid
    )
    volver = redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)

    if not servicio.puede_registrar_posterior(solicitud):
        messages.error(
            request,
            'Solo se puede registrar un actor en una simulación que ya pasó, no está cancelada '
            'y todavía no tiene todos sus actores.',
        )
        return volver

    if request.method == 'POST':
        try:
            asignacion = servicio.registrar_actor_posterior(
                solicitud, request.POST.get('actor'),
                hora_inicio=request.POST.get('hora_inicio'),
                hora_fin=request.POST.get('hora_fin'),
                realizado_por=request.user, ip_origen=_ip(request),
            )
        except RegistroPosteriorError as error:
            messages.error(request, str(error))
        else:
            messages.success(
                request,
                f'Se registró a {asignacion.actor.usuario.nombre} como el actor que realizó la simulación. '
                'Sus horas ya cuentan en su panel y en el reporte de pagos del mes.',
            )
            return volver

    return render(request, 'simulactores/registrar_actor_posterior.html', {
        'solicitud': solicitud,
        'actores': servicio.actores_para_registrar(solicitud),
        'cupos': servicio.cupos_sin_actor(solicitud),
        'actor_elegido': request.POST.get('actor', ''),
        'hora_inicio': request.POST.get('hora_inicio') or solicitud.hora_inicio.strftime('%H:%M'),
        'hora_fin': request.POST.get('hora_fin') or solicitud.hora_fin.strftime('%H:%M'),
    })
