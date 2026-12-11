"""C-4 / M05: panel del contador (pagos, escuelas y montos a cobrar por mes).

El contador ve y registra pagos y su número de factura. Anular pagos y asignar actores
siguen siendo solo del administrador.
"""
import datetime

from django.shortcuts import render
from django.utils import timezone

from . import pagos_service as servicio
from .models import Pago
from .pagos_views import ANIO_MAX, ANIO_MIN, NOMBRE_MES
from .permisos import modulo_requerido


def _leer_mes(texto, hoy):
    """Lee «AAAA-MM»; si falta o es inválido usa el mes actual."""
    try:
        anio, mes = (int(x) for x in (texto or '').split('-'))
        if not (1 <= mes <= 12 and ANIO_MIN <= anio <= ANIO_MAX):
            raise ValueError
    except ValueError:
        anio, mes = hoy.year, hoy.month
    return mes, anio


@modulo_requerido('panel_contador')
def panel_contador_view(request):
    hoy = timezone.localdate()
    mes, anio = _leer_mes(request.GET.get('mes'), hoy)

    escuelas, totales = servicio.cobro_por_escuela(mes, anio)
    pagos = (
        Pago.objects.filter(periodo_mes=mes, periodo_anio=anio)
        .select_related('actor__usuario').order_by('actor__usuario__nombre', '-pk')
    )
    return render(request, 'simulactores/panel_contador.html', {
        'mes_valor': f'{anio}-{mes:02d}',
        'etiqueta': f'{NOMBRE_MES[mes]} {anio}',
        'mes': mes, 'anio': anio,
        'escuelas': escuelas,
        'totales': totales,
        'pagos': pagos,
        'resumen_pagos': servicio.resumen_pagos_del_mes(mes, anio),
        'puede_anular': request.user.rol.nombre == 'Administrador',
    })
