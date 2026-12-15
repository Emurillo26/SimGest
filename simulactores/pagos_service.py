"""Pagos a actores: cálculo del monto pendiente y registro con trazabilidad
(HU-43) y reporte mensual de horas/monto consolidado por actor (HU-41)."""
import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from .models import Actor, Asignacion, Pago, TarifaModalidad
from .montos import formato_colones
from .utils import registrar_cambios

CENTAVOS = Decimal('0.01')
HORAS_PREPARACION = Decimal('1')


class PagoError(Exception):
    """Error de negocio que se muestra tal cual al administrador."""


# --- Monto pendiente --------------------------------------------------------

def _horas(asignacion):
    """Horas reales si ya se registraron; si no, las horas agendadas."""
    reales = asignacion.horas_ejecutadas()
    if reales is not None:
        return Decimal(str(round(reales, 4)))
    solicitud = asignacion.solicitud
    inicio = datetime.combine(solicitud.fecha_evento, solicitud.hora_inicio)
    fin = datetime.combine(solicitud.fecha_evento, solicitud.hora_fin)
    return Decimal(str((fin - inicio).total_seconds() / 3600))


def tarifa_hora_de(asignacion):
    """Tarifa por hora de la modalidad, fijada al crear la solicitud (T02)."""
    solicitud = asignacion.solicitud
    tarifa = solicitud.tarifa_hora
    if tarifa is None:
        tarifa = TarifaModalidad.monto_de(solicitud.modalidad)
    return Decimal(tarifa) if tarifa is not None else Decimal('0')


def desglose_asignacion(asignacion):
    """Cómo se calcula el pago de una simulación (T03).

    Se pagan las horas de la simulación más una hora de preparación, siempre,
    a la tarifa por hora de la modalidad (virtual o presencial).
    """
    horas = _horas(asignacion)
    horas_pago = horas + HORAS_PREPARACION
    tarifa = tarifa_hora_de(asignacion)
    return {
        'horas': horas,
        'preparacion': HORAS_PREPARACION,
        'horas_pago': horas_pago,
        'tarifa': tarifa,
        'monto': (tarifa * horas_pago).quantize(CENTAVOS, rounding=ROUND_HALF_UP),
    }


def monto_asignacion(asignacion):
    """Cuánto se le debe al actor por una simulación ejecutada."""
    return desglose_asignacion(asignacion)['monto']


def asignaciones_ejecutadas(actor, mes, anio):
    return list(
        Asignacion.objects
        .filter(
            actor=actor,
            estado=Asignacion.Estado.EJECUTADA,
            solicitud__fecha_evento__month=mes,
            solicitud__fecha_evento__year=anio,
        )
        .select_related('solicitud', 'actor')
        .order_by('solicitud__fecha_evento', 'solicitud__hora_inicio')
    )


def ids_pagadas(asignaciones):
    """Ids de las asignaciones que ya quedaron incluidas en un pago en estado Pagado."""
    return set(
        Asignacion.objects
        .filter(pk__in=[a.pk for a in asignaciones], pagos__estado=Pago.Estado.PAGADO)
        .values_list('pk', flat=True)
    )


def monto_pendiente(actor, mes, anio):
    """(total, [(asignacion, monto), ...]) de las simulaciones ejecutadas del período que aún no se pagan."""
    ejecutadas = asignaciones_ejecutadas(actor, mes, anio)
    pagadas = ids_pagadas(ejecutadas)
    filas = []
    for a in ejecutadas:
        if a.pk in pagadas:
            continue
        a.desglose = desglose_asignacion(a)
        filas.append((a, a.desglose['monto']))
    return sum((m for _, m in filas), Decimal('0.00')), filas


def pago_del_periodo(actor, mes, anio):
    """El pago del período: el que está Pagado si hay uno; si no, el último registrado."""
    pagos = Pago.objects.filter(actor=actor, periodo_mes=mes, periodo_anio=anio)
    return pagos.filter(estado=Pago.Estado.PAGADO).order_by('pk').first() or pagos.order_by('-pk').first()


# --- HU-41 / T11: reporte de horas por período (semana, mes o trimestre) ----
# Los pagos se registran por mes; el reporte puede agrupar por semana, mes o
# trimestre. Una simulación está pagada si quedó ligada a un pago en estado Pagado.

NOMBRES_MES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
               'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']


def rango_mes(mes, anio):
    return date(anio, mes, 1), date(anio, mes, calendar.monthrange(anio, mes)[1])


def rango_trimestre(trimestre, anio):
    primer_mes = (trimestre - 1) * 3 + 1
    return date(anio, primer_mes, 1), rango_mes(primer_mes + 2, anio)[1]


def rango_semana(fecha):
    lunes = fecha - timedelta(days=fecha.weekday())
    return lunes, lunes + timedelta(days=6)


def etiqueta_periodo(tipo, desde, hasta):
    if tipo == 'semana':
        return f"Semana del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"
    if tipo == 'trimestre':
        trimestre = (desde.month - 1) // 3 + 1
        return (f"Trimestre {trimestre} {desde.year} "
                f"({NOMBRES_MES[desde.month - 1]} a {NOMBRES_MES[hasta.month - 1]})")
    return f"{NOMBRES_MES[desde.month - 1].capitalize()} {desde.year}"


def asignaciones_ejecutadas_rango(desde, hasta, actor=None):
    asignaciones = (
        Asignacion.objects
        .filter(
            estado=Asignacion.Estado.EJECUTADA,
            solicitud__fecha_evento__gte=desde,
            solicitud__fecha_evento__lte=hasta,
        )
        .select_related('solicitud__escuela', 'actor__usuario')
        .order_by('actor__usuario__nombre', 'solicitud__fecha_evento', 'solicitud__hora_inicio')
    )
    if actor is not None:
        asignaciones = asignaciones.filter(actor=actor)
    return asignaciones


def asignaciones_ejecutadas_periodo(mes, anio):
    return asignaciones_ejecutadas_rango(*rango_mes(mes, anio))


def _estado_actor(pagado, pendiente):
    if pendiente == 0:
        return 'Pagado'
    return 'Parcial' if pagado > 0 else 'Pendiente'


def reporte_periodo(desde, hasta, actor=None):
    asignaciones = list(asignaciones_ejecutadas_rango(desde, hasta, actor))
    pagadas = ids_pagadas(asignaciones)

    filas_por_actor = {}
    for asignacion in asignaciones:
        solicitud = asignacion.solicitud
        desglose = desglose_asignacion(asignacion)
        pagada = asignacion.pk in pagadas
        resumen = filas_por_actor.setdefault(asignacion.actor_id, {
            'actor': asignacion.actor,
            'horas': Decimal('0'), 'horas_pago': Decimal('0'),
            'monto': Decimal('0.00'), 'pagado': Decimal('0.00'), 'pendiente': Decimal('0.00'),
            'detalle': [],
        })
        resumen['horas'] += desglose['horas']
        resumen['horas_pago'] += desglose['horas_pago']
        resumen['monto'] += desglose['monto']
        resumen['pagado' if pagada else 'pendiente'] += desglose['monto']
        resumen['detalle'].append({
            'asignacion': asignacion,
            'solicitud': solicitud,
            'inicio': asignacion.hora_inicio_real or solicitud.hora_inicio,
            'fin': asignacion.hora_fin_real or solicitud.hora_fin,
            'horas': desglose['horas'],
            'desglose': desglose,
            'monto': desglose['monto'],
            'pagada': pagada,
            'estado_pago': 'Pagado' if pagada else 'Pendiente',
        })

    filas = sorted(filas_por_actor.values(), key=lambda f: f['actor'].usuario.nombre)
    for fila in filas:
        fila['estado_pago'] = _estado_actor(fila['pagado'], fila['pendiente'])

    def total(clave, inicial):
        return sum((f[clave] for f in filas), inicial)

    # Pagos registrados por un monto distinto al que calculó el sistema.
    diferencias = []
    pagos = (
        Pago.objects.filter(estado=Pago.Estado.PAGADO, asignaciones__in=asignaciones,
                            monto_calculado__isnull=False)
        .select_related('actor__usuario').distinct().order_by('periodo_anio', 'periodo_mes', 'pk')
    )
    for pago in pagos:
        if pago.monto_total != pago.monto_calculado:
            diferencias.append({
                'pago': pago,
                'actor': pago.actor,
                'periodo': _periodo(pago.periodo_mes, pago.periodo_anio),
                'calculado': pago.monto_calculado,
                'pagado': pago.monto_total,
                'diferencia': pago.monto_total - pago.monto_calculado,
            })

    return {
        'desde': desde,
        'hasta': hasta,
        'filas': filas,
        'simulaciones': len({a.solicitud_id for a in asignaciones}),
        'participaciones': len(asignaciones),
        'total_horas': total('horas', Decimal('0')),
        'total_horas_pago': total('horas_pago', Decimal('0')),
        'total_monto': total('monto', Decimal('0.00')),
        'total_pagado': total('pagado', Decimal('0.00')),
        'total_pendiente': total('pendiente', Decimal('0.00')),
        'hay_registros': bool(filas),
        'diferencias': diferencias,
        'total_diferencia': sum((d['diferencia'] for d in diferencias), Decimal('0.00')),
    }


def reporte_mensual(mes, anio, actor=None):
    resultado = reporte_periodo(*rango_mes(mes, anio), actor=actor)
    resultado.update({'mes': mes, 'anio': anio})
    return resultado


# --- HU-42: detalle de horas de un actor (solo lectura) ----------------------

def detalle_horas_actor(actor, desde, hasta):
    resultado = reporte_periodo(desde, hasta, actor=actor)
    filas = resultado['filas'][0]['detalle'] if resultado['filas'] else []
    return {
        'filas': filas,
        'total_horas': resultado['total_horas'],
        'total_horas_pago': resultado['total_horas_pago'],
        'total_monto': resultado['total_monto'],
        'total_pagado': resultado['total_pagado'],
        'total_pendiente': resultado['total_pendiente'],
    }


# --- Registro ---------------------------------------------------------------

def _periodo(mes, anio):
    return f'{int(mes):02d}/{anio}'


class MontoDistintoError(PagoError):
    """El monto no coincide con el calculado y falta confirmarlo."""


def registrar_pago(*, actor, mes, anio, monto, fecha_pago, metodo, referencia,
                   confirmar_diferencia=False, realizado_por=None, ip_origen=None):
    """Registra el pago de las simulaciones del mes que aún no se pagan.

    Si el mes ya tenía un pago y después se registraron más simulaciones,
    este pago queda como complementario y cubre solo esas simulaciones.
    """
    with transaction.atomic():
        Actor.objects.select_for_update().get(pk=actor.pk)   # un pago a la vez por actor
        del_periodo = Pago.objects.filter(actor=actor, periodo_mes=mes, periodo_anio=anio)
        ya_pagado = del_periodo.filter(estado=Pago.Estado.PAGADO).exists()

        pendiente, filas = monto_pendiente(actor, mes, anio)
        if not filas:
            if ya_pagado:
                raise PagoError(
                    f'El período {_periodo(mes, anio)} de {actor.usuario.nombre} ya está pagado '
                    'y no tiene simulaciones pendientes.'
                )
            raise PagoError(
                f'{actor.usuario.nombre} no tiene monto pendiente en {_periodo(mes, anio)}: '
                'no hay simulaciones ejecutadas en ese período.'
            )
        if monto != pendiente and not confirmar_diferencia:
            raise MontoDistintoError(
                f'El monto ingresado ({formato_colones(monto)}) es distinto al calculado ({formato_colones(pendiente)}). '
                'Si es correcto, marca «Confirmo el monto» y vuelve a registrar.'
            )

        # Se reutiliza un registro Pendiente o Anulado del período, si lo hay.
        existente = del_periodo.exclude(estado=Pago.Estado.PAGADO).order_by('-pk').first()
        estado_anterior = existente.estado if existente else None
        pago = existente or Pago(actor=actor, periodo_mes=mes, periodo_anio=anio)
        pago.monto_total = monto
        pago.monto_calculado = pendiente
        pago.complementario = ya_pagado
        pago.fecha_pago = fecha_pago
        pago.metodo_pago = metodo
        pago.referencia = referencia
        pago.estado = Pago.Estado.PAGADO
        pago.save()
        pago.asignaciones.set([a for a, _ in filas])

        cambios = [
            ('periodo', None, _periodo(mes, anio)),
            ('estado_pago', estado_anterior, Pago.Estado.PAGADO),
            ('monto_pendiente_calculado', None, pendiente),
            ('monto_pagado', None, monto),
            ('metodo_pago', None, metodo),
            ('referencia', None, referencia),
            ('fecha_pago', None, fecha_pago),
        ]
        if ya_pagado:
            cambios.append(('pago_complementario', None, 'Sí'))
        if monto != pendiente:
            cambios.append(('diferencia_confirmada', None, monto - pendiente))
        registrar_cambios(
            actor.usuario, 'Pago registrado', cambios,
            realizado_por=realizado_por, ip_origen=ip_origen,
        )
    return pago


# --- Modificar o anular -----------------------------------------------------

MENSAJE_CONFIRMACION = (
    'Este pago ya está confirmado como Pagado. Debes confirmar que quieres continuar.'
)


def _exigir_confirmacion(pago, confirmado):
    if pago.estado == Pago.Estado.PAGADO and not confirmado:
        raise PagoError(MENSAJE_CONFIRMACION)


def modificar_pago(pago, *, monto, fecha_pago, metodo, referencia, confirmado,
                   realizado_por=None, ip_origen=None):
    with transaction.atomic():
        pago = Pago.objects.select_for_update().select_related('actor__usuario').get(pk=pago.pk)
        if pago.estado == Pago.Estado.ANULADO:
            raise PagoError('Un pago anulado no se puede modificar.')
        _exigir_confirmacion(pago, confirmado)

        nuevos = {
            'monto_total': monto, 'fecha_pago': fecha_pago,
            'metodo_pago': metodo, 'referencia': referencia,
        }
        cambios = []
        for campo, nuevo in nuevos.items():
            anterior = getattr(pago, campo)
            if anterior != nuevo:
                cambios.append((campo, anterior, nuevo))
                setattr(pago, campo, nuevo)
        if not cambios:
            raise PagoError('No hiciste ningún cambio en el pago.')

        pago.save()
        registrar_cambios(
            pago.actor.usuario, 'Pago modificado', cambios,
            realizado_por=realizado_por, ip_origen=ip_origen,
        )
    return pago


def anular_pago(pago, *, motivo, confirmado, realizado_por=None, ip_origen=None):
    motivo = (motivo or '').strip()
    with transaction.atomic():
        pago = Pago.objects.select_for_update().select_related('actor__usuario').get(pk=pago.pk)
        if pago.estado == Pago.Estado.ANULADO:
            raise PagoError('Este pago ya estaba anulado.')
        _exigir_confirmacion(pago, confirmado)
        if not motivo:
            raise PagoError('Indica el motivo de la anulación.')

        anterior = pago.estado
        pago.estado = Pago.Estado.ANULADO
        pago.save(update_fields=['estado'])
        registrar_cambios(
            pago.actor.usuario, 'Pago anulado',
            [('estado_pago', anterior, Pago.Estado.ANULADO), ('motivo_anulacion', None, motivo)],
            realizado_por=realizado_por, ip_origen=ip_origen,
        )
    return pago

# --- C-4 / M05: lo que el contador cobra a cada escuela por mes ------------------

SIN_ESCUELA = 'Sin escuela'


def cobro_por_escuela(mes, anio):
    """Horas y monto a cobrar por escuela en un mes, con las simulaciones ya ejecutadas.

    Una fila por escuela: simulaciones realizadas, horas reales y monto. El monto es lo que cuesta cada
    simulación a la tarifa por hora de su modalidad (horas + hora de preparación, como en el pago a
    actores) y se suma por cada actor que la realizó. Devuelve (filas, totales).
    """
    filas = {}
    solicitudes_por_escuela = {}
    for asignacion in asignaciones_ejecutadas_periodo(mes, anio):
        solicitud = asignacion.solicitud
        nombre = solicitud.escuela.nombre if solicitud.escuela_id else SIN_ESCUELA
        fila = filas.setdefault(nombre, {
            'escuela': nombre, 'simulaciones': 0, 'horas': Decimal('0'), 'monto': Decimal('0.00')})
        desglose = desglose_asignacion(asignacion)
        fila['horas'] += desglose['horas']
        fila['monto'] += desglose['monto']
        solicitudes_por_escuela.setdefault(nombre, set()).add(solicitud.pk)
    for nombre, fila in filas.items():
        fila['simulaciones'] = len(solicitudes_por_escuela[nombre])
        fila['horas'] = fila['horas'].quantize(Decimal('0.01'))
    lista = sorted(filas.values(), key=lambda f: (f['escuela'] == SIN_ESCUELA, f['escuela'].lower()))
    totales = {
        'simulaciones': sum(len(v) for v in solicitudes_por_escuela.values()),
        'horas': sum((f['horas'] for f in lista), Decimal('0.00')),
        'monto': sum((f['monto'] for f in lista), Decimal('0.00')),
    }
    return lista, totales


def resumen_pagos_del_mes(mes, anio):
    """Pagos registrados en el período, sin contar los anulados, y cuántos están pendientes."""
    pagos = Pago.objects.filter(periodo_mes=mes, periodo_anio=anio).exclude(estado=Pago.Estado.ANULADO)
    pagado = sum((p.monto_total for p in pagos if p.estado == Pago.Estado.PAGADO), Decimal('0.00'))
    pendiente = sum((p.monto_total for p in pagos if p.estado == Pago.Estado.PENDIENTE), Decimal('0.00'))
    return {'pagado': pagado, 'pendiente': pendiente, 'cantidad': pagos.count()}
