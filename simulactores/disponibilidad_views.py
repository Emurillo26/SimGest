"""Disponibilidad: bloquear fechas (#37), editar o eliminar bloques (#40) y consulta del admin (#38)."""
import datetime
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .asignacion_service import ESTADOS_VIGENTES, horario_cubierto
from .models import Actor, Asignacion, Disponibilidad, Solicitud
from .permisos import modulo_requerido


def simulaciones_en_rango(actor, fecha, hora_inicio, hora_fin):
    """Asignaciones vigentes del actor que se cruzan con la fecha y el horario."""
    return (
        Asignacion.objects
        .filter(
            actor=actor,
            estado__in=ESTADOS_VIGENTES,
            solicitud__fecha_evento=fecha,
            solicitud__hora_inicio__lt=hora_fin,
            solicitud__hora_fin__gt=hora_inicio,
        )
        .exclude(solicitud__estado=Solicitud.Estado.CANCELADA)
        .select_related('solicitud')
    )


def recortar_disponibilidad(actor, fecha, hora_inicio, hora_fin, excluir_pk=None):
    """Quita de los bloques «Disponible» la parte que ocupa un bloqueo nuevo.

    Así el mismo horario nunca queda Disponible y Bloqueado a la vez:
      - si el bloqueo cubre todo el bloque, el bloque se elimina;
      - si cubre una punta, el bloque se acorta;
      - si cae en medio, el bloque se parte en dos.
    Devuelve True si se ajustó alguna disponibilidad.
    """
    ajustado = False
    bloques = Disponibilidad.objects.filter(
        actor=actor, fecha=fecha, tipo_bloque=Disponibilidad.TipoBloque.DISPONIBLE,
        hora_inicio__lt=hora_fin, hora_fin__gt=hora_inicio,
    )
    if excluir_pk:
        bloques = bloques.exclude(pk=excluir_pk)

    for bloque in bloques:
        ajustado = True
        queda_antes = bloque.hora_inicio < hora_inicio
        queda_despues = bloque.hora_fin > hora_fin
        fin_original = bloque.hora_fin

        if queda_antes and queda_despues:
            bloque.hora_fin = hora_inicio
            bloque.save()
            Disponibilidad.objects.create(
                actor=actor, fecha=fecha, hora_inicio=hora_fin, hora_fin=fin_original,
                tipo_bloque=Disponibilidad.TipoBloque.DISPONIBLE,
            )
        elif queda_antes:
            bloque.hora_fin = hora_inicio
            bloque.save()
        elif queda_despues:
            bloque.hora_inicio = hora_fin
            bloque.save()
        else:
            bloque.delete()
    return ajustado


class DisponibilidadForm(forms.ModelForm):

    class Meta:
        model = Disponibilidad
        fields = ['fecha', 'hora_inicio', 'hora_fin', 'tipo_bloque']
        widgets = {
            'fecha': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'hora_inicio': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}, format='%H:%M'),
            'hora_fin': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}, format='%H:%M'),
            'tipo_bloque': forms.Select(attrs={'class': 'form-select'}),
        }
        labels = {
            'fecha': 'Fecha',
            'hora_inicio': 'Desde',
            'hora_fin': 'Hasta',
            'tipo_bloque': 'Tipo',
        }

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor

    def clean(self):
        cleaned = super().clean()
        fecha = cleaned.get('fecha')
        inicio = cleaned.get('hora_inicio')
        fin = cleaned.get('hora_fin')
        tipo = cleaned.get('tipo_bloque')

        if not (fecha and inicio and fin):
            return cleaned

        if fecha < timezone.localdate():
            self.add_error('fecha', 'No puedes registrar bloques en fechas pasadas.')
            return cleaned

        if fin <= inicio:
            self.add_error('hora_fin', 'La hora final debe ser posterior a la hora inicial.')
            return cleaned

        # Un mismo horario nunca puede quedar como Disponible y Bloqueado a la vez.
        #   - Mismo tipo: no se permiten cruces.
        #   - Bloquear sobre una disponibilidad: se permite; al guardar, la
        #     disponibilidad se recorta para que no queden bloques encimados.
        #   - Registrar disponibilidad sobre un bloqueo: no se permite.
        cruzados = Disponibilidad.objects.filter(
            actor=self.actor, fecha=fecha,
            hora_inicio__lt=fin, hora_fin__gt=inicio,
        )
        if self.instance.pk:
            cruzados = cruzados.exclude(pk=self.instance.pk)

        if cruzados.filter(tipo_bloque=tipo).exists():
            raise forms.ValidationError('Ya tienes otro bloque de ese tipo que se cruza con ese horario.')

        if tipo == Disponibilidad.TipoBloque.DISPONIBLE and cruzados.filter(
            tipo_bloque=Disponibilidad.TipoBloque.BLOQUEADO
        ).exists():
            raise forms.ValidationError(
                'Ese horario está bloqueado. Edita o elimina el bloqueo antes de registrar disponibilidad.'
            )

        # #37 escenario 2: no se puede bloquear un horario con una simulación asignada.
        if tipo == Disponibilidad.TipoBloque.BLOQUEADO:
            conflicto = simulaciones_en_rango(self.actor, fecha, inicio, fin).first()
            if conflicto:
                raise forms.ValidationError(
                    f'Tienes la simulación {conflicto.solicitud.numero_solicitud} asignada en ese horario. '
                    'Debes gestionar primero su cancelación antes de bloquear la fecha.'
                )

        return cleaned


def _actor_de(request):
    return Actor.objects.filter(usuario=request.user).first()


def _bloque_del_actor(request, bloque_uuid):
    # Filtrar por el usuario evita que un actor toque bloques de otro (da 404).
    return get_object_or_404(Disponibilidad, uuid=bloque_uuid, actor__usuario=request.user)


def _simulacion_del_bloque(bloque):
    return simulaciones_en_rango(bloque.actor, bloque.fecha, bloque.hora_inicio, bloque.hora_fin).first()


def _pantalla(request, actor, form, editando=None):
    bloques = []
    if actor:
        bloques = (
            Disponibilidad.objects
            .filter(actor=actor, fecha__gte=timezone.localdate())
            .order_by('fecha', 'hora_inicio')
        )
    bloques = Paginator(bloques, 10).get_page(request.GET.get('pagina'))
    return render(request, 'simulactores/mi_disponibilidad.html', {
        'actor': actor,
        'form': form,
        'bloques': bloques,
        'pagina': bloques,
        'editando': editando,
    })


@modulo_requerido('disponibilidad_actor')
def mi_disponibilidad_view(request):
    """Lista los bloques del actor y permite registrar o bloquear fechas (#37)."""
    actor = _actor_de(request)

    if request.method == 'POST' and actor:
        form = DisponibilidadForm(request.POST, actor=actor)
        if form.is_valid():
            bloque = form.save(commit=False)
            bloque.actor = actor
            ajustado = False
            with transaction.atomic():
                bloque.save()
                if bloque.tipo_bloque == Disponibilidad.TipoBloque.BLOQUEADO:
                    ajustado = recortar_disponibilidad(
                        actor, bloque.fecha, bloque.hora_inicio, bloque.hora_fin, excluir_pk=bloque.pk)
            if bloque.tipo_bloque == Disponibilidad.TipoBloque.BLOQUEADO:
                mensaje = 'Fecha bloqueada. No se te asignarán simulaciones en ese horario.'
                if ajustado:
                    mensaje += ' Tu disponibilidad en ese horario se ajustó para no cruzarse con el bloqueo.'
                messages.success(request, mensaje)
            else:
                messages.success(request, 'Disponibilidad guardada.')
            return redirect('simulactores:mi_disponibilidad')
    else:
        # HU-36: el calendario del actor enlaza aquí con ?fecha=AAAA-MM-DD.
        inicial = {}
        fecha_url = request.GET.get('fecha')
        if fecha_url:
            try:
                inicial['fecha'] = datetime.date.fromisoformat(fecha_url)
            except ValueError:
                pass
        form = DisponibilidadForm(actor=actor, initial=inicial)

    return _pantalla(request, actor, form)


@modulo_requerido('disponibilidad_actor')
def editar_disponibilidad_view(request, bloque_uuid):
    """#40 escenario 1: modificar la fecha u horario de un bloque sin simulaciones."""
    bloque = _bloque_del_actor(request, bloque_uuid)

    conflicto = _simulacion_del_bloque(bloque)
    if conflicto:
        messages.error(
            request,
            f'Este bloque tiene la simulación {conflicto.solicitud.numero_solicitud} asignada. '
            'Debes gestionar esa simulación primero.'
        )
        return redirect('simulactores:mi_disponibilidad')

    if request.method == 'POST':
        form = DisponibilidadForm(request.POST, instance=bloque, actor=bloque.actor)
        if form.is_valid():
            with transaction.atomic():
                bloque = form.save()
                if bloque.tipo_bloque == Disponibilidad.TipoBloque.BLOQUEADO:
                    recortar_disponibilidad(
                        bloque.actor, bloque.fecha, bloque.hora_inicio, bloque.hora_fin, excluir_pk=bloque.pk)
            messages.success(request, 'Bloque actualizado correctamente.')
            return redirect('simulactores:mi_disponibilidad')
    else:
        form = DisponibilidadForm(instance=bloque, actor=bloque.actor)

    return _pantalla(request, bloque.actor, form, editando=bloque)


@modulo_requerido('disponibilidad_actor')
@require_POST
def eliminar_disponibilidad_view(request, bloque_uuid):
    """#40 escenario 2: no se elimina un bloque con una simulación asignada."""
    bloque = _bloque_del_actor(request, bloque_uuid)

    conflicto = _simulacion_del_bloque(bloque)
    if conflicto:
        messages.error(
            request,
            f'No puedes eliminar este bloque: tienes la simulación {conflicto.solicitud.numero_solicitud} '
            'asignada en ese horario. Debes gestionar esa simulación primero.'
        )
    else:
        bloque.delete()
        messages.success(request, 'Bloque eliminado.')

    return redirect('simulactores:mi_disponibilidad')


# --- T07: atajos (libre/ocupada todo el día y vacaciones) -------------------

DIA_INICIO = datetime.time(0, 0)
DIA_FIN = datetime.time(23, 59)
MAX_DIAS_VACACIONES = 60


class AtajoDisponibilidadForm(forms.Form):
    """T07 + M07: días completos (libre, ocupado, desbloquear) para un día, un rango o fechas sueltas."""
    ACCIONES = (('libre_dia', 'Libre todo el día'), ('ocupada_dia', 'Ocupada todo el día'),
                ('vacaciones', 'Vacaciones'), ('desbloquear', 'Desbloquear'))

    accion = forms.ChoiceField(choices=ACCIONES)
    fecha = forms.DateField(label='Fecha', required=False, input_formats=['%Y-%m-%d'])
    fecha_hasta = forms.DateField(label='Hasta', required=False, input_formats=['%Y-%m-%d'])
    fechas = forms.CharField(required=False)   # fechas sueltas: «2026-12-20,2026-12-24»

    def _fechas_sueltas(self):
        dias = set()
        for texto in (self.cleaned_data.get('fechas') or '').replace(' ', '').split(','):
            if not texto:
                continue
            try:
                dias.add(datetime.date.fromisoformat(texto))
            except ValueError:
                self.add_error('fechas', f'La fecha «{texto}» no es válida.')
                return []
        return sorted(dias)

    def clean(self):
        cleaned = super().clean()
        accion, desde, hasta = cleaned.get('accion'), cleaned.get('fecha'), cleaned.get('fecha_hasta')
        if not accion:
            return cleaned

        sueltas = self._fechas_sueltas() if accion != 'vacaciones' else []
        if self.errors:
            return cleaned
        if sueltas:
            dias = sueltas
        else:
            if not desde:
                self.add_error('fecha', 'Elige la fecha.' if accion != 'vacaciones'
                               else 'Indica la fecha inicial de las vacaciones.')
                return cleaned
            if accion == 'vacaciones' and not hasta:
                self.add_error('fecha_hasta', 'Indica la fecha final de las vacaciones.')
                return cleaned
            hasta = hasta or desde
            if hasta < desde:
                self.add_error('fecha_hasta', 'La fecha final no puede ser anterior a la inicial.')
                return cleaned
            dias = [desde + datetime.timedelta(days=n) for n in range((hasta - desde).days + 1)]

        if dias[0] < timezone.localdate():
            self.add_error('fecha', 'No puedes registrar bloques en fechas pasadas.')
        elif len(dias) > MAX_DIAS_VACACIONES:
            self.add_error('fecha_hasta', f'El máximo es de {MAX_DIAS_VACACIONES} días a la vez.')
        cleaned['dias'] = dias
        cleaned['fecha'], cleaned['hasta'] = dias[0], dias[-1]
        return cleaned


def _huecos(inicio, fin, ocupados):
    """Tramos de inicio-fin que no tocan ninguno de los tramos «ocupados» (lista de (desde, hasta))."""
    huecos, actual = [], inicio
    for desde, hasta in sorted(ocupados):
        if hasta <= actual:
            continue
        if desde > actual:
            huecos.append((actual, min(desde, fin)))
        actual = max(actual, hasta)
        if actual >= fin:
            break
    if actual < fin:
        huecos.append((actual, fin))
    return [(a, b) for a, b in huecos if a < b]


def aplicar_atajo(actor, accion, desde, hasta):
    """Aplica el atajo del día «desde» al día «hasta». Ver aplicar_a_dias."""
    dias = [desde + datetime.timedelta(days=i) for i in range((hasta - desde).days + 1)]
    return aplicar_a_dias(actor, accion, dias)


def aplicar_a_dias(actor, accion, dias):
    """Aplica el atajo a cada día. Devuelve (días_aplicados, días_con_simulación).

    Si algún día tiene una simulación asignada, no se ocupa ninguno (nada se guarda a medias).
    «desbloquear» quita los bloques ocupados de esos días; lo libre y las simulaciones no se tocan.
    """
    L, B = Disponibilidad.TipoBloque.DISPONIBLE, Disponibilidad.TipoBloque.BLOQUEADO

    if accion in ('ocupada_dia', 'vacaciones'):
        con_simulacion = [d for d in dias if simulaciones_en_rango(actor, d, DIA_INICIO, DIA_FIN).exists()]
        if con_simulacion:
            return 0, con_simulacion

    if accion == 'desbloquear':
        borrados, _ = Disponibilidad.objects.filter(actor=actor, fecha__in=dias, tipo_bloque=B).delete()
        return borrados, []

    with transaction.atomic():
        for dia in dias:
            del_dia = Disponibilidad.objects.filter(actor=actor, fecha=dia)
            if accion == 'libre_dia':
                # Se respeta lo ya ocupado: solo se libera lo que no está ocupado.
                for b in del_dia.filter(tipo_bloque=L):
                    if not simulaciones_en_rango(actor, dia, b.hora_inicio, b.hora_fin).exists():
                        b.delete()
                ocupados = list(del_dia.values_list('hora_inicio', 'hora_fin'))
                for inicio, fin in _huecos(DIA_INICIO, DIA_FIN, ocupados):
                    Disponibilidad.objects.create(
                        actor=actor, fecha=dia, hora_inicio=inicio, hora_fin=fin, tipo_bloque=L)
            else:
                del_dia.filter(tipo_bloque=B).delete()
                Disponibilidad.objects.create(
                    actor=actor, fecha=dia, hora_inicio=DIA_INICIO, hora_fin=DIA_FIN, tipo_bloque=B)
                recortar_disponibilidad(actor, dia, DIA_INICIO, DIA_FIN)
    return len(dias), []


def _fechas_texto(dias):
    if len(dias) == 1:
        return f'el {dias[0].strftime("%d/%m/%Y")}'
    seguidos = (dias[-1] - dias[0]).days + 1 == len(dias)
    if seguidos:
        return f'del {dias[0].strftime("%d/%m/%Y")} al {dias[-1].strftime("%d/%m/%Y")} ({len(dias)} días)'
    return f'en {len(dias)} fechas ({", ".join(d.strftime("%d/%m") for d in dias)})'


@modulo_requerido('disponibilidad_actor')
@require_POST
def atajo_disponibilidad_view(request):
    actor = _actor_de(request)
    if not actor:
        return redirect('simulactores:mi_disponibilidad')

    form = AtajoDisponibilidadForm(request.POST)
    if not form.is_valid():
        for errores in form.errors.values():
            messages.error(request, errores[0])
        return redirect('simulactores:mi_disponibilidad')

    accion, dias = form.cleaned_data['accion'], form.cleaned_data['dias']
    desde, hasta = dias[0], dias[-1]
    aplicados, conflictos = aplicar_a_dias(actor, accion, dias)
    if conflictos:
        fechas = ', '.join(d.strftime('%d/%m/%Y') for d in conflictos)
        messages.error(
            request,
            f'No se bloqueó nada: tienes simulaciones asignadas el {fechas}. '
            'Debes gestionarlas primero.')
    elif accion == 'desbloquear':
        if aplicados:
            messages.success(request, f'Desbloqueaste {_fechas_texto(dias)}. Ya no aparecen como ocupados.')
        else:
            messages.info(request, f'No tenías bloques ocupados {_fechas_texto(dias)}.')
    elif accion == 'libre_dia' and len(dias) == 1:
        messages.success(request, f'Quedaste libre todo el día {desde.strftime("%d/%m/%Y")}'
                                  ' (se respetaron tus horas ocupadas).')
    elif accion == 'libre_dia':
        messages.success(request, f'Quedaste libre {_fechas_texto(dias)} (se respetaron tus horas ocupadas).')
    elif accion == 'ocupada_dia' and len(dias) == 1:
        messages.success(request, f'Quedaste ocupada todo el día {desde.strftime("%d/%m/%Y")}.')
    elif accion == 'ocupada_dia':
        messages.success(request, f'Quedaste ocupada {_fechas_texto(dias)}.')
    else:
        messages.success(request, f'Vacaciones registradas del {desde.strftime("%d/%m/%Y")} '
                                  f'al {hasta.strftime("%d/%m/%Y")} ({aplicados} días bloqueados).')
    return redirect('simulactores:mi_disponibilidad')


# --- #38: consulta de disponibilidad del administrador ----------------------

MENSAJE_SIN_ACTORES_FECHA = 'No hay actores disponibles para esta fecha'


MAX_DIAS_CONSULTA = 31


class ConsultaDisponibilidadForm(forms.Form):
    fecha = forms.DateField(
        label='Fecha (desde)',
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
    )
    fecha_hasta = forms.DateField(
        label='Fecha hasta (opcional)', required=False,
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
    )
    hora_inicio = forms.TimeField(
        label='Desde (opcional)', required=False,
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}, format='%H:%M'),
    )
    hora_fin = forms.TimeField(
        label='Hasta (opcional)', required=False,
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}, format='%H:%M'),
    )

    def clean(self):
        cleaned = super().clean()
        inicio = cleaned.get('hora_inicio')
        fin = cleaned.get('hora_fin')

        desde = cleaned.get('fecha')
        hasta = cleaned.get('fecha_hasta')
        if desde and hasta:
            if hasta < desde:
                self.add_error('fecha_hasta', 'La fecha final no puede ser anterior a la inicial.')
            elif (hasta - desde).days + 1 > MAX_DIAS_CONSULTA:
                self.add_error('fecha_hasta', f'El rango máximo es de {MAX_DIAS_CONSULTA} días.')

        if bool(inicio) != bool(fin):
            raise forms.ValidationError('Indica las dos horas o deja ambas vacías.')
        if inicio and fin and fin <= inicio:
            self.add_error('hora_fin', 'La hora final debe ser posterior a la hora inicial.')
        return cleaned


def actores_disponibles(fecha, hora_inicio=None, hora_fin=None):
    """Actores activos con disponibilidad registrada para la fecha.

    Con horario: solo los que tienen bloques disponibles que lo cubren completo,
    sin bloqueos ni simulaciones que se crucen.
    Sin horario: todos los que registraron disponibilidad ese día, con sus
    compromisos (bloqueos y simulaciones) para que el administrador los vea.
    """
    bloques = (
        Disponibilidad.objects
        .filter(
            fecha=fecha,
            tipo_bloque=Disponibilidad.TipoBloque.DISPONIBLE,
            actor__estado=Actor.EstadoActor.ACTIVO,
            actor__usuario__estado='Activo',
        )
        .select_related('actor__usuario')
        .order_by('actor__usuario__nombre', 'hora_inicio')
    )

    filas = {}
    for bloque in bloques:
        actor = bloque.actor
        if actor.pk not in filas:
            filas[actor.pk] = {'actor': actor, 'bloques': [], 'bloqueos': [], 'simulaciones': []}
        filas[actor.pk]['bloques'].append(bloque)

    if hora_inicio and hora_fin:
        # Varios bloques libres seguidos cuentan como uno solo (ej. 8-10 y 10-12 cubren 9-11).
        filas = {
            pk: fila for pk, fila in filas.items()
            if horario_cubierto([(b.hora_inicio, b.hora_fin) for b in fila['bloques']], hora_inicio, hora_fin)
        }

    for actor_id, fila in list(filas.items()):
        actor = fila['actor']
        if hora_inicio and hora_fin:
            inicio, fin = hora_inicio, hora_fin
        else:
            inicio = min(b.hora_inicio for b in fila['bloques'])
            fin = max(b.hora_fin for b in fila['bloques'])

        fila['bloqueos'] = list(Disponibilidad.objects.filter(
            actor=actor, fecha=fecha, tipo_bloque=Disponibilidad.TipoBloque.BLOQUEADO,
            hora_inicio__lt=fin, hora_fin__gt=inicio,
        ).order_by('hora_inicio'))
        fila['simulaciones'] = list(simulaciones_en_rango(actor, fecha, inicio, fin)
                                    .order_by('solicitud__hora_inicio'))

        if hora_inicio and hora_fin and (fila['bloqueos'] or fila['simulaciones']):
            del filas[actor_id]

    return list(filas.values())


def _atajos_de_fechas(request):
    """Enlaces rápidos (hoy, mañana, esta semana...) que conservan el horario elegido."""
    hoy = timezone.localdate()
    lunes = hoy - datetime.timedelta(days=hoy.weekday())
    if hoy.month == 12:
        fin_de_mes = datetime.date(hoy.year, 12, 31)
    else:
        fin_de_mes = datetime.date(hoy.year, hoy.month + 1, 1) - datetime.timedelta(days=1)

    horario = {
        k: request.GET.get(k) for k in ('hora_inicio', 'hora_fin') if request.GET.get(k)
    }

    def enlace(etiqueta, desde, hasta=None):
        datos = {'fecha': desde.isoformat(), **horario}
        if hasta and hasta != desde:
            datos['fecha_hasta'] = hasta.isoformat()
        return {'etiqueta': etiqueta, 'query': urlencode(datos)}

    return [
        enlace('Hoy', hoy),
        enlace('Mañana', hoy + datetime.timedelta(days=1)),
        enlace('Esta semana', lunes, lunes + datetime.timedelta(days=6)),
        enlace('Próximos 7 días', hoy, hoy + datetime.timedelta(days=6)),
        enlace('Este mes', hoy, fin_de_mes),
    ]


@modulo_requerido('disponibilidad_actores')
def consulta_disponibilidad_view(request):
    """#38: el administrador consulta qué actores están disponibles en una fecha, o en un
    rango de fechas (por día, semana o mes), con o sin horario."""
    form = ConsultaDisponibilidadForm(request.GET or None)
    filas = None
    resultados = []
    es_rango = False

    if form.is_bound and form.is_valid():
        desde = form.cleaned_data['fecha']
        hasta = form.cleaned_data.get('fecha_hasta') or desde
        inicio = form.cleaned_data.get('hora_inicio')
        fin = form.cleaned_data.get('hora_fin')
        es_rango = hasta != desde

        for i in range((hasta - desde).days + 1):
            dia = desde + datetime.timedelta(days=i)
            resultados.append({'fecha': dia, 'filas': actores_disponibles(dia, inicio, fin)})

        if es_rango:
            filas = [f for r in resultados for f in r['filas']]  # vacío = nadie en todo el rango
        else:
            filas = resultados[0]['filas']

    return render(request, 'simulactores/consulta_disponibilidad.html', {
        'form': form,
        'filas': filas,
        'es_rango': es_rango,
        'resultados': resultados,
        'dias_con_actores': sum(1 for r in resultados if r['filas']),
        'atajos': _atajos_de_fechas(request),
        'mensaje_sin_actores': MENSAJE_SIN_ACTORES_FECHA,
    })