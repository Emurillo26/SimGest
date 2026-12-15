import re
import unicodedata

from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import Categoria, Escenario, Escuela, Rol, Solicitud, TipoSimulacion, Usuario


def _normalizar_nombre(nombre):
    """Minúsculas, sin tildes y con un solo espacio entre palabras («José  Pérez» == «jose perez»)."""
    sin_tildes = ''.join(
        c for c in unicodedata.normalize('NFD', nombre or '') if unicodedata.category(c) != 'Mn')
    return ' '.join(sin_tildes.lower().split())


def _solo_digitos(telefono):
    return re.sub(r'\D', '', telefono or '')


def usuario_duplicado_por_nombre(nombre, excluir_pk=None):
    """Otra cuenta con el mismo nombre (sin importar tildes, mayúsculas ni espacios)."""
    clave = _normalizar_nombre(nombre)
    if not clave:
        return None
    candidatos = Usuario.objects.exclude(pk=excluir_pk) if excluir_pk else Usuario.objects.all()
    for otro in candidatos.only('pk', 'nombre'):
        if _normalizar_nombre(otro.nombre) == clave:
            return otro
    return None


def usuario_duplicado_por_telefono(telefono, excluir_pk=None):
    """Otra cuenta con el mismo teléfono (se comparan solo los dígitos)."""
    clave = _solo_digitos(telefono)
    if len(clave) < 7:
        return None
    candidatos = Usuario.objects.exclude(telefono__isnull=True).exclude(telefono='')
    if excluir_pk:
        candidatos = candidatos.exclude(pk=excluir_pk)
    for otro in candidatos.only('pk', 'telefono'):
        if _solo_digitos(otro.telefono) == clave:
            return otro
    return None



# P1-2: dominios mal escritos frecuentes y el dominio correcto que se sugiere.
DOMINIOS_MAL_ESCRITOS = {
    'gmmail.com': 'gmail.com', 'gmial.com': 'gmail.com', 'gmai.com': 'gmail.com',
    'gamil.com': 'gmail.com', 'gnail.com': 'gmail.com', 'gmail.co': 'gmail.com',
    'gmail.con': 'gmail.com', 'gmaill.com': 'gmail.com',
    'hotmial.com': 'hotmail.com', 'hotmai.com': 'hotmail.com', 'hotmal.com': 'hotmail.com',
    'hotmail.con': 'hotmail.com', 'homtail.com': 'hotmail.com',
    'outlok.com': 'outlook.com', 'outloo.com': 'outlook.com', 'outlook.con': 'outlook.com',
    'yahooo.com': 'yahoo.com', 'yaho.com': 'yahoo.com', 'yahoo.con': 'yahoo.com',
}


def sugerir_dominio_correo(email):
    """Si el correo termina en un dominio mal escrito conocido, devuelve el correo corregido."""
    if '@' not in email:
        return None
    usuario, dominio = email.rsplit('@', 1)
    correcto = DOMINIOS_MAL_ESCRITOS.get(dominio.strip().lower())
    return f'{usuario}@{correcto}' if correcto else None


class RegistroClienteForm(forms.Form):
    """
    Formulario público de registro (HU: Registro de clientes).

    Solo crea usuarios con rol Cliente. Actor/Administrador se
    gestionan aparte, desde el módulo de administración
    (ver simulactores/views.py: listado_usuarios / actualizar_rol).
    """

    nombre = forms.CharField(
        max_length=150,
        label="Nombre completo",
        widget=forms.TextInput(
            attrs={
                "class": "form-control"
            }
        ),
    )

    email = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control"
            }
        ),
    )

    telefono = forms.CharField(
        max_length=20,
        required=False,
        label="Teléfono (opcional)",
        widget=forms.TextInput(
            attrs={
                "class": "form-control"
            }
        ),
    )

    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control"
            }
        ),
        label="Contraseña",
        help_text="",
    )

    password2 = forms.CharField(
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control"
            }
        ),
        label="Confirmar contraseña",
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        sugerido = sugerir_dominio_correo(email)
        if sugerido:
            raise forms.ValidationError(
                f"El dominio del correo parece mal escrito. ¿Quisiste escribir {sugerido}?"
            )

        if Usuario.objects.filter(
            email__iexact=email
        ).exists():
            raise forms.ValidationError(
                "Este correo ya está en uso."
            )

        return email

    def clean_nombre(self):
        nombre = ' '.join(self.cleaned_data['nombre'].split())
        if usuario_duplicado_por_nombre(nombre):
            raise forms.ValidationError(
                'Ya existe una cuenta con ese nombre. Si es tuya, inicia sesión o recupera tu contraseña.')
        return nombre

    def clean_telefono(self):
        telefono = (self.cleaned_data.get('telefono') or '').strip()
        if telefono and usuario_duplicado_por_telefono(telefono):
            raise forms.ValidationError('Ese teléfono ya está registrado en otra cuenta.')
        return telefono

    def clean_password(self):
        password = self.cleaned_data.get("password")

        usuario_temporal = Usuario(
            email=self.data.get("email", ""),
            nombre=self.data.get("nombre", ""),
        )

        if password and not re.search(
            r"[A-ZÁÉÍÓÚÜÑ]",
            password
        ):
            raise forms.ValidationError(
                "La contraseña debe tener al menos una letra mayúscula."
            )

        if password and not re.search(
            r"\d",
            password
        ):
            raise forms.ValidationError(
                "La contraseña debe tener al menos un número."
            )

        validate_password(
            password,
            user=usuario_temporal
        )

        return password

    def clean(self):
        cleaned = super().clean()

        password = cleaned.get("password")
        password2 = cleaned.get("password2")

        if (
            password
            and password2
            and password != password2
        ):
            self.add_error(
                "password2",
                "Las contraseñas no coinciden."
            )

        return cleaned


class PerfilForm(forms.Form):
    """
    Edición del perfil propio (HU 12):
    nombre y teléfono.

    El correo es el identificador de acceso,
    por eso no se edita aquí.
    """

    nombre = forms.CharField(
        max_length=150,
        label="Nombre completo",
        error_messages={
            "required": "El nombre es obligatorio."
        },
    )

    telefono = forms.CharField(
        max_length=20,
        required=False,
        label="Teléfono"
    )

    def __init__(
        self,
        *args,
        usuario=None,
        **kwargs
    ):
        self._usuario = usuario

        super().__init__(
            *args,
            **kwargs
        )

    def clean_nombre(self):
        nombre = " ".join(self.cleaned_data["nombre"].split())
        excluir = self._usuario.pk if self._usuario else None
        if usuario_duplicado_por_nombre(nombre, excluir):
            raise forms.ValidationError("Ya existe otra cuenta con ese nombre.")
        return nombre

    def clean_telefono(self):
        telefono = (
            self.cleaned_data.get("telefono")
            or ""
        ).strip() or None
        excluir = self._usuario.pk if self._usuario else None
        if telefono and usuario_duplicado_por_telefono(telefono, excluir):
            raise forms.ValidationError("Ese teléfono ya está registrado en otra cuenta.")
        return telefono


class CambiarPasswordForm(forms.Form):

    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control"
            }
        ),
        label="Nueva contraseña",
        help_text="Dejar en blanco para no cambiarla.",
    )

    password2 = forms.CharField(
        required=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control"
            }
        ),
        label="Confirmar nueva contraseña",
    )

    def __init__(
        self,
        *args,
        usuario=None,
        **kwargs
    ):
        self._usuario = usuario

        super().__init__(
            *args,
            **kwargs
        )

    def clean(self):
        cleaned = super().clean()

        password = cleaned.get("password")
        password2 = cleaned.get("password2")

        if password:

            if password != password2:
                self.add_error(
                    "password2",
                    "Las contraseñas no coinciden."
                )

            else:

                try:

                    validate_password(
                        password,
                        user=self._usuario
                    )

                except forms.ValidationError as error:

                    self.add_error(
                        "password",
                        error
                    )

        return cleaned


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """Campo que acepta uno o varios archivos."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        limpiar = super().clean
        if isinstance(data, (list, tuple)):
            return [limpiar(d, initial) for d in data if d]
        return [limpiar(data, initial)] if data else []


class SolicitudForm(forms.ModelForm):

    MAX_DOCUMENTOS = 10
    MAX_MB = 10

    documentos = MultipleFileField(
        label='Documentos del escenario',
        help_text='Sube los documentos que describen la simulación (guion, descripción, guías). Cualquier tipo de archivo; hasta 10 archivos de 10 MB.',
        required=True,
        error_messages={'required': 'Debes adjuntar al menos un documento.'},
    )

    def clean_documentos(self):
        archivos = self.cleaned_data.get('documentos') or []
        if not archivos:
            raise forms.ValidationError('Debes adjuntar al menos un documento.')
        if len(archivos) > self.MAX_DOCUMENTOS:
            raise forms.ValidationError(f'Puedes adjuntar hasta {self.MAX_DOCUMENTOS} documentos.')
        for a in archivos:
            if a.size > self.MAX_MB * 1024 * 1024:
                raise forms.ValidationError(f'«{a.name}» supera los {self.MAX_MB} MB.')
        return archivos

    def __init__(self, *args, cliente=None, **kwargs):
        # El cliente que está creando la solicitud: el choque de horario
        # solo se revisa contra sus propias solicitudes.
        self.cliente = cliente
        super().__init__(*args, **kwargs)
        self.fields['escuela'].queryset = Escuela.objects.filter(activa=True)
        self.fields['escuela'].required = True
        self.fields['escuela'].empty_label = 'Selecciona la escuela…'
        self.fields['escuela'].error_messages['required'] = 'Selecciona la escuela que solicita la simulación.'

    class Meta:
        model = Solicitud

        fields = [
            'escuela',
            'tipo_simulacion',
            'modalidad',
            'fecha_evento',
            'hora_inicio',
            'hora_fin',
            'cantidad_interpretes',
            'ubicacion',
            'observaciones',
        ]

        widgets = {
            'escuela': forms.Select(attrs={'class': 'form-select'}),
            'tipo_simulacion': forms.Select(
                attrs={
                    'class': 'form-select'
                }
            ),
            'modalidad': forms.Select(
                attrs={
                    'class': 'form-select'
                }
            ),
            'fecha_evento': forms.DateInput(
                attrs={
                    'class': 'form-control',
                    'type': 'date'
                }
            ),
            'hora_inicio': forms.TimeInput(
                attrs={
                    'class': 'form-control',
                    'type': 'time'
                }
            ),
            'hora_fin': forms.TimeInput(
                attrs={
                    'class': 'form-control',
                    'type': 'time'
                }
            ),
            'cantidad_interpretes': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'min': 1
                }
            ),
                        'ubicacion': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej.: Hospital México, Sala de simulación 2'
                }
            ),
            'observaciones': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3
                }
            ),
        }

        labels = {
            'escuela': 'Escuela',
            'tipo_simulacion': 'Tipo de simulación',
            'modalidad': 'Modalidad',
            'fecha_evento': 'Fecha del evento',
            'hora_inicio': 'Hora de inicio',
            'hora_fin': 'Hora de fin',
            'cantidad_interpretes': 'Cantidad de intérpretes',
            'ubicacion': 'Ubicación del evento',
            'observaciones': 'Observaciones (opcional)',
        }

    def clean(self):
        cleaned = super().clean()

        fecha = cleaned.get(
            'fecha_evento'
        )

        inicio = cleaned.get(
            'hora_inicio'
        )

        fin = cleaned.get(
            'hora_fin'
        )

        if fecha and inicio and fin:

            if fin <= inicio:

                self.add_error(
                    'hora_fin',
                    'La hora de fin debe ser posterior a la hora de inicio.'
                )

                return cleaned

            traslape = Solicitud.objects.filter(
                fecha_evento=fecha,
                hora_inicio__lt=fin,
                hora_fin__gt=inicio,
            ).exclude(
                estado=Solicitud.Estado.CANCELADA
            )

            # Cada cliente solo choca con sus propias solicitudes; la
            # capacidad real la define la disponibilidad de los actores.
            if self.cliente is not None:
                traslape = traslape.filter(cliente=self.cliente)

            if traslape.exists():

                self.add_error(
                    'fecha_evento',
                    (
                        'Ya tienes otra solicitud en ese horario. '
                        'Por favor elige otra fecha u horario.'
                    )
                )

                self.add_error(
                    'hora_inicio',
                    ''
                )

                self.add_error(
                    'hora_fin',
                    ''
                )

        return cleaned


class RechazarEscenarioForm(forms.Form):

    comentario = forms.CharField(
        label='Motivo del rechazo',
        widget=forms.Textarea(
            attrs={
                'class': 'form-control',
                'rows': 3
            }
        ),
    )


class CancelarSolicitudForm(forms.Form):

    motivo = forms.CharField(
        required=False,
        label='Motivo de la cancelación (opcional)',
        widget=forms.Textarea(
            attrs={
                'class': 'form-control',
                'rows': 2
            }
        ),
    )


class AsignarEscenarioForm(forms.Form):

    escenario = forms.ModelChoiceField(
        queryset=Escenario.objects.filter(
            estado=Escenario.Estado.ACTIVO
        ),
        label='Escenario a proponer',
        widget=forms.Select(
            attrs={
                'class': 'form-select'
            }
        ),
    )


class CambiarEstadoSolicitudForm(forms.Form):
    """
    HU-19:
    cambio de estado de una solicitud por el administrador.
    """

    estado = forms.ChoiceField(
        choices=Solicitud.Estado.choices,
        label='Nuevo estado',
        widget=forms.Select(
            attrs={
                'class': 'form-select'
            }
        ),
    )

    motivo = forms.CharField(
        required=False,
        label='Motivo de la cancelación',
        widget=forms.Textarea(
            attrs={
                'class': 'form-control',
                'rows': 2
            }
        ),
    )


class EscenarioForm(forms.ModelForm):
    """
    HU-21 / HU-25

    Permite crear y editar escenarios.

    HU-25:
    - Se puede seleccionar una o varias categorías existentes.
    - Debe existir al menos una categoría asociada.
    - Se puede escribir una categoría nueva.
    - La categoría nueva se crea y se asocia automáticamente
      al escenario guardado.
    """

    categorias = forms.ModelMultipleChoiceField(
        queryset=Categoria.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Categorías',
    )

    nueva_categoria = forms.CharField(
        required=False,
        max_length=100,
        label='Crear nueva categoría',
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Ejemplo: Pediatría'
            }
        ),
        help_text=(
            'Opcional. Si escribes una categoría nueva, '
            'se creará y quedará asociada al escenario.'
        ),
    )

    class Meta:
        model = Escenario

        fields = [
            'nombre',
            'descripcion',
            'tipo',
            'categorias',
            'guion',
        ]

        labels = {
            'nombre': 'Nombre del escenario',
            'descripcion': 'Descripción',
            'tipo': 'Tipo de simulación',
            'guion': 'Guion',
        }

        widgets = {
            'nombre': forms.TextInput(
                attrs={
                    'class': 'form-control'
                }
            ),

            'descripcion': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3
                }
            ),

            'tipo': forms.Select(
                attrs={
                    'class': 'form-select'
                }
            ),

            'guion': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 8
                }
            ),
        }

    def __init__(
        self,
        *args,
        **kwargs
    ):
        super().__init__(
            *args,
            **kwargs
        )

        self.fields[
            'categorias'
        ].queryset = Categoria.objects.order_by(
            'nombre'
        )

        for campo in (
            'nombre',
            'descripcion',
            'guion',
            'tipo',
        ):

            self.fields[
                campo
            ].required = True

            self.fields[
                campo
            ].error_messages[
                'required'
            ] = 'Este campo es obligatorio.'

    def full_clean(self):

        super().full_clean()

        for nombre_campo in self.errors:

            if (
                nombre_campo in self.fields
                and nombre_campo != 'categorias'
            ):

                widget = self.fields[
                    nombre_campo
                ].widget

                clases_actuales = widget.attrs.get(
                    'class',
                    ''
                )

                if 'is-invalid' not in clases_actuales:

                    widget.attrs[
                        'class'
                    ] = (
                        clases_actuales
                        + ' is-invalid'
                    ).strip()

    def clean_nombre(self):

        nombre = self.cleaned_data[
            'nombre'
        ].strip()

        if Escenario.objects.filter(
            nombre__iexact=nombre
        ).exclude(
            pk=self.instance.pk
        ).exists():

            raise forms.ValidationError(
                'Ya existe un escenario con ese nombre'
            )

        return nombre

    def clean_nueva_categoria(self):

        nombre = (
            self.cleaned_data.get(
                'nueva_categoria'
            )
            or ''
        ).strip()

        return nombre

    def clean(self):

        cleaned = super().clean()

        categorias = cleaned.get(
            'categorias'
        )

        nueva_categoria = (
            cleaned.get(
                'nueva_categoria'
            )
            or ''
        ).strip()

        tiene_categoria_existente = bool(
            categorias
            and categorias.exists()
        )

        tiene_categoria_nueva = bool(
            nueva_categoria
        )

        if (
            not tiene_categoria_existente
            and not tiene_categoria_nueva
        ):

            self.add_error(
                'categorias',
                'Selecciona al menos una categoría o crea una nueva.'
            )

        return cleaned

    def save(
        self,
        commit=True
    ):

        escenario = super().save(
            commit=commit
        )

        if not commit:
            return escenario

        nueva_categoria = (
            self.cleaned_data.get(
                'nueva_categoria'
            )
            or ''
        ).strip()

        if nueva_categoria:

            categoria = Categoria.objects.filter(
                nombre__iexact=nueva_categoria
            ).first()

            if categoria is None:

                categoria = Categoria.objects.create(
                    nombre=nueva_categoria
                )

            escenario.categorias.add(
                categoria
            )

        return escenario


class UsuarioAdminForm(RegistroClienteForm):
    """El administrador crea una cuenta (cualquier rol) con una contraseña temporal."""

    rol = forms.ModelChoiceField(
        queryset=Rol.objects.all().order_by('nombre'),
        label='Rol',
        empty_label='Selecciona el rol…',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    field_order = ['nombre', 'email', 'telefono', 'rol', 'password', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].label = 'Contraseña temporal'
        self.fields['password2'].label = 'Confirmar contraseña temporal'