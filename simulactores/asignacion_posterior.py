"""T09: registrar, ya pasada la simulación, qué actor la realizó.

Si nadie pudo entrar al sistema a tiempo, la simulación igual se hizo y se paga.
El administrador elige al actor de una simulación pasada que quedó sin actor y
se crea la asignación directamente como «Ejecutada», con las horas reales. Así
cuenta en el panel de horas del actor (T10) y en el reporte de pagos del mes
(T11), que solo suman asignaciones ejecutadas.
"""
from datetime import datetime, time

from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import Actor, Asignacion, Solicitud, TarifaActor
from .utils import notificar, registrar_cambios

# Asignaciones que ocupan un cupo de la solicitud (las rechazadas o canceladas no).
ESTADOS_QUE_OCUPAN = (
    Asignacion.Estado.PENDIENTE,
    Asignacion.Estado.CONFIRMADA,
    Asignacion.Estado.EJECUTADA,
)
ESTADOS_PENDIENTES = (Asignacion.Estado.PENDIENTE, Asignacion.Estado.CONFIRMADA)

# P2-1: solo se registra la ejecución de solicitudes que sí se aprobaron.
ESTADOS_ACTIVAS = (
    Solicitud.Estado.APROBADA,
    Solicitud.Estado.ACTOR_ASIGNADO,
    Solicitud.Estado.CONFIRMADA,
)


class RegistroPosteriorError(Exception):
    """Error de negocio que se le muestra tal cual al administrador."""


def simulacion_terminada(solicitud, ahora=None):
    """True si la hora de fin de la simulación ya pasó (hora local de Costa Rica)."""
    ahora = ahora or timezone.localtime()
    hoy = ahora.date()
    if solicitud.fecha_evento < hoy:
        return True
    return solicitud.fecha_evento == hoy and solicitud.hora_fin <= ahora.time()


def cupos_sin_actor(solicitud):
    ocupados = solicitud.asignaciones.filter(estado__in=ESTADOS_QUE_OCUPAN).count()
    return max(solicitud.cantidad_interpretes - ocupados, 0)


def puede_registrar_posterior(solicitud):
    """La solicitud fue aprobada, la simulación ya pasó y le falta al menos un actor."""
    return (
        solicitud.estado in ESTADOS_ACTIVAS
        and simulacion_terminada(solicitud)
        and cupos_sin_actor(solicitud) > 0
    )


def actores_para_registrar(solicitud):
    """Actores activos que todavía no están en esta solicitud."""
    ya_estan = solicitud.asignaciones.filter(
        estado__in=ESTADOS_QUE_OCUPAN
    ).values_list('actor_id', flat=True)
    return (
        Actor.objects.filter(estado=Actor.EstadoActor.ACTIVO)
        .exclude(pk__in=list(ya_estan))
        .select_related('usuario')
        .order_by('usuario__nombre')
    )


def _a_hora(valor, nombre):
    if isinstance(valor, time):
        return valor
    texto = (valor or '').strip()
    try:
        return datetime.strptime(texto, '%H:%M').time()
    except ValueError:
        raise RegistroPosteriorError(f'Escribe la hora de {nombre} real con el formato HH:MM.')


def _conflicto(actor, solicitud, inicio, fin):
    """Otra simulación del mismo actor que se cruza con ese horario, si la hay."""
    return (
        Asignacion.objects.filter(
            actor=actor,
            estado__in=ESTADOS_QUE_OCUPAN,
            solicitud__fecha_evento=solicitud.fecha_evento,
            solicitud__hora_inicio__lt=fin,
            solicitud__hora_fin__gt=inicio,
        )
        .exclude(solicitud=solicitud)
        .exclude(solicitud__estado=Solicitud.Estado.CANCELADA)
        .select_related('solicitud')
        .first()
    )


def registrar_actor_posterior(solicitud, actor_id, hora_inicio=None, hora_fin=None,
                              realizado_por=None, ip_origen=None):
    """Registra al actor que realizó una simulación ya pasada. Devuelve la Asignacion.

    - La asignación queda «Ejecutada» con las horas reales (por defecto, las agendadas).
    - No se exige disponibilidad marcada: la simulación ya ocurrió.
    - Sí se impide que el actor quede en dos simulaciones a la misma hora.
    - Si ya no quedan actores pendientes, la solicitud pasa a «Completada».
    """
    with transaction.atomic():
        solicitud = Solicitud.objects.select_for_update().select_related('cliente').get(pk=solicitud.pk)

        if solicitud.estado not in ESTADOS_ACTIVAS:
            raise RegistroPosteriorError(
                'Solo se puede registrar el actor de una solicitud Aprobada, con Actor Asignado o Confirmada. '
                f'Esta solicitud está {solicitud.estado}.'
            )
        if not simulacion_terminada(solicitud):
            raise RegistroPosteriorError(
                'La simulación todavía no termina. Para una simulación futura usa «Asignar actor».'
            )
        if cupos_sin_actor(solicitud) == 0:
            raise RegistroPosteriorError('Esta simulación ya tiene registrados todos los actores que pedía.')

        try:
            actor = Actor.objects.select_for_update().select_related('usuario').get(uuid=actor_id)
        except (Actor.DoesNotExist, ValueError, TypeError, ValidationError):
            raise RegistroPosteriorError('Selecciona el actor que realizó la simulación.')
        if actor.estado != Actor.EstadoActor.ACTIVO:
            raise RegistroPosteriorError(f'{actor.usuario.nombre} está inactivo.')
        if solicitud.asignaciones.filter(actor=actor, estado__in=ESTADOS_QUE_OCUPAN).exists():
            raise RegistroPosteriorError(f'{actor.usuario.nombre} ya está registrado en esta simulación.')

        inicio = _a_hora(hora_inicio, 'inicio') if hora_inicio else solicitud.hora_inicio
        fin = _a_hora(hora_fin, 'fin') if hora_fin else solicitud.hora_fin
        if fin <= inicio:
            raise RegistroPosteriorError('La hora de fin debe ser posterior a la hora de inicio.')

        choque = _conflicto(actor, solicitud, inicio, fin)
        if choque:
            raise RegistroPosteriorError(
                f'{actor.usuario.nombre} ya tiene la simulación {choque.solicitud.numero_solicitud} '
                'en ese horario.'
            )

        vigente = TarifaActor.vigente_en(actor, solicitud.fecha_evento)
        asignacion = Asignacion.objects.create(
            solicitud=solicitud, actor=actor,
            estado=Asignacion.Estado.EJECUTADA,
            hora_inicio_real=inicio, hora_fin_real=fin,
            tarifa_aplicada=vigente.monto if vigente else actor.tarifa,
        )

        cambios = [
            ('actor_registrado_posterior', None, actor.usuario.nombre),
            ('horario_real', None, f'{inicio:%H:%M} - {fin:%H:%M}'),
        ]
        estado_anterior = solicitud.estado
        completada = (
            solicitud.estado != Solicitud.Estado.COMPLETADA
            and cupos_sin_actor(solicitud) == 0
            and not solicitud.asignaciones.filter(estado__in=ESTADOS_PENDIENTES).exists()
        )
        if completada:
            solicitud.estado = Solicitud.Estado.COMPLETADA
            solicitud.save()
            cambios.append(('estado', estado_anterior, solicitud.estado))

        registrar_cambios(
            solicitud.cliente, 'Actor registrado después de la simulación', cambios,
            realizado_por=realizado_por, ip_origen=ip_origen,
        )

    notificar(
        actor.usuario,
        f'Registramos tu participación en la simulación {solicitud.numero_solicitud} del '
        f'{solicitud.fecha_evento:%d/%m/%Y} ({inicio:%H:%M} a {fin:%H:%M}). '
        'Las horas ya cuentan para tu pago del mes.',
        asunto='Registramos tu participación en una simulación',
        enlace=reverse('simulactores:dashboard_actor'),
    )
    if completada:
        notificar(
            solicitud.cliente,
            f'Tu solicitud {solicitud.numero_solicitud} quedó como Completada.',
            asunto='Tu simulación quedó completada',
            enlace=reverse('simulactores:detalle_solicitud', args=[solicitud.uuid]),
        )
    return asignacion
