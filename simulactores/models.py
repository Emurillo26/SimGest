import uuid as uuid_lib
from datetime import timedelta

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.conf import settings
from django.db import models
from django.utils import timezone


class Rol(models.Model):
    id_rol = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=50, unique=True)

    class Meta:
        db_table = 'rol'

    def __str__(self):
        return self.nombre


class UsuarioManager(BaseUserManager):

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('El usuario debe tener un correo electrónico.')
        email = self.normalize_email(email)
        usuario = self.model(email=email, **extra_fields)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('estado', 'Activo')
        if extra_fields.get('is_staff') is not True:
            raise ValueError('El superusuario debe tener is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('El superusuario debe tener is_superuser=True.')
        if not extra_fields.get('rol'):
            extra_fields['rol'], _ = Rol.objects.get_or_create(nombre='Administrador')
        return self._create_user(email, password, **extra_fields)


class Usuario(AbstractBaseUser, PermissionsMixin):

    ESTADO_CHOICES = [
        ('Pendiente', 'Pendiente de confirmación'),
        ('Activo', 'Activo'),
        ('Desactivado', 'Desactivado'),
    ]

    id_usuario = models.AutoField(primary_key=True)
    uuid = models.UUIDField(
        default=uuid_lib.uuid4, editable=False, unique=True,
        help_text='Identificador único público, para no exponer el id interno secuencial.',
    )
    email = models.EmailField(max_length=150, unique=True)
    nombre = models.CharField(max_length=150)
    telefono = models.CharField(max_length=20, null=True, blank=True)
    foto = models.ImageField(upload_to='fotos_perfil/', null=True, blank=True)
    rol = models.ForeignKey(Rol, on_delete=models.PROTECT, db_column='id_rol', related_name='usuarios')
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='Pendiente')
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    is_staff = models.BooleanField(default=False)

    objects = UsuarioManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['nombre']

    class Meta:
        db_table = 'usuario'

    def __str__(self):
        return self.nombre

    def get_full_name(self):
        return self.nombre

    def get_short_name(self):
        return self.nombre

    @property
    def is_active(self):
        return self.estado == 'Activo'


MATRIZ_PERMISOS = {
    'Administrador': {
        'dashboard_administrador', 'listado_usuarios', 'actualizar_rol',
        'bitacora_actividad', 'perfil', 'biblioteca_escenarios',
        'gestion_solicitudes', 'disponibilidad_actores', 'notificaciones',
        'pagos_actores', 'perfil_actores', 'tarifas_modalidad',
        # Anular un pago es solo del administrador; el contador registra y edita pagos (C-4 / M05).
        'anular_pagos',
    },

    'Contador': {'perfil', 'pagos_actores', 'notificaciones', 'panel_contador'},
    'Actor': {'perfil', 'dashboard_actor', 'disponibilidad_actor', 'notificaciones'},
    'Cliente': {'perfil', 'dashboard_cliente', 'notificaciones'},
}


class Habilidad(models.Model):
    id_habilidad = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = 'habilidad'

    def __str__(self):
        return self.nombre



class Actor(models.Model):

    class TipoTarifa(models.TextChoices):
        POR_HORA = 'Por Hora', 'Por Hora'
        POR_EVENTO = 'Por Evento', 'Por Evento'

    class EstadoActor(models.TextChoices):
        ACTIVO = 'Activo', 'Activo'
        INACTIVO = 'Inactivo', 'Inactivo'

    id_actor = models.AutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid_lib.uuid4, editable=False, unique=True)
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        db_column='id_usuario', related_name='actor',
    )
    fecha_nacimiento = models.DateField(null=True, blank=True)
    genero = models.CharField(max_length=20, null=True, blank=True)
    habilidades = models.ManyToManyField(Habilidad, blank=True, related_name='actores')
    tarifa = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tipo_tarifa = models.CharField(max_length=20, choices=TipoTarifa.choices, null=True, blank=True)
    estado = models.CharField(max_length=20, choices=EstadoActor.choices, default=EstadoActor.ACTIVO)

    # Características físicas: las llena el propio actor desde «Mi perfil».
    COLORES_CABELLO = ['Negro', 'Castaño oscuro', 'Castaño claro', 'Rubio', 'Pelirrojo', 'Canoso', 'Otro']
    COLORES_OJOS = ['Café oscuro', 'Café claro', 'Negros', 'Verdes', 'Azules', 'Grises', 'Miel', 'Otro']
    CONTEXTURAS = ['Delgada/o', 'Atlética/o', 'Media', 'Robusta/o', 'Corpulenta/o']
    TONOS_PIEL = ['Muy clara', 'Clara', 'Media', 'Trigueña', 'Morena', 'Oscura']
    TALLAS_ROPA = ['XS', 'S', 'M', 'L', 'XL', 'XXL', 'XXXL']

    estatura_cm = models.PositiveSmallIntegerField(null=True, blank=True)
    peso_kg = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    color_cabello = models.CharField(max_length=30, null=True, blank=True)
    color_ojos = models.CharField(max_length=30, null=True, blank=True)
    contextura = models.CharField(max_length=30, null=True, blank=True)
    tono_piel = models.CharField(max_length=30, null=True, blank=True)
    talla_ropa = models.CharField(max_length=10, null=True, blank=True)
    talla_calzado = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    otras_caracteristicas = models.TextField(max_length=500, blank=True, default='')

    class Meta:
        db_table = 'actor'

    def __str__(self):
        return self.usuario.nombre


class TarifaActor(models.Model):

    id_tarifa = models.AutoField(primary_key=True)
    actor = models.ForeignKey(Actor, on_delete=models.CASCADE, related_name='historial_tarifas')
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    tipo_tarifa = models.CharField(max_length=20, choices=Actor.TipoTarifa.choices)
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField(null=True, blank=True)  # null = vigente actualmente

    class Meta:
        db_table = 'tarifa_actor'
        ordering = ['-vigente_desde']

    def __str__(self):
        return f'{self.actor} - {self.monto} ({self.vigente_desde})'

    @classmethod
    def vigente_en(cls, actor, fecha):

        return cls.objects.filter(
            actor=actor, vigente_desde__lte=fecha
        ).filter(
            models.Q(vigente_hasta__isnull=True) | models.Q(vigente_hasta__gte=fecha)
        ).order_by('-vigente_desde').first()


class Disponibilidad(models.Model):

    class TipoBloque(models.TextChoices):
        DISPONIBLE = 'Disponible', 'Disponible'
        BLOQUEADO = 'Bloqueado', 'Bloqueado'

    id_disponibilidad = models.AutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid_lib.uuid4, editable=False, unique=True)
    actor = models.ForeignKey(Actor, on_delete=models.CASCADE, db_column='id_actor', related_name='disponibilidades')
    fecha = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    tipo_bloque = models.CharField(max_length=20, choices=TipoBloque.choices, default=TipoBloque.DISPONIBLE)

    class Meta:
        db_table = 'disponibilidad'



class Categoria(models.Model):
    id_categoria = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = 'categoria'

    def __str__(self):
        return self.nombre


class TipoSimulacion(models.TextChoices):

    ECOE = 'Examen ECOE', 'Examen ECOE (Evaluación Clínica Objetiva Estructurada)'
    MANEJO_CRISIS = 'Manejo de Crisis', 'Manejo de Crisis (CRM)'
    COMUNICACION_SPIKES = 'Comunicación SPIKES', 'Comunicación SPIKES'
    SEGURIDAD_PACIENTE = 'Seguridad del Paciente', 'Seguridad del Paciente'
    SIMULACION_CORPORATIVA = 'Simulación Corporativa', 'Simulación Corporativa'
    OTRO = 'Otro', 'Otro'


class Escenario(models.Model):

    class Estado(models.TextChoices):
        ACTIVO = 'Activo', 'Activo'
        ARCHIVADO = 'Archivado', 'Archivado'

    id_escenario = models.AutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid_lib.uuid4, editable=False, unique=True)
    nombre = models.CharField(max_length=150, unique=True)
    descripcion = models.TextField(null=True, blank=True)
    guion = models.TextField(null=True, blank=True)
    tipo = models.CharField(max_length=30, choices=TipoSimulacion.choices, default=TipoSimulacion.OTRO)
    categorias = models.ManyToManyField(Categoria, related_name='escenarios', blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ACTIVO)

    class Meta:
        db_table = 'escenario'

    def __str__(self):
        return self.nombre



class Modalidad(models.TextChoices):
    VIRTUAL = 'Virtual', 'Virtual'
    PRESENCIAL = 'Presencial', 'Presencial'


class TarifaModalidad(models.Model):
    """Tarifa por hora de cada modalidad. La edita el administrador."""

    modalidad = models.CharField(max_length=20, choices=Modalidad.choices, unique=True)
    monto_hora = models.DecimalField(max_digits=10, decimal_places=2)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'tarifa_modalidad'
        ordering = ['modalidad']

    def __str__(self):
        return f'{self.modalidad}: {self.monto_hora}'

    @classmethod
    def monto_de(cls, modalidad):
        tarifa = cls.objects.filter(modalidad=modalidad).first()
        return tarifa.monto_hora if tarifa else None


class Escuela(models.Model):
    """Escuela o facultad que solicita la simulación. La lista es fija, pero el administrador puede ampliarla."""
    nombre = models.CharField(max_length=120, unique=True)
    activa = models.BooleanField(default=True)

    class Meta:
        db_table = 'escuela'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Solicitud(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = 'Pendiente', 'Pendiente'
        EN_REVISION = 'En Revisión', 'En Revisión'
        APROBADA = 'Aprobada', 'Aprobada'
        ACTOR_ASIGNADO = 'Actor Asignado', 'Actor Asignado'
        CONFIRMADA = 'Confirmada', 'Confirmada'
        COMPLETADA = 'Completada', 'Completada'
        CANCELADA = 'Cancelada', 'Cancelada'

    TRANSICIONES_VALIDAS = {
        Estado.PENDIENTE: {Estado.EN_REVISION, Estado.CANCELADA},
        Estado.EN_REVISION: {Estado.APROBADA, Estado.PENDIENTE, Estado.CANCELADA},
        Estado.APROBADA: {Estado.ACTOR_ASIGNADO, Estado.CANCELADA},
        Estado.ACTOR_ASIGNADO: {Estado.CONFIRMADA, Estado.CANCELADA},
        Estado.CONFIRMADA: {Estado.COMPLETADA, Estado.CANCELADA},
        Estado.COMPLETADA: set(),
        Estado.CANCELADA: set(),
    }

    # Las solicitudes con fecha pasada que nunca llegaron a tener actores se cierran solas como
    # «Cancelada» con este motivo (ya no existe un estado «Vencida»).
    MOTIVO_CIERRE_AUTOMATICO = 'Cerrada automáticamente: la fecha del evento ya pasó sin concretarse.'


    DIAS_PLAZO_APROBACION_ESCENARIO = 3

    id_solicitud = models.AutoField(primary_key=True)
    uuid = models.UUIDField(
        default=uuid_lib.uuid4, editable=False, unique=True,
        help_text='Identificador público usado en las URLs, para no exponer el id secuencial ni permitir enumerar solicitudes de otros clientes.',
    )
    numero_solicitud = models.CharField(max_length=20, unique=True, editable=False)
    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        db_column='id_cliente', related_name='solicitudes',
    )
    escenario = models.ForeignKey(
        Escenario, on_delete=models.SET_NULL, db_column='id_escenario',
        null=True, blank=True, related_name='solicitudes',
    )
    tipo_simulacion = models.CharField(max_length=30, choices=TipoSimulacion.choices)
    cantidad_interpretes = models.IntegerField(default=1)
    modalidad = models.CharField(max_length=20, choices=Modalidad.choices, default=Modalidad.PRESENCIAL)
    escuela = models.ForeignKey(
        'Escuela', on_delete=models.PROTECT, db_column='id_escuela',
        null=True, blank=True, related_name='solicitudes',
    )
    # Tarifa por hora vigente al crear la solicitud; así un cambio de precio no altera pagos ya calculados.
    tarifa_hora = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    estado = models.CharField(max_length=30, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    fecha_evento = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    observaciones = models.TextField(null=True, blank=True)
    ubicacion = models.CharField(max_length=255, null=True, blank=True)
    motivo_cancelacion = models.TextField(null=True, blank=True)
    comentario_rechazo = models.TextField(null=True, blank=True)
    # HU-14 escenario 3: plazo para aprobar/rechazar el escenario propuesto.
    fecha_limite_aprobacion = models.DateTimeField(null=True, blank=True)


    ESTADOS_CANCELABLES = {Estado.PENDIENTE, Estado.EN_REVISION, Estado.APROBADA}

    class Meta:
        db_table = 'solicitud'

    def __str__(self):
        return self.numero_solicitud

    def save(self, *args, **kwargs):
        if not self.numero_solicitud:
            from datetime import date
            anio = self.fecha_evento.year if self.fecha_evento else date.today().year
            consecutivo = Solicitud.objects.filter(
                numero_solicitud__startswith=f'SIM-{anio}-'
            ).count() + 1
            self.numero_solicitud = f'SIM-{anio}-{consecutivo:04d}'


        if self.tarifa_hora is None:
            self.tarifa_hora = TarifaModalidad.monto_de(self.modalidad)

        if self.escenario_id and not self.fecha_limite_aprobacion:
            self.fecha_limite_aprobacion = timezone.now() + timedelta(
                days=self.DIAS_PLAZO_APROBACION_ESCENARIO
            )

        super().save(*args, **kwargs)

    def puede_transicionar_a(self, nuevo_estado):
        return nuevo_estado in self.TRANSICIONES_VALIDAS.get(self.estado, set())

    def motivo_no_puede_pasar_a(self, nuevo_estado):
        """Condiciones de negocio de cada estado (se validan en el servidor).

        Devuelve el texto del problema, o None si la solicitud cumple lo que el
        estado exige. La tabla TRANSICIONES_VALIDAS dice a dónde se puede ir; esto
        dice si, además, se cumplen los requisitos de llegar ahí.
        """
        E = self.Estado
        hoy = timezone.localdate()

        if nuevo_estado == E.APROBADA:
            if self.fecha_evento < hoy:
                return 'La fecha del evento ya pasó, así que la solicitud no se puede aprobar.'
            if self.esperando_aprobacion_cliente():
                return 'El cliente todavía no ha aceptado el escenario propuesto. La aprobación la hace el cliente.'

        elif nuevo_estado == E.ACTOR_ASIGNADO:
            vigentes = self.asignaciones.filter(estado__in=('Pendiente', 'Confirmada')).count()
            faltan = self.cantidad_interpretes - vigentes
            if faltan > 0:
                return (
                    f'Faltan {faltan} actor(es) por asignar de los {self.cantidad_interpretes} que pide la solicitud. '
                    'Asígnalos desde «Asignar actor».'
                )

        elif nuevo_estado == E.CONFIRMADA:
            vigentes = list(self.asignaciones.filter(estado__in=('Pendiente', 'Confirmada')))
            if len(vigentes) < self.cantidad_interpretes:
                return 'Todavía no están asignados todos los actores que pide la solicitud.'
            sin_confirmar = [a for a in vigentes if a.estado != 'Confirmada']
            if sin_confirmar:
                return f'Faltan {len(sin_confirmar)} actor(es) por confirmar su participación.'

        elif nuevo_estado == E.COMPLETADA:
            if self.fecha_evento > hoy:
                return 'La simulación todavía no se realiza: la fecha del evento es futura.'
            if self.fecha_evento == hoy and self.hora_fin > timezone.localtime().time():
                return (f'La simulación todavía no termina: hoy termina a las '
                        f'{self.hora_fin.strftime("%I:%M %p").lstrip("0").lower()}.')

        return None

    def puede_cancelar(self):

        return self.estado in self.ESTADOS_CANCELABLES

    def plazo_aprobacion_vencido(self):

        return bool(
            self.fecha_limite_aprobacion
            and timezone.now() > self.fecha_limite_aprobacion
        )

    def datos_cliente_faltantes(self):
        """Qué falta de lo que el cliente debe enviar (escuela y documentos, T05 y T06)."""
        faltan = []
        if not self.escuela_id:
            faltan.append('la escuela')
        if not self.documentos.exists():
            faltan.append('los documentos (guion y material)')
        return faltan

    def requiere_atencion(self, ahora=None):
        """D-5: Aprobada, con Actor Asignado o Confirmada cuya simulación ya terminó.

        Estas solicitudes no se cancelan solas: el administrador registra quién realizó
        la simulación (T09) o la cancela.
        """
        from .asignacion_posterior import ESTADOS_ACTIVAS, simulacion_terminada
        return self.estado in ESTADOS_ACTIVAS and simulacion_terminada(self, ahora)

    def cerrada_automaticamente(self):
        return (
            self.estado == self.Estado.CANCELADA
            and self.motivo_cancelacion == self.MOTIVO_CIERRE_AUTOMATICO
        )

    def esperando_aprobacion_cliente(self):

        return bool(
            self.escenario_id
            and self.estado == self.Estado.EN_REVISION
            and not self.plazo_aprobacion_vencido()
        )



class SolicitudDocumento(models.Model):
    """Documento que el cliente adjunta a su solicitud (guion, descripción del escenario, etc.)."""
    solicitud = models.ForeignKey(Solicitud, on_delete=models.CASCADE, related_name='documentos')
    archivo = models.FileField(upload_to='solicitudes/%Y/%m/')
    nombre_original = models.CharField(max_length=255)
    subido = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'solicitud_documento'
        ordering = ['id']

    def __str__(self):
        return self.nombre_original


class Asignacion(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = 'Pendiente', 'Pendiente de confirmación'
        CONFIRMADA = 'Confirmada', 'Confirmada'
        RECHAZADA = 'Rechazada', 'Rechazada'
        EJECUTADA = 'Ejecutada', 'Ejecutada'
        CANCELADA = 'Cancelada', 'Cancelada'

    id_asignacion = models.AutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid_lib.uuid4, editable=False, unique=True)
    solicitud = models.ForeignKey(Solicitud, on_delete=models.CASCADE, db_column='id_solicitud', related_name='asignaciones')
    actor = models.ForeignKey(Actor, on_delete=models.PROTECT, db_column='id_actor', related_name='asignaciones')
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    motivo_rechazo = models.TextField(null=True, blank=True)
    # C-2 / R04: el actor no rechaza por su cuenta; pide un cambio con motivo y el administrador
    # lo aprueba (la asignación pasa a Rechazada) o lo deniega (el actor sigue asignado).
    cambio_solicitado = models.BooleanField(default=False)
    motivo_cambio = models.TextField(null=True, blank=True)
    fecha_cambio_solicitado = models.DateTimeField(null=True, blank=True)
    respuesta_cambio = models.TextField(null=True, blank=True)
    hora_inicio_real = models.TimeField(null=True, blank=True)
    hora_fin_real = models.TimeField(null=True, blank=True)
    tarifa_aplicada = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # T08: reemplazo asignado por el admin aunque el actor no tenía disponibilidad marcada.
    excepcion_manual = models.BooleanField(default=False)
    motivo_excepcion = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        db_table = 'asignacion'

    def horas_ejecutadas(self):
        """Duración real (HU-31): hora_fin_real - hora_inicio_real."""
        if self.hora_inicio_real and self.hora_fin_real:
            from datetime import datetime
            inicio = datetime.combine(self.solicitud.fecha_evento, self.hora_inicio_real)
            fin = datetime.combine(self.solicitud.fecha_evento, self.hora_fin_real)
            return (fin - inicio).total_seconds() / 3600
        return None


class Pago(models.Model):

    class Estado(models.TextChoices):
        PENDIENTE = 'Pendiente', 'Pendiente'
        PAGADO = 'Pagado', 'Pagado'
        ANULADO = 'Anulado', 'Anulado'

    class MetodoPago(models.TextChoices):
        TRANSFERENCIA = 'Transferencia', 'Transferencia'
        EFECTIVO = 'Efectivo', 'Efectivo'
        SINPE = 'SINPE Móvil', 'SINPE Móvil'
        OTRO = 'Otro', 'Otro'

    id_pago = models.AutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid_lib.uuid4, editable=False, unique=True)
    actor = models.ForeignKey(Actor, on_delete=models.PROTECT, db_column='id_actor', related_name='pagos')
    periodo_mes = models.PositiveSmallIntegerField()
    periodo_anio = models.PositiveSmallIntegerField()
    asignaciones = models.ManyToManyField(
        Asignacion, related_name='pagos', blank=True,
        help_text='Asignaciones ejecutadas cubiertas por este pago mensual.',
    )
    monto_total = models.DecimalField(max_digits=10, decimal_places=2)
    metodo_pago = models.CharField(max_length=20, choices=MetodoPago.choices, null=True, blank=True)
    referencia = models.CharField(max_length=100, null=True, blank=True)
    fecha_pago = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    # Lo que el sistema calculó al registrar el pago, para detectar pagos por otro monto.
    monto_calculado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # Pago extra del mismo mes para simulaciones registradas después del primer pago.
    complementario = models.BooleanField(default=False)

    class Meta:
        db_table = 'pago'

    def __str__(self):
        return f'{self.actor} - {self.periodo_mes}/{self.periodo_anio}'


class Notificacion(models.Model):
    id_notificacion = models.AutoField(primary_key=True)
    uuid = models.UUIDField(default=uuid_lib.uuid4, editable=False, unique=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='id_usuario', related_name='notificaciones')
    mensaje = models.CharField(max_length=255)
    fecha = models.DateTimeField(auto_now_add=True)
    leido = models.BooleanField(default=False)
    # HU-30: a dónde lleva la notificación al abrirla (ruta interna, opcional).
    enlace = models.CharField(max_length=255, blank=True, default='')
    # HU-30 escenario 3: resultado del correo. None = no se intentó enviar,
    # True = enviado, False = falló (la notificación interna se conserva igual).
    correo_enviado = models.BooleanField(null=True, blank=True, default=None)
    error_correo = models.CharField(max_length=255, blank=True, default='')

    class Meta:
        db_table = 'notificacion'


class Bitacora(models.Model):
 
    id_bitacora = models.AutoField(primary_key=True)


    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='id_usuario',
        related_name='bitacoras',
    )

    realizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='bitacoras_realizadas',
    )

    fecha = models.DateTimeField(auto_now_add=True)
    accion = models.CharField(max_length=150, help_text="Categoría del cambio, p. ej. 'Edición por administrador'.")
    campo_modificado = models.CharField(max_length=100, null=True, blank=True)
    valor_anterior = models.TextField(null=True, blank=True)
    valor_nuevo = models.TextField(null=True, blank=True)
    resultado = models.CharField(max_length=50, null=True, blank=True, default='Exitoso')
    ip_origen = models.CharField(max_length=45, null=True, blank=True)

    class Meta:
        db_table = 'bitacora'
        ordering = ['-fecha']

    def __str__(self):
        if self.campo_modificado:
            return f'{self.accion} — {self.campo_modificado}: {self.valor_anterior} → {self.valor_nuevo}'
        return self.accion


class HistorialAcceso(models.Model):


    class Resultado(models.TextChoices):
        EXITOSO = 'Exitoso', 'Exitoso'
        FALLIDO = 'Fallido', 'Fallido'

    id_historial = models.AutoField(primary_key=True)

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='id_usuario',
        related_name='historial_accesos', null=True, blank=True,
    )
    correo_intento = models.EmailField(max_length=150, null=True, blank=True)
    rol = models.CharField(max_length=50, null=True, blank=True)
    fecha = models.DateField(auto_now_add=True)
    hora = models.TimeField(auto_now_add=True)
    resultado = models.CharField(max_length=20, choices=Resultado.choices)
    ip_origen = models.CharField(max_length=45, null=True, blank=True)

    class Meta:
        db_table = 'historial_acceso'
        ordering = ['-fecha', '-hora']