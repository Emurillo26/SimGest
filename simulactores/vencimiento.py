"""Cierre automático de solicitudes cuya fecha de evento ya pasó.

Una solicitud Pendiente, En Revisión o Aprobada que llega a su fecha sin tener
todos sus actores confirmados ya no se puede atender: pasa a «Cancelada» con el
motivo «Cerrada automáticamente…» (no existe un estado «Vencida»), se liberan los
actores que tuviera apartados y se avisa al cliente. Si la simulación sí se hizo,
el administrador aún puede registrar qué actor la realizó (T09).

Las que ya están en Actor Asignado o Confirmada no se tocan: la simulación pudo
realizarse y el administrador las marca como Completada.

Se ejecuta (1) al abrir las listas y paneles de solicitudes y (2) con el comando
`python manage.py marcar_solicitudes_vencidas`, pensado para una tarea diaria.
"""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import Asignacion, Solicitud
from .utils import notificar, registrar_cambios

ESTADOS_QUE_VENCEN = (
    Solicitud.Estado.PENDIENTE,
    Solicitud.Estado.EN_REVISION,
    Solicitud.Estado.APROBADA,
)


def solicitudes_por_vencer():
    return Solicitud.objects.filter(
        estado__in=ESTADOS_QUE_VENCEN, fecha_evento__lt=timezone.localdate(),
    )


def cerrar_vencidas():
    """Cierra como Canceladas las solicitudes con fecha pasada. Devuelve cuántas fueron."""
    marcadas = 0
    for pk in list(solicitudes_por_vencer().values_list('pk', flat=True)):
        with transaction.atomic():
            solicitud = (
                Solicitud.objects.select_for_update().select_related('cliente').get(pk=pk)
            )
            # Pudo cambiar entre la consulta y el bloqueo.
            if solicitud.estado not in ESTADOS_QUE_VENCEN or solicitud.fecha_evento >= timezone.localdate():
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
                solicitud.cliente, 'Solicitud cerrada automáticamente por fecha pasada', cambios,
                realizado_por=None, ip_origen=None,
            )
        marcadas += 1

        notificar(
            solicitud.cliente,
            f'Tu solicitud {solicitud.numero_solicitud} se cerró como cancelada: la fecha del evento '
            f'({solicitud.fecha_evento:%d/%m/%Y}) ya pasó sin que se concretara. '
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
