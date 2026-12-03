"""HU-45: vista que exporta el reporte mensual en PDF o Excel."""
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_GET

from . import pagos_service as servicio
from . import reporte_exportacion as exportacion
from .pagos_views import ReportePeriodoForm
from .permisos import modulo_requerido

TIPOS = {
    'excel': ('xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
    'pdf': ('pdf', 'application/pdf'),
}


@modulo_requerido('pagos_actores')
@require_GET
def exportar_reporte_mensual_view(request):
    volver = reverse('simulactores:reporte_mensual_actores')
    formato = request.GET.get('formato')
    form = ReportePeriodoForm(request.GET)

    if formato not in TIPOS or not form.is_valid():
        messages.error(request, 'Selecciona un mes, un año y un formato válidos para exportar.')
        return redirect(volver)

    mes, anio = form.cleaned_data['mes'], form.cleaned_data['anio']
    resultado = servicio.reporte_mensual(mes, anio)

    # Escenario 3: reporte sin datos, se informa y no se genera el archivo.
    if not resultado['hay_registros']:
        messages.info(request, 'No hay información disponible para exportar en el período seleccionado.')
        return redirect(f'{volver}?mes={mes}&anio={anio}')

    filas = exportacion.filas_exportacion(resultado)
    extension, tipo_mime = TIPOS[formato]
    contenido = (
        exportacion.generar_excel(resultado, filas) if formato == 'excel'
        else exportacion.generar_pdf(resultado, filas)
    )

    respuesta = HttpResponse(contenido, content_type=tipo_mime)
    nombre = exportacion.nombre_archivo(resultado, extension)
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre}"'
    return respuesta
