"""HU-45: exporta a PDF o Excel el mismo reporte que se ve en pantalla."""
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from . import reporte_exportacion as exportacion
from .pagos_views import ReportePeriodoForm, generar_reporte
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
        messages.error(request, 'Selecciona un período y un formato válidos para exportar.')
        return redirect(volver)

    resultado = generar_reporte(form)
    if not resultado['hay_registros']:
        messages.info(request, 'No hay información disponible para exportar en el período seleccionado.')
        return redirect(f"{volver}?{resultado['consulta']}")

    resultado['generado_por'] = request.user.nombre
    resultado['generado_el'] = timezone.localtime()
    extension, tipo_mime = TIPOS[formato]
    contenido = (
        exportacion.generar_excel(resultado) if formato == 'excel'
        else exportacion.generar_pdf(resultado)
    )

    respuesta = HttpResponse(contenido, content_type=tipo_mime)
    respuesta['Content-Disposition'] = f'attachment; filename="{exportacion.nombre_archivo(resultado, extension)}"'
    return respuesta
