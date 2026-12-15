"""Cierre automático de solicitudes cuya simulación ya terminó (regla D-5).

- Pendiente y En Revisión: cuando termina la hora de fin del evento (no al día
  siguiente) pasan a «Cancelada» con el motivo «Cerrada automáticamente…» (no
  existe un estado «Vencida»), se liberan los actores apartados y se avisa al cliente.
- Aprobada, Actor Asignado y Confirmada: NO se cancelan solas, porque la simulación
  pudo realizarse. Quedan marcadas «Requiere atención» (Solicitud.requiere_atencion)
  para que el administrador registre quién la realizó (T09) o la cancele.
- Una solicitud con Actor Asignado o Confirmada que se quedó sin ningún actor
  vigente (todos rechazaron o se cancelaron) vuelve a Aprobada para reasignar.

Se ejecuta (1) al abrir las listas y paneles de solicitudes y (2) con
`python manage.py marcar_solicitudes_vencidas`, que un timer de systemd corre cada
15 minutos (ver deploy/simgest-vencimientos.timer).
"""
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .asignacion_posterior import ESTADOS_ACTIVAS, simulacion_terminada
from .models import Asignacion, Solicitud
from .utils import notificar, registrar_cambios

ESTADOS_QUE_VENCEN = (
    Solicitud.Estado.PENDIENTE,
    Solicitud.Estado.EN_REVISION,
)
ESTADOS_CON_ACTOR = (
    Solicitud.Estado.ACTOR_ASIGNADO,
    Solicitud.Estado.CONFIRMADA,
)
ASIGNACIONES_VIGENTES = (
    Asignacion.Estado.PENDIENTE,
    Asignacion.Estado.CONFIRMADA,
    Asignacion.Estado.EJECUTADA,
)


def solicitudes_por_vencer(ahora=None):
    """Pendientes y En Revisión cuya hora de fin ya pasó (hora local de Costa Rica)."""
    ahora = ahora or timezone.localtime()
    return Solicitud.objects.filter(estado__in=ESTADOS_QUE_VENCEN).filter(
        Q(fecha_evento__lt=ahora.date())
        | Q(fecha_evento=ahora.date(), hora_fin__lte=ahora.time())
    )


def solicitudes_que_requieren_atencion(ahora=None):
    """Aprobadas, con Actor Asignado o Confirmadas cuya simulación ya terminó (D-5)."""
    ahora = ahora or timezone.localtime()
    return Solicitud.objects.filter(estado__in=ESTADOS_ACTIVAS).filter(
        Q(fecha_evento__lt=ahora.date())
        | Q(fecha_evento=ahora.date(), hora_fin__lte=ahora.time())
    )


def devolver_a_aprobada_sin_actor():
    """Actor Asignado o Confirmada sin ningún actor vigente vuelve a Aprobada. Devuelve cuántas."""
    devueltas = 0
    candidatas = Solicitud.objects.filter(estado__in=ESTADOS_CON_ACTOR).exclude(
        asignaciones__estado__in=ASIGNACIONES_VIGENTES
    )
    for pk in list(candidatas.values_list('pk', flat=True)):
        with transaction.atomic():
            solicitud = Solicitud.objects.select_for_update().select_related('cliente').get(pk=pk)
            if solicitud.estado not in ESTADOS_CON_ACTOR:
                continue
            if solicitud.asignaciones.filter(estado__in=ASIGNACIONES_VIGENTES).exists():
                continue
            anterior = solicitud.estado
            solicitud.estado = Solicitud.Estado.APROBADA
            solicitud.save()
            registrar_cambios(
                solicitud.cliente, 'Solicitud devuelta a Aprobada: no quedó ningún actor vigente',
                [('estado', anterior, Solicitud.Estado.APROBADA)],
                realizado_por=None, ip_origen=None,
            )
        devueltas += 1
    return devueltas


def cerrar_vencidas():
    """Aplica la regla D-5. Devuelve cuántas solicitudes se cerraron como Canceladas."""
    devolver_a_aprobada_sin_actor()
    marcadas = 0
    ahora = timezone.localtime()
    for pk in list(solicitudes_por_vencer(ahora).values_list('pk', flat=True)):
        with transaction.atomic():
            solicitud = (
                Solicitud.objects.select_for_update().select_related('cliente').get(pk=pk)
            )
            # Pudo cambiar entre la consulta y el bloqueo.
            if solicitud.estado not in ESTADOS_QUE_VENCEN or not simulacion_terminada(solicitud, ahora):
                continue

            estado_anterior = solicitud.estado
            apartados = list(
                solicitud.asignaciones.filter(
                    estado__in=(Asignacion.Estado.PENDIENTE, Asignacion.Estado.CONFIRMADA)
                ).select_related('actor__usuario')
            )
            solicitud.asignaciones.filter(
                pk__in=[a.pk for a in apartados]
            ).update(estado=Asignacion.Estado.CANCELADA)

            solicitud.estado = Solicitud.Estado.CANCELADA
            solicitud.motivo_cancelacion = Solicitud.MOTIVO_CIERRE_AUTOMATICO
            solicitud.save()

            cambios = [('estado', estado_anterior, Solicitud.Estado.CANCELADA)]
            if apartados:
                cambios.append(('asignaciones_liberadas', None, len(apartados)))
            registrar_cambios(
                solicitud.cliente, 'Solicitud cerrada automáticamente al terminar la hora del evento', cambios,
                realizado_por=None, ip_origen=None,
            )
        marcadas += 1

        notificar(
            solicitud.cliente,
            f'Tu solicitud {solicitud.numero_solicitud} se cerró como cancelada: la fecha del evento '
            f'({solicitud.fecha_evento:%d/%m/%Y}, hasta las {solicitud.hora_fin:%H:%M}) ya pasó sin que se concretara. '
            'Si aún necesitas la simulación, crea una nueva solicitud.',
            asunto='Tu solicitud se cerró en Simulactores',
            enlace=reverse('simulactores:detalle_solicitud', args=[solicitud.uuid]),
        )
        for a in apartados:
            notificar(
                a.actor.usuario,
                f'La simulación {solicitud.numero_solicitud} fue cerrada porque su fecha ya pasó. Ya no debes asistir.',
                asunto='Simulación cerrada',
                enlace=reverse('simulactores:dashboard_actor'),
            )
    return marcadas
