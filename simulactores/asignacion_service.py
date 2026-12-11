"""Lógica de asignación de actores (HU-39, HU-44 y HU-45).
Se deja separada de las vistas para que otras historias (por ejemplo, la
consulta de disponibilidad del administrador o el rechazo del actor) puedan
reutilizar las mismas reglas.
"""
from collections import namedtuple
from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse

from .models import Actor, Asignacion, Disponibilidad, Solicitud, TarifaActor
from .utils import notificar, registrar_cambios

ESTADOS_VIGENTES = (Asignacion.Estado.PENDIENTE, Asignacion.Estado.CONFIRMADA)
ESTADOS_PARA_ASIGNAR = (Solicitud.Estado.APROBADA, Solicitud.Estado.ACTOR_ASIGNADO)
ESTADOS_PARA_REASIGNAR = (Solicitud.Estado.ACTOR_ASIGNADO, Solicitud.Estado.CONFIRMADA)

MENSAJE_SIN_ACTORES = (
    'No hay actores disponibles. Prueba revisando fechas alternativas '
    'para esta simulación.'
)

# exceptuable: el único problema es que no marcó disponibilidad (T08 permite asignarlo como excepción).
Disponibilidad_actor = namedtuple('Disponibilidad_actor', 'disponible motivo exceptuable', defaults=(False,))


def horario_cubierto(tramos, inicio, fin):
    """True si los tramos (hora_inicio, hora_fin) juntos cubren todo el horario inicio-fin.

    Dos bloques libres pegados (8:00-10:00 y 10:00-12:00) cuentan como uno solo.
    """
    actual = inicio
    for desde, hasta in sorted(tramos):
        if desde > actual:
            break
        if hasta > actual:
            actual = hasta
        if actual >= fin:
            return True
    return actual >= fin


class AsignacionError(Exception):
    """Error de negocio que se le muestra tal cual al administrador."""


# --- HU-39: validar la disponibilidad -------------------------

def validar_disponibilidad(actor, solicitud):
    """Dice si el actor puede cubrir la fecha y el horario de la solicitud.

    Reglas, en este orden:
      1. El actor debe estar activo.
      2. No puede tener un bloqueo que se cruce con el horario.
      3. Sus bloques «Disponible» (uno o varios seguidos) deben cubrir todo el horario.
      4. No puede tener otra simulación asignada que se cruce (conflicto de agenda).
    """
    if actor.estado != Actor.EstadoActor.ACTIVO:
        return Disponibilidad_actor(False, 'El actor está inactivo.')

    bloques = Disponibilidad.objects.filter(actor=actor, fecha=solicitud.fecha_evento)

    if bloques.filter(
        tipo_bloque=Disponibilidad.TipoBloque.BLOQUEADO,
        hora_inicio__lt=solicitud.hora_fin,
        hora_fin__gt=solicitud.hora_inicio,
    ).exists():
        return Disponibilidad_actor(False, 'El actor bloqueó esa fecha u horario.')

    libres = bloques.filter(tipo_bloque=Disponibilidad.TipoBloque.DISPONIBLE).values_list('hora_inicio', 'hora_fin')
    if not horario_cubierto(libres, solicitud.hora_inicio, solicitud.hora_fin):
        return Disponibilidad_actor(
            False, 'El actor no tiene disponibilidad registrada para esa fecha y hora.', True
        )

    conflicto = Asignacion.objects.filter(
        actor=actor,
        estado__in=ESTADOS_VIGENTES,
        solicitud__fecha_evento=solicitud.fecha_evento,
        solicitud__hora_inicio__lt=solicitud.hora_fin,
        solicitud__hora_fin__gt=solicitud.hora_inicio,
    ).exclude(solicitud=solicitud).exclude(
        solicitud__estado=Solicitud.Estado.CANCELADA
    ).select_related('solicitud').first()
    if conflicto:
        return Disponibilidad_actor(
            False,
            f'Conflicto de agenda: ya tiene la simulación {conflicto.solicitud.numero_solicitud} '
            'en esa fecha y hora.',
        )

    return Disponibilidad_actor(True, '')


# --- Consultas de apoyo ------------------------------------------------------

def asignaciones_vigentes(solicitud):
    return solicitud.asignaciones.filter(estado__in=ESTADOS_VIGENTES).select_related('actor__usuario')


def rechazos(solicitud):
    """Asignaciones que el actor rechazó (para explicarle al administrador por qué falta un actor)."""
    return list(
        solicitud.asignaciones.filter(estado=Asignacion.Estado.RECHAZADA)
        .select_related('actor__usuario').order_by('-id_asignacion')
    )


def cupos_libres(solicitud):
    return max(solicitud.cantidad_interpretes - asignaciones_vigentes(solicitud).count(), 0)


def edad_de(actor):
    if not actor.fecha_nacimiento:
        return None
    hoy = date.today()
    nac = actor.fecha_nacimiento
    return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


def candidatos(solicitud, excluir_actor_ids=(), filtro=None):
    """Actores activos con su veredicto de disponibilidad para la solicitud.

    No se ofrecen los que ya cubren la solicitud ni los que la rechazaron.
    """
    descartados = set(excluir_actor_ids) | set(
        solicitud.asignaciones.filter(
            estado__in=ESTADOS_VIGENTES + (Asignacion.Estado.RECHAZADA,)
        ).values_list('actor_id', flat=True)
    )
    filas = []
    actores = (
        Actor.objects.filter(estado=Actor.EstadoActor.ACTIVO)
        .exclude(pk__in=descartados)
        .select_related('usuario').prefetch_related('habilidades')
        .order_by('usuario__nombre')
    )
    if filtro is not None:
        actores = filtro.filtrar_fisico(actores)
    for actor in actores:
        veredicto = validar_disponibilidad(actor, solicitud)
        filas.append({
            'actor': actor,
            'edad': edad_de(actor),
            'habilidades': [h.nombre for h in actor.habilidades.all()],
            'disponible': veredicto.disponible,
            'motivo': veredicto.motivo,
            'exceptuable': veredicto.exceptuable,
        })
    # Primero los disponibles.
    filas.sort(key=lambda f: (not f['disponible'], f['actor'].usuario.nombre))
    return filas


def _tarifa_para(actor, solicitud):
    vigente = TarifaActor.vigente_en(actor, solicitud.fecha_evento)
    return vigente.monto if vigente else actor.tarifa


def _nombre(actor):
    return actor.usuario.nombre


# --- HU-44: asignar ----------------------------------------------------------

MAX_MOTIVO_EXCEPCION = 200


def _motivo_excepcion(motivo):
    motivo = (motivo or '').strip()
    if not motivo:
        raise AsignacionError('Escribe el motivo de la excepción manual (por ejemplo, «Coordinado por teléfono»).')
    if len(motivo) > MAX_MOTIVO_EXCEPCION:
        raise AsignacionError(f'El motivo de la excepción no puede superar los {MAX_MOTIVO_EXCEPCION} caracteres.')
    return motivo


def asignar_actor(solicitud, actor_id, realizado_por=None, ip_origen=None, excepcion_manual=False,
                  motivo_excepcion=''):
    """Asigna un actor disponible a la solicitud. Devuelve la Asignacion creada.

    Si dos administradores asignan al mismo actor a la vez, gana el primero que
    guarda: el segundo ve el conflicto de agenda porque se vuelve a validar
    dentro de la transacción, con la fila del actor bloqueada.
    """
    with transaction.atomic():
        solicitud = Solicitud.objects.select_for_update().select_related('cliente').get(pk=solicitud.pk)

        if solicitud.estado not in ESTADOS_PARA_ASIGNAR:
            raise AsignacionError(
                f'No se puede asignar un actor: la solicitud está en estado «{solicitud.estado}». '
                'Debe estar Aprobada.'
            )
        if cupos_libres(solicitud) == 0:
            raise AsignacionError('Esta solicitud ya tiene todos los actores que necesita.')

        # La excepción manual solo vale para cubrir a un actor que rechazó (reemplazo).
        actor, es_excepcion = _actor_validado(
            solicitud, actor_id, excepcion_manual=excepcion_manual and bool(rechazos(solicitud)))
        motivo = _motivo_excepcion(motivo_excepcion) if es_excepcion else None
        asignacion = Asignacion.objects.create(
            solicitud=solicitud, actor=actor,
            estado=Asignacion.Estado.PENDIENTE,
            tarifa_aplicada=_tarifa_para(actor, solicitud),
            excepcion_manual=es_excepcion,
            motivo_excepcion=motivo,
        )

        cambios = [('actor_asignado', None, _nombre(actor))]
        if es_excepcion:
            cambios.append(('excepcion_manual', None, f'Sí: {motivo}'))
        estado_anterior = solicitud.estado
        if cupos_libres(solicitud) == 0 and solicitud.estado != Solicitud.Estado.ACTOR_ASIGNADO:
            solicitud.estado = Solicitud.Estado.ACTOR_ASIGNADO
            solicitud.save()
            cambios.append(('estado', estado_anterior, solicitud.estado))

        registrar_cambios(
            solicitud.cliente, 'Actor asignado por administrador', cambios,
            realizado_por=realizado_por, ip_origen=ip_origen,
        )

    # Al actor lo avisa la señal de HU-30; aquí se avisa al cliente.
    notificar(
        solicitud.cliente,
        f'Ya asignamos un actor a tu solicitud {solicitud.numero_solicitud}.',
        asunto='Actor asignado a tu simulación',
        enlace=reverse('simulactores:detalle_solicitud', args=[solicitud.uuid]),
    )
    return asignacion


# --- HU-45: reasignar --------------------------------------------------------

def reasignar_actor(solicitud, asignacion_id, actor_id, realizado_por=None, ip_origen=None,
                    excepcion_manual=False, motivo_excepcion=''):
    """Reemplaza a un actor ya asignado por otro disponible.

    La asignación anterior queda Cancelada (el actor anterior queda libre y la
    señal de HU-30 le avisa) y se crea una nueva Pendiente para el reemplazo.
    """
    with transaction.atomic():
        solicitud = Solicitud.objects.select_for_update().select_related('cliente').get(pk=solicitud.pk)

        if solicitud.estado not in ESTADOS_PARA_REASIGNAR:
            raise AsignacionError(
                f'No se puede reasignar: la solicitud está en estado «{solicitud.estado}».'
            )
        try:
            anterior = solicitud.asignaciones.filter(
                uuid=asignacion_id, estado__in=ESTADOS_VIGENTES
            ).select_related('actor__usuario').first()
        except (ValueError, TypeError, ValidationError):
            anterior = None
        if not anterior:
            raise AsignacionError('Selecciona el actor que quieres reemplazar.')

        # El actor que sale no puede volver a elegirse como su propio reemplazo.
        if str(anterior.actor.uuid) == str(actor_id):
            raise AsignacionError('Elige un actor distinto al que vas a reemplazar.')

        nuevo, es_excepcion = _actor_validado(solicitud, actor_id, excepcion_manual=excepcion_manual)
        motivo = _motivo_excepcion(motivo_excepcion) if es_excepcion else None

        anterior.estado = Asignacion.Estado.CANCELADA
        anterior.cambio_solicitado = False  # si había un cambio pendiente, ya quedó resuelto con el reemplazo
        anterior.save()
        asignacion = Asignacion.objects.create(
            solicitud=solicitud, actor=nuevo,
            estado=Asignacion.Estado.PENDIENTE,
            tarifa_aplicada=_tarifa_para(nuevo, solicitud),
            excepcion_manual=es_excepcion,
            motivo_excepcion=motivo,
        )

        cambios = [('actor_asignado', _nombre(anterior.actor), _nombre(nuevo))]
        if es_excepcion:
            cambios.append(('excepcion_manual', None, f'Sí: {motivo}'))
        # El reemplazo debe confirmar su participación: vuelve a «Actor Asignado».
        if solicitud.estado != Solicitud.Estado.ACTOR_ASIGNADO:
            cambios.append(('estado', solicitud.estado, Solicitud.Estado.ACTOR_ASIGNADO))
            solicitud.estado = Solicitud.Estado.ACTOR_ASIGNADO
            solicitud.save()

        registrar_cambios(
            solicitud.cliente, 'Actor reasignado por administrador', cambios,
            realizado_por=realizado_por, ip_origen=ip_origen,
        )

    notificar(
        solicitud.cliente,
        f'Cambiamos el actor de tu solicitud {solicitud.numero_solicitud}. '
        'Tu simulación sigue en pie con el mismo horario.',
        asunto='Cambio de actor en tu simulación',
        enlace=reverse('simulactores:detalle_solicitud', args=[solicitud.uuid]),
    )
    return asignacion


def problema_para_aprobar_y_asignar(solicitud):
    """M08: texto del motivo por el que no se puede aprobar y asignar en un solo paso, o None si sí se puede.

    Se aplican las mismas validaciones de estado que al aprobar a mano (`motivo_no_puede_pasar_a`).
    """
    if solicitud.estado != Solicitud.Estado.EN_REVISION:
        return f'La solicitud está en estado «{solicitud.estado}», no «En Revisión».'
    if not solicitud.puede_transicionar_a(Solicitud.Estado.APROBADA):
        return 'La solicitud no se puede aprobar desde su estado actual.'
    if cupos_libres(solicitud) == 0:
        return 'Esta solicitud ya tiene todos los actores que necesita.'
    return solicitud.motivo_no_puede_pasar_a(Solicitud.Estado.APROBADA)


def aprobar_y_asignar(solicitud, actor_id, realizado_por=None, ip_origen=None):
    """M08: aprueba la solicitud (En Revisión → Aprobada) y le asigna el actor en una sola operación.

    Todo o nada: si el actor no se puede asignar (disponibilidad, conflicto de agenda…) la solicitud
    se queda en «En Revisión». Devuelve la Asignacion creada.
    """
    with transaction.atomic():
        solicitud = Solicitud.objects.select_for_update().select_related('cliente').get(pk=solicitud.pk)
        problema = problema_para_aprobar_y_asignar(solicitud)
        if problema:
            raise AsignacionError(f'No se puede aprobar y asignar: {problema}')

        solicitud.estado = Solicitud.Estado.APROBADA
        solicitud.save()
        registrar_cambios(
            solicitud.cliente, 'Cambio de estado por administrador',
            [('estado', Solicitud.Estado.EN_REVISION, Solicitud.Estado.APROBADA),
             ('aprobada_con_asignacion', None, 'Sí')],
            realizado_por=realizado_por, ip_origen=ip_origen,
        )
        # Si el actor no es válido, AsignacionError deshace también la aprobación.
        asignacion = asignar_actor(solicitud, actor_id, realizado_por=realizado_por, ip_origen=ip_origen)

    notificar(
        solicitud.cliente,
        f'Tu solicitud {solicitud.numero_solicitud} fue aprobada.',
        asunto='Tu solicitud fue aprobada en Simulactores',
        enlace=reverse('simulactores:detalle_solicitud', args=[solicitud.uuid]),
    )
    return asignacion


def cambios_pendientes(solicitud):
    """Asignaciones vigentes cuyo actor pidió dejar la simulación y esperan respuesta del administrador."""
    return solicitud.asignaciones.filter(
        estado__in=ESTADOS_VIGENTES, cambio_solicitado=True
    ).select_related('actor__usuario').order_by('fecha_cambio_solicitado')


def resolver_cambio(solicitud, asignacion_id, aprobar, respuesta='', realizado_por=None, ip_origen=None):
    """C-2 / R04: el administrador aprueba o deniega la solicitud de cambio de un actor.

    - Aprueba: la asignación pasa a «Rechazada» (con el motivo del actor) y, si la solicitud estaba en
      «Actor Asignado» o «Confirmada», vuelve a «Aprobada» para poder asignar un reemplazo.
    - Deniega: el actor sigue asignado, no cambia nada más y se le avisa que debe asistir.
    Devuelve la asignación.
    """
    respuesta = (respuesta or '').strip()
    if len(respuesta) > 500:
        raise AsignacionError('La respuesta no puede superar los 500 caracteres.')
    with transaction.atomic():
        solicitud = Solicitud.objects.select_for_update().select_related('cliente').get(pk=solicitud.pk)
        try:
            asignacion = solicitud.asignaciones.select_for_update().filter(
                uuid=asignacion_id, estado__in=ESTADOS_VIGENTES, cambio_solicitado=True
            ).select_related('actor__usuario').first()
        except (ValueError, TypeError, ValidationError):
            asignacion = None
        if not asignacion:
            raise AsignacionError('Esa solicitud de cambio ya no está pendiente.')
        if solicitud.estado in (Solicitud.Estado.CANCELADA, Solicitud.Estado.COMPLETADA):
            raise AsignacionError(f'La solicitud está en estado «{solicitud.estado}»: ya no admite cambios.')

        nombre = _nombre(asignacion.actor)
        asignacion.cambio_solicitado = False
        asignacion.respuesta_cambio = respuesta or None
        if aprobar:
            asignacion.estado = Asignacion.Estado.RECHAZADA
            asignacion.motivo_rechazo = asignacion.motivo_cambio
            asignacion.save()
            cambios = [
                ('cambio_actor', 'Solicitado', 'Aprobado'),
                ('estado_asignacion', 'Vigente', Asignacion.Estado.RECHAZADA),
            ]
            if solicitud.estado in (Solicitud.Estado.ACTOR_ASIGNADO, Solicitud.Estado.CONFIRMADA):
                cambios.append(('estado_solicitud', solicitud.estado, Solicitud.Estado.APROBADA))
                solicitud.estado = Solicitud.Estado.APROBADA
                solicitud.save()
            accion = 'Cambio de actor aprobado'
        else:
            asignacion.save()
            cambios = [('cambio_actor', 'Solicitado', 'Denegado')]
            accion = 'Cambio de actor denegado'
        if respuesta:
            cambios.append(('respuesta_cambio', None, respuesta))
        registrar_cambios(
            solicitud.cliente, accion, cambios, realizado_por=realizado_por, ip_origen=ip_origen,
        )

    fecha = f'{solicitud.numero_solicitud} del {solicitud.fecha_evento:%d/%m/%Y}'
    if aprobar:
        notificar(
            asignacion.actor.usuario,
            f'El administrador aprobó tu solicitud de cambio: ya no estás asignado a la simulación {fecha}.',
            asunto='Tu cambio fue aprobado',
            enlace=reverse('simulactores:dashboard_actor'),
        )
    else:
        notificar(
            asignacion.actor.usuario,
            f'El administrador no aprobó tu solicitud de cambio: sigues asignado a la simulación {fecha}.'
            + (f' Respuesta: {respuesta}' if respuesta else ''),
            asunto='Tu cambio no fue aprobado',
            enlace=reverse('simulactores:detalle_simulacion_actor', args=[solicitud.uuid]),
        )
    return asignacion


def _actor_validado(solicitud, actor_id, excepcion_manual=False):
    """Bloquea la fila del actor y vuelve a validar su disponibilidad.

    Devuelve (actor, es_excepcion). Con excepción manual se acepta a un actor que
    solo falla por no haber marcado disponibilidad; un bloqueo, un conflicto de
    agenda o un actor inactivo siguen impidiendo la asignación.
    """
    try:
        actor = Actor.objects.select_for_update().select_related('usuario').get(uuid=actor_id)
    except (Actor.DoesNotExist, ValueError, TypeError, ValidationError):
        raise AsignacionError('Selecciona un actor de la lista.')

    if solicitud.asignaciones.filter(actor=actor, estado__in=ESTADOS_VIGENTES).exists():
        raise AsignacionError(f'{_nombre(actor)} ya está asignado a esta solicitud.')

    veredicto = validar_disponibilidad(actor, solicitud)
    if veredicto.disponible:
        return actor, False
    if veredicto.exceptuable and excepcion_manual:
        return actor, True
    if veredicto.exceptuable:
        raise AsignacionError(
            f'{_nombre(actor)} no tiene disponibilidad marcada para ese horario. Si ya lo coordinaste, '
            'marca «Asignar como excepción manual».'
        )
    raise AsignacionError(f'No se puede asignar a {_nombre(actor)}. {veredicto.motivo}')