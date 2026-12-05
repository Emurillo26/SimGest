"""HU-43: el administrador registra, modifica y anula pagos a actores.
HU-41: el administrador genera el reporte mensual de horas ejecutadas por
actor para preparar el cálculo de esos pagos."""
import datetime
import uuid as uuid_lib
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from . import pagos_service as servicio
from .models import Actor, Pago
from .pagos_service import PagoError
from .permisos import modulo_requerido

MESES = [
    (1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), (4, 'Abril'), (5, 'Mayo'), (6, 'Junio'),
    (7, 'Julio'), (8, 'Agosto'), (9, 'Septiembre'), (10, 'Octubre'), (11, 'Noviembre'),
    (12, 'Diciembre'),
]
NOMBRE_MES = dict(MESES)
ANIO_MIN, ANIO_MAX = 2020, 2100


def _ip(request):
    reenviada = request.META.get('HTTP_X_FORWARDED_FOR')
    if reenviada:
        return reenviada.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class _DatosDelPago(forms.Form):
    """Campos comunes al registrar y al modificar."""

    monto = forms.DecimalField(
        label='Monto pagado (₡)', max_digits=10, decimal_places=2, min_value=Decimal('0.01'),
        error_messages={'required': 'Indica el monto.'},
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
    )
    fecha_pago = forms.DateField(
        label='Fecha del pago',
        error_messages={'required': 'Indica la fecha del pago.'},
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
    )
    metodo_pago = forms.ChoiceField(
        label='Método de pago',
        choices=[('', 'Selecciona…')] + list(Pago.MetodoPago.choices),
        error_messages={'required': 'Selecciona el método de pago.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    referencia = forms.CharField(
        label='Referencia', max_length=100,
        error_messages={'required': 'Indica la referencia del pago.'},
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nº de transferencia, comprobante…'}),
    )

    def clean_fecha_pago(self):
        fecha = self.cleaned_data['fecha_pago']
        if fecha > timezone.localdate():
            raise forms.ValidationError('La fecha del pago no puede ser futura.')
        return fecha


class PagoForm(_DatosDelPago):
    actor = forms.ModelChoiceField(
        label='Actor', queryset=Actor.objects.none(), empty_label='Selecciona…', to_field_name='uuid',
        error_messages={'required': 'Selecciona el actor.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    periodo_mes = forms.TypedChoiceField(
        label='Mes', choices=[('', 'Selecciona…')] + MESES, coerce=int,
        error_messages={'required': 'Selecciona el mes.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    periodo_anio = forms.IntegerField(
        label='Año', min_value=ANIO_MIN, max_value=ANIO_MAX,
        error_messages={'required': 'Indica el año.'},
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )
    field_order = ['actor', 'periodo_mes', 'periodo_anio', 'monto', 'fecha_pago', 'metodo_pago', 'referencia']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['actor'].queryset = (
            Actor.objects.select_related('usuario').order_by('usuario__nombre'))
        self.fields['actor'].label_from_instance = lambda a: a.usuario.nombre


class PagoEdicionForm(_DatosDelPago):
    confirmo = forms.BooleanField(required=False)


class ReportePeriodoForm(forms.Form):
    """HU-41: selección del mes/año sobre el que se genera el reporte."""

    mes = forms.TypedChoiceField(
        label='Mes', choices=[('', 'Selecciona…')] + MESES, coerce=int,
        error_messages={'required': 'Selecciona el mes.', 'invalid_choice': 'Selecciona un mes válido.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    anio = forms.IntegerField(
        label='Año', min_value=ANIO_MIN, max_value=ANIO_MAX,
        error_messages={'required': 'Indica el año.'},
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )
    actor = forms.ModelChoiceField(
        label='Actor', queryset=Actor.objects.none(), required=False, empty_label='Todos', to_field_name='uuid',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['actor'].queryset = (
            Actor.objects.select_related('usuario').order_by('usuario__nombre'))
        self.fields['actor'].label_from_instance = lambda a: a.usuario.nombre


def _contexto_pendiente(actor, mes, anio):
    total, filas = servicio.monto_pendiente(actor, mes, anio)
    existente = servicio.pago_del_periodo(actor, mes, anio)
    return {
        'actor': actor, 'mes': NOMBRE_MES[mes], 'anio': anio,
        'total': total, 'filas': filas, 'pago_existente': existente,
    }


def _leer_periodo(datos):
    try:
        actor = Actor.objects.select_related('usuario').get(uuid=datos.get('actor'))
        mes, anio = int(datos.get('periodo_mes')), int(datos.get('periodo_anio'))
        if 1 <= mes <= 12 and ANIO_MIN <= anio <= ANIO_MAX:
            return actor, mes, anio
    except (TypeError, ValueError, ValidationError, Actor.DoesNotExist):
        pass
    return None


def _uuid_valido(texto):
    """Devuelve el uuid como texto si es válido; si no, cadena vacía (filtro ignorado)."""
    try:
        return str(uuid_lib.UUID(str(texto)))
    except ValueError:
        return ''


@modulo_requerido('pagos_actores')
def pagos_admin_view(request):
    """Listado de pagos con filtros por actor, mes y año."""
    pagos = Pago.objects.select_related('actor__usuario').order_by(
        '-periodo_anio', '-periodo_mes', 'actor__usuario__nombre')

    actor_id = request.GET.get('actor', '')
    mes = request.GET.get('mes', '')
    anio = request.GET.get('anio', '')
    estado = request.GET.get('estado', '')
    actor_id = _uuid_valido(actor_id)
    if actor_id:
        pagos = pagos.filter(actor__uuid=actor_id)
    if mes.isdigit():
        pagos = pagos.filter(periodo_mes=int(mes))
    if anio.isdigit():
        pagos = pagos.filter(periodo_anio=int(anio))
    if estado in Pago.Estado.values:
        pagos = pagos.filter(estado=estado)

    pagos = Paginator(pagos, 10).get_page(request.GET.get('pagina'))
    return render(request, 'simulactores/pagos_admin.html', {
        'pagos': pagos,
        'pagina': pagos,
        'actores': Actor.objects.select_related('usuario').order_by('usuario__nombre'),
        'meses': MESES,
        'estados': Pago.Estado.choices,
        'filtro': {'actor': actor_id, 'mes': mes, 'anio': anio, 'estado': estado},
        'hay_filtros': any([actor_id, mes, anio, estado]),
    })


@modulo_requerido('pagos_actores')
def consulta_pendiente_view(request):
    """Consulta del monto pendiente por actor y período, separada del registro del pago."""
    hoy = timezone.localdate()
    try:
        mes = int(request.GET.get('mes') or hoy.month)
        anio = int(request.GET.get('anio') or hoy.year)
    except ValueError:
        mes, anio = hoy.month, hoy.year
    if not (1 <= mes <= 12 and ANIO_MIN <= anio <= ANIO_MAX):
        mes, anio = hoy.month, hoy.year

    actores = Actor.objects.select_related('usuario').order_by('usuario__nombre')
    actor_id = request.GET.get('actor', '')
    actor_id = _uuid_valido(actor_id)
    if actor_id:
        actores = actores.filter(uuid=actor_id)

    filas = []
    for actor in actores:
        contexto = _contexto_pendiente(actor, mes, anio)
        if not contexto['filas'] and not contexto['pago_existente']:
            continue
        pago = contexto['pago_existente']
        if pago and pago.estado == Pago.Estado.PAGADO:
            contexto['situacion'] = 'Pagado'
        elif contexto['total'] > 0:
            contexto['situacion'] = 'Pendiente'
        else:
            contexto['situacion'] = 'Sin pendiente'
        filas.append(contexto)

    return render(request, 'simulactores/pagos_consulta.html', {
        'filas': filas,
        'total_pendiente': sum((f['total'] for f in filas if f['situacion'] == 'Pendiente'), Decimal('0.00')),
        'meses': MESES, 'mes': mes, 'anio': anio,
        'actores': Actor.objects.select_related('usuario').order_by('usuario__nombre'),
        'actor_id': actor_id,
        'nombre_mes': NOMBRE_MES[mes],
    })


@modulo_requerido('pagos_actores')
def registrar_pago_view(request):
    pendiente = None

    if request.method == 'POST':
        # «Consultar pendiente» solo calcula y rellena el monto; no guarda nada.
        if request.POST.get('accion') == 'calcular':
            inicial = {campo: request.POST.get(campo) for campo in PagoForm.base_fields}
            periodo = _leer_periodo(request.POST)
            if periodo:
                pendiente = _contexto_pendiente(*periodo)
                if pendiente['total'] > 0:
                    inicial['monto'] = pendiente['total']
            form = PagoForm(initial=inicial)
        else:
            form = PagoForm(request.POST)
            if form.is_valid():
                datos = form.cleaned_data
                try:
                    pago = servicio.registrar_pago(
                        actor=datos['actor'], mes=datos['periodo_mes'], anio=datos['periodo_anio'],
                        monto=datos['monto'], fecha_pago=datos['fecha_pago'],
                        metodo=datos['metodo_pago'], referencia=datos['referencia'],
                        realizado_por=request.user, ip_origen=_ip(request),
                    )
                except PagoError as error:
                    form.add_error(None, str(error))
                else:
                    messages.success(
                        request,
                        f'Pago registrado: {pago.actor.usuario.nombre}, '
                        f'{NOMBRE_MES[pago.periodo_mes]} {pago.periodo_anio}.'
                    )
                    return redirect('simulactores:pagos_admin')
            periodo = _leer_periodo(request.POST)
            if periodo:
                pendiente = _contexto_pendiente(*periodo)
    else:
        hoy = timezone.localdate()
        form = PagoForm(initial={
            'periodo_mes': request.GET.get('mes') or hoy.month,
            'periodo_anio': request.GET.get('anio') or hoy.year, 'fecha_pago': hoy,
            'actor': request.GET.get('actor') or None,
        })

    return render(request, 'simulactores/pago_form.html', {
        'form': form, 'pendiente': pendiente, 'pago': None,
    })


def _pago_o_404(pago_uuid):
    return get_object_or_404(Pago.objects.select_related('actor__usuario'), uuid=pago_uuid)


@modulo_requerido('pagos_actores')
def editar_pago_view(request, pago_uuid):
    pago = _pago_o_404(pago_uuid)
    if pago.estado == Pago.Estado.ANULADO:
        messages.error(request, 'Un pago anulado no se puede modificar.')
        return redirect('simulactores:pagos_admin')

    if request.method == 'POST':
        form = PagoEdicionForm(request.POST)
        if form.is_valid():
            datos = form.cleaned_data
            try:
                servicio.modificar_pago(
                    pago, monto=datos['monto'], fecha_pago=datos['fecha_pago'],
                    metodo=datos['metodo_pago'], referencia=datos['referencia'],
                    confirmado=datos['confirmo'],
                    realizado_por=request.user, ip_origen=_ip(request),
                )
            except PagoError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, 'Pago actualizado. El cambio quedó en la bitácora.')
                return redirect('simulactores:pagos_admin')
    else:
        form = PagoEdicionForm(initial={
            'monto': pago.monto_total, 'fecha_pago': pago.fecha_pago,
            'metodo_pago': pago.metodo_pago, 'referencia': pago.referencia,
        })

    return render(request, 'simulactores/pago_form.html', {'form': form, 'pago': pago, 'pendiente': None})


@modulo_requerido('pagos_actores')
def anular_pago_view(request, pago_uuid):
    pago = _pago_o_404(pago_uuid)
    error = None
    motivo = ''

    if request.method == 'POST':
        motivo = request.POST.get('motivo', '')
        try:
            servicio.anular_pago(
                pago, motivo=motivo, confirmado=request.POST.get('confirmar') == '1',
                realizado_por=request.user, ip_origen=_ip(request),
            )
        except PagoError as exc:
            error = str(exc)
        else:
            messages.success(request, 'Pago anulado. El motivo quedó en la bitácora.')
            return redirect('simulactores:pagos_admin')

    return render(request, 'simulactores/pago_anular.html', {'pago': pago, 'error': error, 'motivo': motivo})


def _resumen_reporte(resultado):
    """Números extra para las tarjetas y el gráfico del reporte mensual.

    Se calculan a partir de las filas que ya tiene el reporte (solo simulaciones
    ejecutadas), así que respetan el filtro por actor y no cambian los totales.
    """
    solicitudes = {}
    participaciones = 0
    for fila in resultado['filas']:
        for d in fila['detalle']:
            participaciones += 1
            solicitud = d['asignacion'].solicitud
            solicitudes[solicitud.pk] = solicitud.fecha_evento

    por_semana = {}
    for fecha in solicitudes.values():
        semana = (fecha.day - 1) // 7 + 1
        por_semana[semana] = por_semana.get(semana, 0) + 1
    n_semanas = max(4, max(por_semana)) if por_semana else 4
    maximo = max(por_semana.values()) if por_semana else 0
    semanas = [
        {
            'etiqueta': f'Sem. {n}',
            'cantidad': por_semana.get(n, 0),
            'alto': round(por_semana.get(n, 0) * 100 / maximo) if maximo else 0,
        }
        for n in range(1, n_semanas + 1)
    ]

    actores = [f['actor'] for f in resultado['filas']]
    pagado = sum(
        (p.monto_total for p in Pago.objects.filter(
            actor__in=actores, periodo_mes=resultado['mes'],
            periodo_anio=resultado['anio'], estado=Pago.Estado.PAGADO)),
        Decimal('0.00'),
    )
    pendiente = max(resultado['total_monto'] - pagado, Decimal('0.00'))

    return {
        'simulaciones': len(solicitudes),
        'actores': len(actores),
        'participaciones': participaciones,
        'pagado': pagado,
        'pendiente': pendiente,
        'semanas': semanas,
    }


@modulo_requerido('pagos_actores')
def reporte_mensual_view(request):

    hoy = timezone.localdate()
    generado = bool(request.GET.get('mes'))

    if generado:
        form = ReportePeriodoForm(request.GET)
    else:
        form = ReportePeriodoForm(initial={'mes': hoy.month, 'anio': hoy.year})

    resultado = None
    if generado and form.is_valid():
        resultado = servicio.reporte_mensual(form.cleaned_data['mes'], form.cleaned_data['anio'])
        resultado['mes_nombre'] = NOMBRE_MES[resultado['mes']]
        actor = form.cleaned_data.get('actor')
        if actor:
            resultado['filas'] = [f for f in resultado['filas'] if f['actor'].pk == actor.pk]
            resultado['total_horas'] = sum((f['horas'] for f in resultado['filas']), Decimal('0'))
            resultado['total_monto'] = sum((f['monto'] for f in resultado['filas']), Decimal('0.00'))
            resultado['hay_registros'] = bool(resultado['filas'])
            resultado['actor'] = actor
        resultado['resumen'] = _resumen_reporte(resultado)

    return render(request, 'simulactores/reporte_mensual.html', {
        'form': form, 'resultado': resultado, 'generado': generado,
    })


@require_GET
@modulo_requerido('pagos_actores')
def detalle_horas_actor_view(request, actor_uuid):
    """HU-42: detalle de horas de un actor en el reporte mensual, solo lectura."""
    actor = get_object_or_404(Actor.objects.select_related('usuario'), uuid=actor_uuid)
    form = ReportePeriodoForm(request.GET)
    if not form.is_valid():
        messages.error(request, 'Selecciona un período válido para ver el detalle.')
        return redirect('simulactores:reporte_mensual_actores')

    mes, anio = form.cleaned_data['mes'], form.cleaned_data['anio']
    detalle = servicio.detalle_horas_actor(actor, mes, anio)
    return render(request, 'simulactores/detalle_horas_actor.html', {
        'actor': actor, 'mes': mes, 'anio': anio, 'mes_nombre': NOMBRE_MES[mes],
        **detalle,
    })