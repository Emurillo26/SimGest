"""HU-37: el administrador administra el perfil operativo de los actores.

Perfil operativo = fecha de nacimiento (edad), género, habilidades
y estado activo/inactivo. La disponibilidad se muestra
como resumen y se consulta en «Disponibilidad de actores».
"""
from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .filtros_fisicos import CaracteristicasFisicasMixin
from .habilidades import HabilidadesField, guardar_habilidades, nombres_de
from .asignacion_service import ESTADOS_VIGENTES, edad_de
from .models import Actor, Asignacion, Disponibilidad, Habilidad, Solicitud
from .permisos import modulo_requerido
from .utils import registrar_cambios

EDAD_MINIMA = 18
GENEROS = ['Femenino', 'Masculino', 'Otro']


def _ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class PerfilOperativoForm(forms.ModelForm):

    genero = forms.ChoiceField(
        label='Género', required=True,
        error_messages={'required': 'Selecciona el género del actor.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    habilidades = HabilidadesField()

    class Meta:
        model = Actor
        fields = ['fecha_nacimiento', 'genero', 'estado']
        labels = {
            'fecha_nacimiento': 'Fecha de nacimiento',
            'estado': 'Estado',
        }
        widgets = {
            'fecha_nacimiento': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'estado': forms.Select(attrs={'class': 'form-select'}),
        }
        error_messages = {
            'fecha_nacimiento': {
                'required': 'Indica la fecha de nacimiento.',
                'invalid': 'Escribe una fecha válida.',
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Campos obligatorios del perfil operativo.
        self.fields['fecha_nacimiento'].required = True
        self.initial['habilidades'] = nombres_de(self.instance)

        opciones = list(GENEROS)
        actual = (self.instance.genero or '').strip()
        if actual and actual not in opciones:
            opciones.append(actual)  # no perder un valor cargado antes
        self.fields['genero'].choices = [('', 'Selecciona…')] + [(o, o) for o in opciones]

    def clean_fecha_nacimiento(self):
        fecha = self.cleaned_data.get('fecha_nacimiento')
        if not fecha:
            return fecha
        hoy = timezone.localdate()
        if fecha > hoy:
            raise forms.ValidationError('La fecha de nacimiento no puede ser futura.')
        edad = hoy.year - fecha.year - ((hoy.month, hoy.day) < (fecha.month, fecha.day))
        if edad < EDAD_MINIMA:
            raise forms.ValidationError(f'El actor debe tener al menos {EDAD_MINIMA} años.')
        if edad > 100:
            raise forms.ValidationError('Revisa la fecha de nacimiento: la edad resultante es demasiado alta.')
        return fecha

    def save(self, commit=True):
        actor = super().save(commit=commit)
        if commit:
            guardar_habilidades(actor, self.cleaned_data.get('habilidades', []))
        return actor

    def full_clean(self):
        super().full_clean()
        # Resalta en rojo los campos con error.
        for nombre in self.errors:
            campo = self.fields.get(nombre)
            if campo and not isinstance(campo.widget, forms.CheckboxSelectMultiple):
                clases = campo.widget.attrs.get('class', '')
                campo.widget.attrs['class'] = (clases + ' is-invalid').strip()


def _perfil_completo(actor):
    return bool(actor.fecha_nacimiento and actor.genero)


def _fecha_hace(anios, hoy):
    try:
        return hoy.replace(year=hoy.year - anios)
    except ValueError:  # 29 de febrero
        return hoy.replace(year=hoy.year - anios, day=28)


class FiltroActoresForm(CaracteristicasFisicasMixin):
    """HU-36: filtros por perfil (rango de edad, género, habilidades y estado)."""

    edad_min = forms.IntegerField(
        label='Edad desde', required=False, min_value=0, max_value=120,
        error_messages={'invalid': 'La edad debe ser un número entero.',
                        'min_value': 'La edad no puede ser negativa.',
                        'max_value': 'Revisa la edad: es demasiado alta.'},
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Mín.'}),
    )
    edad_max = forms.IntegerField(
        label='Edad hasta', required=False, min_value=0, max_value=120,
        error_messages={'invalid': 'La edad debe ser un número entero.',
                        'min_value': 'La edad no puede ser negativa.',
                        'max_value': 'Revisa la edad: es demasiado alta.'},
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Máx.'}),
    )
    genero = forms.ChoiceField(
        label='Género', required=False,
        choices=[('', 'Todos')] + [(g, g) for g in GENEROS],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    estado = forms.ChoiceField(
        label='Estado', required=False,
        choices=[('', 'Todos')] + list(Actor.EstadoActor.choices),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    habilidades = forms.ModelMultipleChoiceField(
        label='Habilidades', required=False, queryset=Habilidad.objects.order_by('nombre'),
        widget=forms.CheckboxSelectMultiple,
    )

    def clean(self):
        datos = super().clean()
        minimo, maximo = datos.get('edad_min'), datos.get('edad_max')
        if minimo is not None and maximo is not None and minimo > maximo:
            self.add_error('edad_max', 'La edad máxima no puede ser menor que la mínima.')
        return datos

    def filtrar(self, queryset, hoy=None):
        hoy = hoy or timezone.localdate()
        datos = self.cleaned_data
        if datos.get('edad_min') is not None:
            queryset = queryset.filter(fecha_nacimiento__lte=_fecha_hace(datos['edad_min'], hoy))
        if datos.get('edad_max') is not None:
            queryset = queryset.filter(fecha_nacimiento__gt=_fecha_hace(datos['edad_max'] + 1, hoy))
        if datos.get('genero'):
            queryset = queryset.filter(genero=datos['genero'])
        if datos.get('estado'):
            queryset = queryset.filter(estado=datos['estado'])
        for habilidad in datos.get('habilidades') or []:
            queryset = queryset.filter(habilidades=habilidad)  # debe tener todas las elegidas
        return self.filtrar_fisico(queryset)

    def hay_criterios(self):
        d = self.cleaned_data
        return (
            d.get('edad_min') is not None or d.get('edad_max') is not None
            or bool(d.get('genero')) or bool(d.get('estado')) or bool(d.get('habilidades'))
            or self.hay_criterios_fisicos()
        )


@modulo_requerido('perfil_actores')
def actores_admin_view(request):
    """Lista de actores con su perfil operativo (HU-37) y filtros por perfil (HU-36)."""
    actores = (
        Actor.objects.select_related('usuario').prefetch_related('habilidades')
        .order_by('usuario__nombre')
    )
    total_actores = actores.count()

    filtro = FiltroActoresForm(request.GET or None)
    filtrando = False
    if filtro.is_bound:
        if filtro.is_valid():
            actores = filtro.filtrar(actores).distinct()
            filtrando = filtro.hay_criterios()
        else:
            messages.error(request, 'Revisa los filtros: hay datos que no son válidos.')

    pagina = Paginator(actores, 10).get_page(request.GET.get('pagina'))
    filas = [
        {
            'actor': a,
            'edad': edad_de(a),
            'habilidades': [h.nombre for h in a.habilidades.all()],
            'completo': _perfil_completo(a),
        }
        for a in pagina
    ]
    return render(request, 'simulactores/actores_admin.html', {
        'filas': filas,
        'pagina': pagina,
        'filtro': filtro,
        'filtrando': filtrando,
        'total_actores': total_actores,
    })


def _resumen_disponibilidad(actor):
    return list(
        Disponibilidad.objects.filter(actor=actor, fecha__gte=timezone.localdate())
        .order_by('fecha', 'hora_inicio')[:6]
    )


def _simulaciones_pendientes(actor):
    return Asignacion.objects.filter(
        actor=actor, estado__in=ESTADOS_VIGENTES,
        solicitud__fecha_evento__gte=timezone.localdate(),
    ).exclude(solicitud__estado=Solicitud.Estado.CANCELADA).count()


@modulo_requerido('perfil_actores')
def editar_perfil_actor_view(request, actor_uuid):
    from .actor_propio import resumen_fisico
    """HU-37: editar el perfil operativo de un actor."""
    actor = get_object_or_404(Actor.objects.select_related('usuario'), uuid=actor_uuid)

    if request.method == 'POST':
        # Copia aparte: validar el formulario ya modifica la instancia en memoria.
        previo = Actor.objects.prefetch_related('habilidades').get(pk=actor.pk)
        antes = {
            'fecha_nacimiento': previo.fecha_nacimiento,
            'genero': previo.genero,
            'estado': previo.estado,
            'habilidades': ', '.join(sorted(h.nombre for h in previo.habilidades.all())),
        }
        form = PerfilOperativoForm(request.POST, instance=actor)
        if form.is_valid():
            with transaction.atomic():
                actor = form.save()
                despues = {
                    'fecha_nacimiento': actor.fecha_nacimiento,
                    'genero': actor.genero,
                    'estado': actor.estado,
                    'habilidades': ', '.join(sorted(h.nombre for h in actor.habilidades.all())),
                }
                cambios = [
                    (campo, antes[campo], despues[campo])
                    for campo in antes
                    if str(antes[campo]) != str(despues[campo])
                ]
                if cambios:
                    registrar_cambios(
                        actor.usuario, 'Perfil operativo del actor actualizado', cambios,
                        realizado_por=request.user, ip_origen=_ip(request),
                    )

            if cambios:
                messages.success(request, f'Perfil operativo de {actor.usuario.nombre} actualizado correctamente.')
            else:
                messages.info(request, 'No hiciste ningún cambio en el perfil.')

            pendientes = _simulaciones_pendientes(actor)
            if actor.estado == Actor.EstadoActor.INACTIVO and pendientes:
                messages.warning(
                    request,
                    f'El actor quedó inactivo pero tiene {pendientes} simulación(es) asignada(s) por venir. '
                    'Gestiona esas asignaciones (por ejemplo, con «Reasignar actor»).',
                )
            return redirect('simulactores:actores_admin')
        messages.error(request, 'Revisa los campos marcados en rojo. No se guardó ningún cambio.')
    else:
        form = PerfilOperativoForm(instance=actor)

    return render(request, 'simulactores/actor_perfil_form.html', {
        'actor': actor,
        'form': form,
        'edad': edad_de(actor),
        'bloques': _resumen_disponibilidad(actor),
        'fisicos': resumen_fisico(actor),
    })