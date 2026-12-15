"""HU-43: el administrador registra, modifica y anula pagos a actores.
HU-41: el administrador genera el reporte mensual de horas ejecutadas por
actor para preparar el cálculo de esos pagos."""
import datetime
import uuid as uuid_lib
from decimal import Decimal
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from . import pagos_service as servicio
from .models import Actor, Pago
from .pagos_service import MontoDistintoError, PagoError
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
        label='N.º de factura', max_length=100,
        error_messages={'required': 'Indica el número de factura del pago.'},
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej.: FAC-000123'}),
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
        widget=forms.Select(attrs={'class': 'form-select', 'data-buscable': ''}),
    )
    periodo_mes = forms.TypedChoiceField(
        label='Mes', choices=[('', 'Selecciona…')] + MESES, coerce=int,
        error_messages={'required': 'Selecciona el mes.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    periodo_anio = forms.IntegerField(
        label='Año', min_value=ANIO_MIN, max_value=ANIO_MAX,
        error_messages={'required': 'Indica el año.'},
        widget=forms.NumberInput(attrs={'class': 'form-control', 'data-anio': ''}),
    )
    confirmo_diferencia = forms.BooleanField(required=False)
    field_order = ['actor', 'periodo_mes', 'periodo_anio', 'monto', 'fecha_pago', 'metodo_pago', 'referencia']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['actor'].queryset = (
            Actor.objects.select_related('usuario').order_by('usuario__nombre'))
        self.fields['actor'].label_from_instance = lambda a: a.usuario.nombre


class PagoEdicionForm(_DatosDelPago):
    confirmo = forms.BooleanField(required=False)


TIPOS_PERIODO = [('mes', 'Mensual'), ('semana', 'Semanal'), ('trimestre', 'Trimestral')]
TRIMESTRES = [(1, 'Ene - Mar'), (2, 'Abr - Jun'), (3, 'Jul - Sep'), (4, 'Oct - Dic')]


class ReportePeriodoForm(forms.Form):
    """Período del reporte: semana, mes (por defecto) o trimestre, y actor opcional."""

    tipo = forms.ChoiceField(
        label='Período', choices=TIPOS_PERIODO, required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    mes = forms.TypedChoiceField(
        label='Mes', choices=[('', 'Selecciona…')] + MESES, coerce=int, required=False,
        error_messages={'invalid_choice': 'Selecciona un mes válido.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    trimestre = forms.TypedChoiceField(
        label='Trimestre', choices=[('', 'Selecciona…')] + TRIMESTRES, coerce=int, required=False,
        error_messages={'invalid_choice': 'Selecciona un trimestre válido.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    semana = forms.DateField(
        label='Semana (cualquier día)', required=False,
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
    )
    anio = forms.IntegerField(
        label='Año', min_value=ANIO_MIN, max_value=ANIO_MAX, required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'data-anio': ''}),
    )
    actor = forms.ModelChoiceField(
        label='Actor', queryset=Actor.objects.none(), required=False, empty_label='Todos', to_field_name='uuid',
        widget=forms.Select(attrs={'class': 'form-select', 'data-buscable': ''}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['actor'].queryset = (
            Actor.objects.select_related('usuario').order_by('usuario__nombre'))
        self.fields['actor'].label_from_instance = lambda a: a.usuario.nombre

    def clean(self):
        datos = super().clean()
        tipo = datos.get('tipo') or 'mes'
        datos['tipo'] = tipo

        if tipo == 'semana':
            if not datos.get('semana'):
                self.add_error('semana', 'Elige un día de la semana que quieres consultar.')
                return datos
            desde, hasta = servicio.rango_semana(datos['semana'])
        else:
            campo = 'trimestre' if tipo == 'trimestre' else 'mes'
            if not datos.get(campo) and campo not in self.errors:
                self.add_error(campo, 'Selecciona el trimestre.' if campo == 'trimestre' else 'Selecciona el mes.')
            if not datos.get('anio') and 'anio' not in self.errors:
                self.add_error('anio', 'Indica el año.')
            if self.errors:
                return datos
            if tipo == 'trimestre':
                desde, hasta = servicio.rango_trimestre(datos['trimestre'], datos['anio'])
            else:
                desde, hasta = servicio.rango_mes(datos['mes'], datos['anio'])

        datos['desde'], datos['hasta'] = desde, hasta
        datos['etiqueta'] = servicio.etiqueta_periodo(tipo, desde, hasta)
        return datos

    def consulta(self, con_actor=True):
        """Parámetros GET del período (y del actor) para enlaces y exportación."""
        datos = self.cleaned_data
        tipo = datos['tipo']
        parametros = {'tipo': tipo}
        if tipo == 'semana':
            parametros['semana'] = datos['desde'].isoformat()
        elif tipo == 'trimestre':
            parametros.update(trimestre=datos['trimestre'], anio=datos['anio'])
        else:
            parametros.update(mes=datos['mes'], anio=datos['anio'])
        if con_actor and datos.get('actor'):
            parametros['actor'] = datos['actor'].uuid
        return urlencode(parametros)


def generar_reporte(form):
    """Resultado del reporte para un ReportePeriodoForm válido; lo usan la pantalla y la exportación."""
    datos = form.cleaned_data
    resultado = servicio.reporte_periodo(datos['desde'], datos['hasta'], actor=datos.get('actor'))
    resultado.update({
        'tipo': datos['tipo'],
        'etiqueta': datos['etiqueta'],
        'actor': datos.get('actor'),
        'mes': datos['desde'].month,
        'anio': datos['desde'].year,
        'mes_nombre': NOMBRE_MES[datos['desde'].month],
        'consulta': form.consulta(),
        'consulta_periodo': form.consulta(con_actor=False),
    })
    return resultado


def _contexto_pendiente(actor, mes, anio):
    total, filas = servicio.monto_pendiente(actor, mes, anio)
    existente = servicio.pago_del_periodo(actor, mes, anio)
    # R05: la tabla de lo pendiente muestra el total de horas y, si todas las
    # simulaciones tienen la misma tarifa, una sola línea con esa tarifa.
    tarifas = {a.desglose['tarifa'] for a, _ in filas}
    return {
        'actor': actor, 'mes': NOMBRE_MES[mes], 'anio': anio,
        'total': total, 'filas': filas, 'pago_existente': existente,
        'horas_total': sum((a.desglose['horas_pago'] for a, _ in filas), Decimal('0')),
        'tarifa_unica': tarifas.pop() if len(tarifas) == 1 else None,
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

    # Totales de lo que se está viendo (con los filtros aplicados); los anulados no cuentan.
    sumas = pagos.aggregate(
        pagado=Sum('monto_total', filter=Q(estado=Pago.Estado.PAGADO)),
        pendiente=Sum('monto_total', filter=Q(estado=Pago.Estado.PENDIENTE)),
    )
    pagado = sumas['pagado'] or Decimal('0.00')
    pendiente = sumas['pendiente'] or Decimal('0.00')
    totales = {'total': pagado + pendiente, 'pagado': pagado, 'pendiente': pendiente}

    pagos = Paginator(pagos, 10).get_page(request.GET.get('pagina'))
    return render(request, 'simulactores/pagos_admin.html', {
        'totales': totales,
        'puede_anular': request.user.rol.nombre == 'Administrador',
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
        if contexto['total'] > 0:
            contexto['situacion'] = 'Pendiente'
        elif pago and pago.estado == Pago.Estado.PAGADO:
            contexto['situacion'] = 'Pagado'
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
    pedir_confirmacion_monto = False
    error_consulta = ''

    if request.method == 'POST':
        # «Consultar pendiente» solo calcula y rellena el monto; no guarda nada.
        # P1-5: el botón lleva formnovalidate, así que no exige el monto ni los demás datos.
        if request.POST.get('accion') == 'calcular':
            inicial = {campo: request.POST.get(campo) for campo in PagoForm.base_fields}
            periodo = _leer_periodo(request.POST)
            if periodo:
                pendiente = _contexto_pendiente(*periodo)
                if pendiente['total'] > 0:
                    inicial['monto'] = pendiente['total']
            else:
                error_consulta = 'Para consultar el monto pendiente elige el actor, el mes y el año.'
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
                        confirmar_diferencia=datos['confirmo_diferencia'],
                        realizado_por=request.user, ip_origen=_ip(request),
                    )
                except PagoError as error:
                    form.add_error(None, str(error))
                    pedir_confirmacion_monto = isinstance(error, MontoDistintoError)
                else:
                    complementario = ' (complementario)' if pago.complementario else ''
                    messages.success(
                        request,
                        f'Pago registrado{complementario}: {pago.actor.usuario.nombre}, '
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
        'pedir_confirmacion_monto': pedir_confirmacion_monto,
        'error_consulta': error_consulta,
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


@modulo_requerido('anular_pagos')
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


DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']


def _grupos_grafico(resultado):
    """Simulaciones por día (semana), por semana del mes (mes) o por mes (trimestre)."""
    fechas = {d['solicitud'].pk: d['solicitud'].fecha_evento
              for fila in resultado['filas'] for d in fila['detalle']}.values()
    tipo, desde = resultado['tipo'], resultado['desde']

    if tipo == 'semana':
        claves = list(range(7))
        etiquetas = DIAS
        clave_de = lambda f: (f - desde).days
        titulo = 'Simulaciones por día'
    elif tipo == 'trimestre':
        claves = [desde.month, desde.month + 1, desde.month + 2]
        etiquetas = [NOMBRE_MES[m][:3] for m in claves]
        clave_de = lambda f: f.month
        titulo = 'Simulaciones por mes'
    else:
        clave_de = lambda f: (f.day - 1) // 7 + 1
        n = max([4] + [clave_de(f) for f in fechas])
        claves = list(range(1, n + 1))
        etiquetas = [f'Sem. {c}' for c in claves]
        titulo = 'Simulaciones por semana'

    cuenta = {}
    for fecha in fechas:
        cuenta[clave_de(fecha)] = cuenta.get(clave_de(fecha), 0) + 1
    maximo = max(cuenta.values(), default=0)
    barras = [
        {'etiqueta': eti, 'cantidad': cuenta.get(c, 0),
         'alto': round(cuenta.get(c, 0) * 100 / maximo) if maximo else 0}
        for c, eti in zip(claves, etiquetas)
    ]
    return titulo, barras


def _resumen_reporte(resultado):
    titulo, barras = _grupos_grafico(resultado)
    return {
        'simulaciones': resultado['simulaciones'],
        'actores': len(resultado['filas']),
        'participaciones': resultado['participaciones'],
        'pagado': resultado['total_pagado'],
        'pendiente': resultado['total_pendiente'],
        'titulo_grafico': titulo,
        'semanas': barras,
    }


@modulo_requerido('pagos_actores')
def reporte_mensual_view(request):
    hoy = timezone.localdate()
    generado = any(request.GET.get(c) for c in ('tipo', 'mes', 'trimestre', 'semana'))

    if generado:
        datos = request.GET.copy()
        datos.setdefault('tipo', 'mes')
        form = ReportePeriodoForm(datos)
    else:
        form = ReportePeriodoForm(initial={
            'tipo': 'mes', 'mes': hoy.month, 'anio': hoy.year,
            'trimestre': (hoy.month - 1) // 3 + 1, 'semana': hoy,
        })

    resultado = None
    if generado and form.is_valid():
        resultado = generar_reporte(form)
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

    datos = form.cleaned_data
    detalle = servicio.detalle_horas_actor(actor, datos['desde'], datos['hasta'])
    return render(request, 'simulactores/detalle_horas_actor.html', {
        'actor': actor, 'etiqueta': datos['etiqueta'],
        'consulta_periodo': form.consulta(con_actor=False),
        **detalle,
    })