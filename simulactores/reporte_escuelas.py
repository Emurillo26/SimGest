"""T12: cuántas simulaciones hizo cada escuela por mes o por cuatrimestre.

Se cuentan las solicitudes cuya fecha de evento cae en el período, sin las
canceladas ni las vencidas (esas simulaciones no se realizaron). La suma de
todas las escuelas es igual al total de solicitudes del período que se muestra
en el panel. Las solicitudes viejas sin escuela se agrupan como «Sin escuela».
"""
import calendar
from datetime import date

from django.db.models import Count
from django.utils import timezone

from .models import Solicitud

ESTADOS_EXCLUIDOS = (Solicitud.Estado.CANCELADA, Solicitud.Estado.VENCIDA)

NOMBRES_MES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
               'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

# Cuatrimestres del año: enero-abril, mayo-agosto, septiembre-diciembre.
CUATRIMESTRES = [(1, 'I cuatrimestre (ene–abr)'), (2, 'II cuatrimestre (may–ago)'), (3, 'III cuatrimestre (sep–dic)')]


def rango_cuatrimestre(numero, anio):
    primer_mes = (numero - 1) * 4 + 1
    ultimo_mes = primer_mes + 3
    return date(anio, primer_mes, 1), date(anio, ultimo_mes, calendar.monthrange(anio, ultimo_mes)[1])


def cuatrimestre_de(fecha):
    return (fecha.month - 1) // 4 + 1


def leer_periodo(parametros, hoy=None):
    """Lee el período elegido en el panel (?esc_periodo=mes&esc_mes=2026-12 o
    ?esc_periodo=cuatrimestre&esc_cuatri=3&esc_anio=2026). Si falta o es inválido,
    usa el mes actual."""
    hoy = hoy or timezone.localdate()
    tipo = parametros.get('esc_periodo', 'mes')

    if tipo == 'cuatrimestre':
        try:
            numero = int(parametros.get('esc_cuatri', ''))
            anio = int(parametros.get('esc_anio', ''))
            if numero not in (1, 2, 3) or not 2000 <= anio <= 2100:
                raise ValueError
        except ValueError:
            numero, anio = cuatrimestre_de(hoy), hoy.year
        desde, hasta = rango_cuatrimestre(numero, anio)
        etiqueta = f'{dict(CUATRIMESTRES)[numero].split(" (")[0]} {anio}'
        return {'tipo': 'cuatrimestre', 'desde': desde, 'hasta': hasta, 'etiqueta': etiqueta,
                'cuatri': numero, 'anio': anio, 'mes': f'{hoy:%Y-%m}'}

    try:
        anio, mes = (int(x) for x in parametros.get('esc_mes', '').split('-'))
        desde = date(anio, mes, 1)
        if not 2000 <= anio <= 2100:
            raise ValueError
    except ValueError:
        anio, mes = hoy.year, hoy.month
        desde = date(anio, mes, 1)
    hasta = date(anio, mes, calendar.monthrange(anio, mes)[1])
    return {'tipo': 'mes', 'desde': desde, 'hasta': hasta,
            'etiqueta': f'{NOMBRES_MES[mes - 1].capitalize()} {anio}',
            'cuatri': cuatrimestre_de(desde), 'anio': anio, 'mes': f'{desde:%Y-%m}'}


def solicitudes_del_periodo(desde, hasta):
    return Solicitud.objects.filter(
        fecha_evento__gte=desde, fecha_evento__lte=hasta,
    ).exclude(estado__in=ESTADOS_EXCLUIDOS)


def simulaciones_por_escuela(desde, hasta):
    """[{'escuela', 'cantidad', 'porcentaje', 'ancho'}], de mayor a menor, y el total."""
    conteo = (
        solicitudes_del_periodo(desde, hasta)
        .values('escuela__nombre')
        .annotate(cantidad=Count('id_solicitud'))
    )
    filas = [
        {'escuela': c['escuela__nombre'] or 'Sin escuela', 'cantidad': c['cantidad']}
        for c in conteo
    ]
    filas.sort(key=lambda f: (-f['cantidad'], f['escuela'] == 'Sin escuela', f['escuela']))
    total = sum(f['cantidad'] for f in filas)
    mayor = filas[0]['cantidad'] if filas else 0
    for f in filas:
        f['porcentaje'] = round(f['cantidad'] * 100 / total) if total else 0
        f['ancho'] = round(f['cantidad'] * 100 / mayor) if mayor else 0
    return filas, total
