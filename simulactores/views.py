import uuid as uuid_lib
from datetime import datetime
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db.models import Count, Prefetch, Q
from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.views.decorators.http import require_POST

from .filtros import FiltroSolicitudesForm
from .forms import (
    AsignarEscenarioForm, CambiarEstadoSolicitudForm, CambiarPasswordForm,
    CancelarSolicitudForm, EscenarioForm, PerfilForm, RechazarEscenarioForm,
    RegistroClienteForm, SolicitudForm, UsuarioAdminForm,
)
from .models import (
    Actor, Asignacion, Bitacora, Categoria, Escenario, HistorialAcceso, Pago, Rol,
    Solicitud, SolicitudDocumento, TipoSimulacion, Usuario,
)
from . import asignacion_posterior, asignacion_service, guia_solicitud, reporte_escuelas
from .etiquetas_bitacora import etiqueta_campo, valor_legible
from .actor_propio import PerfilActorForm, valores_actor
from .permisos import modulo_requerido
from .signals import _resumen as _resumen_solicitud
from .utils import notificar, registrar_cambios
from .vencimiento import cerrar_vencidas, solicitudes_que_requieren_atencion

# Token firmado para el enlace de confirmación de correo (sin migraciones nuevas)
_signer = TimestampSigner()
CONFIRMACION_MAX_AGE = 60 * 60 * 48  # 48 horas



def _enlace_cliente(solicitud):
    """Destino de una notificación para el cliente: el detalle de su solicitud."""
    return reverse('simulactores:detalle_solicitud', args=[solicitud.uuid])


def _enlace_admin(solicitud):
    """Destino de una notificación para el administrador: la gestión de la solicitud."""
    return reverse('simulactores:solicitud_admin_detalle', args=[solicitud.uuid])


def _ip_del_request(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def registro_view(request):
    if request.method == 'POST':
        form = RegistroClienteForm(request.POST)
        if form.is_valid():
            rol_cliente = Rol.objects.get(nombre='Cliente')
            usuario = Usuario.objects.create_user(
                email=form.cleaned_data['email'],
                password=form.cleaned_data['password'],
                nombre=form.cleaned_data['nombre'],
                telefono=form.cleaned_data.get('telefono') or None,
                rol=rol_cliente,
                estado='Pendiente',  # se activa al confirmar el correo
            )
            _enviar_correo_confirmacion(request, usuario)
            messages.success(request, 'Cuenta creada. Revisa tu correo para confirmarla.')
            return redirect('simulactores:login')
        return render(request, 'simulactores/registro.html', {'form': form})

    return render(request, 'simulactores/registro.html', {'form': RegistroClienteForm()})


def _enviar_correo_confirmacion(request, usuario):
    token = _signer.sign(usuario.pk)
    enlace = request.build_absolute_uri(
        reverse('simulactores:confirmar_correo', kwargs={'token': token})
    )
    send_mail(
        'Confirma tu cuenta en Simulactores',
        f'Hola {usuario.nombre},\n\nConfirma tu cuenta haciendo clic aquí:\n{enlace}\n\n'
        f'Este enlace vence en 48 horas.',
        settings.DEFAULT_FROM_EMAIL,
        [usuario.email],
        fail_silently=False,
    )


def confirmar_correo_view(request, token):
    try:
        usuario_id = _signer.unsign(token, max_age=CONFIRMACION_MAX_AGE)
        usuario = Usuario.objects.get(pk=usuario_id)
    except (BadSignature, SignatureExpired, Usuario.DoesNotExist):
        return render(request, 'simulactores/confirmacion_invalida.html')

    if usuario.estado == 'Pendiente':
        usuario.estado = 'Activo'
        usuario.save(update_fields=['estado'])
    return render(request, 'simulactores/confirmacion_exitosa.html')


def login_view(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password')
        ip = _ip_del_request(request)

        usuario = authenticate(request, username=email, password=password)

        if usuario is None:
            usuario_existente = Usuario.objects.filter(email=email).first()
            HistorialAcceso.objects.create(
                usuario=usuario_existente,
                correo_intento=email,
                rol=getattr(usuario_existente.rol, 'nombre', None) if usuario_existente else None,
                resultado=HistorialAcceso.Resultado.FALLIDO,
                ip_origen=ip,
            )
            if usuario_existente and usuario_existente.estado != 'Activo':
                messages.error(request, 'Esta cuenta no está habilitada.')
            else:
                messages.error(request, 'Correo o contraseña incorrectos.')
            return render(request, 'simulactores/login.html')

        login(request, usuario)
        HistorialAcceso.objects.create(
            usuario=usuario,
            correo_intento=usuario.email,
            rol=usuario.rol.nombre,
            resultado=HistorialAcceso.Resultado.EXITOSO,
            ip_origen=ip,
        )
        return redirect('simulactores:home')

    return render(request, 'simulactores/login.html')


def logout_view(request):
    logout(request)
    return redirect('simulactores:login')


@login_required(login_url='simulactores:login')
def home_view(request):

    rol = getattr(request.user.rol, 'nombre', None)
    if rol == 'Cliente':
        return redirect('simulactores:dashboard_cliente')
    if rol == 'Administrador':
        return redirect('simulactores:dashboard_administrador')
    if rol == 'Actor':
        return redirect('simulactores:dashboard_actor')
    if rol == 'Contador':
        return redirect('simulactores:panel_contador')

    return redirect('simulactores:perfil')


def _contexto_perfil(request, perfil_form, password_form, actor_form, actor):
    return {
        'usuario': request.user,
        'perfil_form': perfil_form,
        'password_form': password_form,
        'actor': actor,
        'actor_form': actor_form,
    }


@login_required(login_url='simulactores:login')
def perfil_view(request):
    usuario = request.user
    actor = Actor.objects.filter(usuario=usuario).first()

    if request.method == 'POST':
        perfil_form = PerfilForm(request.POST, usuario=usuario)
        password_form = CambiarPasswordForm(request.POST, usuario=usuario)

        # Copia aparte: validar el formulario ya modifica la instancia en memoria.
        previo = valores_actor(Actor.objects.get(pk=actor.pk)) if actor else None
        actor_form = PerfilActorForm(request.POST, instance=actor) if actor else None

        # Se validan todos los formularios para mostrar todos los errores a la vez.
        perfil_valido = perfil_form.is_valid()
        password_valido = password_form.is_valid()
        actor_valido = actor_form.is_valid() if actor_form else True

        if perfil_valido and password_valido and actor_valido:
            datos = perfil_form.cleaned_data
            anteriores = {
                'nombre': usuario.nombre,
                'telefono': usuario.telefono,
            }

            # El correo es el identificador de acceso: nunca se modifica desde aquí.
            usuario.nombre = datos['nombre']
            usuario.telefono = datos['telefono']

            nueva_password = password_form.cleaned_data.get('password')
            if nueva_password:
                usuario.set_password(nueva_password)

            with transaction.atomic():
                usuario.save()

                cambios_actor = []
                if actor_form:
                    actor = actor_form.save()
                    despues = valores_actor(actor)
                    cambios_actor = [
                        (campo, previo[campo], despues[campo])
                        for campo in previo
                        if str(previo[campo] if previo[campo] is not None else '')
                        != str(despues[campo] if despues[campo] is not None else '')
                    ]

            if nueva_password:
                # Mantiene la sesión abierta después de cambiar la contraseña.
                update_session_auth_hash(request, usuario)

            cambios = [
                (campo, anterior, getattr(usuario, campo))
                for campo, anterior in anteriores.items()
                if anterior != getattr(usuario, campo)
            ]
            if nueva_password:
                cambios.append(('password', '(oculto)', '(oculto)'))

            registrar_cambios(
                usuario, 'Edición de perfil propio', cambios,
                realizado_por=usuario, ip_origen=_ip_del_request(request),
            )
            if cambios_actor:
                registrar_cambios(
                    usuario, 'Perfil de actor actualizado por el actor', cambios_actor,
                    realizado_por=usuario, ip_origen=_ip_del_request(request),
                )
            messages.success(request, 'Perfil actualizado correctamente.')
            return redirect('simulactores:perfil')

        messages.error(request, 'Revisa los campos marcados en rojo. No se guardó ningún cambio.')
        return render(request, 'simulactores/perfil.html', _contexto_perfil(
            request, perfil_form, password_form, actor_form, actor))

    return render(request, 'simulactores/perfil.html', _contexto_perfil(
        request,
        PerfilForm(
            initial={
                'nombre': usuario.nombre,
                'telefono': usuario.telefono or '',
            },
            usuario=usuario,
        ),
        CambiarPasswordForm(usuario=usuario),
        PerfilActorForm(instance=actor) if actor else None,
        actor,
    ))


@modulo_requerido('listado_usuarios')
def listado_usuarios(request):
    usuarios = Usuario.objects.select_related('rol').all().order_by('nombre')

    busqueda = request.GET.get('q', '').strip()
    filtro_rol = request.GET.get('rol', '')
    filtro_estado = request.GET.get('estado', '')

    if busqueda:
        usuarios = usuarios.filter(
            Q(nombre__icontains=busqueda) | Q(email__icontains=busqueda)
        )
    if filtro_rol:
        usuarios = usuarios.filter(rol__nombre=filtro_rol)
    if filtro_estado:
        usuarios = usuarios.filter(estado=filtro_estado)

    paginador = Paginator(usuarios, 10)
    pagina = request.GET.get('pagina')
    usuarios_pagina = paginador.get_page(pagina)

    roles = Rol.objects.all()
    return render(request, 'simulactores/usuarios.html', {
        'usuarios': usuarios_pagina,
        'roles': roles,
        'busqueda': busqueda,
        'filtro_rol': filtro_rol,
        'filtro_estado': filtro_estado,
        'estados': Usuario.ESTADO_CHOICES,
    })


@modulo_requerido('actualizar_rol')
def crear_usuario_view(request):
    """El administrador crea cuentas de cualquier rol (Cliente, Actor, Administrador, Contador)."""
    if request.method == 'POST':
        form = UsuarioAdminForm(request.POST)
        if form.is_valid():
            usuario = Usuario.objects.create_user(
                email=form.cleaned_data['email'],
                password=form.cleaned_data['password'],
                nombre=form.cleaned_data['nombre'],
                telefono=form.cleaned_data.get('telefono') or None,
                rol=form.cleaned_data['rol'],
                estado='Activo',
            )
            registrar_cambios(
                usuario, 'Creación por administrador',
                [('rol', None, usuario.rol.nombre), ('estado', None, usuario.estado)],
                realizado_por=request.user, ip_origen=_ip_del_request(request),
            )
            _asegurar_perfil_actor(usuario)
            if _enviar_datos_de_acceso(request, usuario, form.cleaned_data['password']):
                messages.success(
                    request,
                    f'Cuenta creada para {usuario.nombre} con rol {usuario.rol.nombre}. '
                    f'Se enviaron los datos de acceso a {usuario.email}.',
                )
            else:
                messages.warning(
                    request,
                    f'Cuenta creada para {usuario.nombre} con rol {usuario.rol.nombre}, pero no se pudo '
                    'enviar el correo. Compártele la contraseña temporal para que pueda ingresar.',
                )
            return redirect('simulactores:listado_usuarios')
    else:
        form = UsuarioAdminForm()
    return render(request, 'simulactores/usuario_form.html', {'form': form})


def _asegurar_perfil_actor(usuario):
    """Un usuario con rol Actor siempre debe tener su perfil de actor (si no, no puede entrar a su panel)."""
    if usuario.rol.nombre != 'Actor':
        return False
    _, creado = Actor.objects.get_or_create(usuario=usuario, defaults={'estado': Actor.EstadoActor.ACTIVO})
    return creado


def _enviar_datos_de_acceso(request, usuario, contrasena):
    """Correo con los datos de acceso de una cuenta creada por el administrador.

    Devuelve True si se envió. Si falla, la cuenta queda creada y se deja constancia en la bitácora.
    """
    enlace = request.build_absolute_uri(reverse('simulactores:login'))
    try:
        send_mail(
            'Tus datos de acceso a Simulactores',
            f'Hola {usuario.nombre},\n\n'
            f'El administrador creó tu cuenta con el rol {usuario.rol.nombre}.\n\n'
            f'Correo: {usuario.email}\n'
            f'Contraseña temporal: {contrasena}\n\n'
            f'Ingresa aquí: {enlace}\n\n'
            'Por seguridad, cambia la contraseña después de ingresar.',
            settings.DEFAULT_FROM_EMAIL,
            [usuario.email],
            fail_silently=False,
        )
        return True
    except Exception:
        registrar_cambios(
            usuario, 'Fallo de envío de correo', [('correo', None, usuario.email)],
            resultado='Fallido', realizado_por=request.user, ip_origen=_ip_del_request(request),
        )
        return False


@modulo_requerido('actualizar_rol')
def actualizar_rol(request, usuario_uuid):
    usuario = get_object_or_404(Usuario, uuid=usuario_uuid)

    if request.method == 'POST':
        nuevo_rol = request.POST.get('rol')
        nuevo_estado = request.POST.get('estado')

        rol = get_object_or_404(Rol, nombre=nuevo_rol)

        rol_anterior = usuario.rol.nombre
        estado_anterior = usuario.estado

        # P1-3: el estado solo puede ser uno de los definidos; «Pendiente» solo si ya lo estaba.
        validos = {'Activo', 'Desactivado'}
        if estado_anterior == 'Pendiente':
            validos.add('Pendiente')
        if nuevo_estado not in validos:
            messages.error(request, 'El estado recibido no es válido.')
            return redirect('simulactores:listado_usuarios')

        # P1-3: el administrador no puede cambiar su propio rol ni desactivarse.
        if usuario.pk == request.user.pk and (rol.nombre != rol_anterior or nuevo_estado != estado_anterior):
            messages.error(
                request,
                'No puedes cambiar tu propio rol ni desactivar tu propia cuenta. '
                'Pídeselo a otro administrador.',
            )
            return redirect('simulactores:listado_usuarios')

        usuario.rol = rol
        usuario.estado = nuevo_estado
        usuario.save()
        perfil_creado = _asegurar_perfil_actor(usuario)

        cambios = []
        if rol_anterior != rol.nombre:
            cambios.append(('rol', rol_anterior, rol.nombre))
        if estado_anterior != nuevo_estado:
            cambios.append(('estado', estado_anterior, nuevo_estado))
        if perfil_creado:
            cambios.append(('perfil_actor', None, 'Creado'))

        registrar_cambios(
            usuario, 'Edición por administrador', cambios,
            realizado_por=request.user, ip_origen=_ip_del_request(request),
        )

    return redirect('simulactores:listado_usuarios')


@modulo_requerido('bitacora_actividad')
def bitacora_actividad_view(request):

    accesos = HistorialAcceso.objects.select_related('usuario', 'usuario__rol').all()
    cambios = Bitacora.objects.select_related('usuario', 'usuario__rol', 'realizado_por').all()

    filtro_usuario = request.GET.get('usuario', '')
    try:
        uuid_lib.UUID(filtro_usuario)
    except ValueError:
        filtro_usuario = ''
    filtro_rol = request.GET.get('rol', '')
    filtro_tipo = request.GET.get('tipo', '')  # '' | 'acceso' | 'cambio'
    filtro_desde = request.GET.get('desde', '')
    filtro_hasta = request.GET.get('hasta', '')

    if filtro_usuario:
        accesos = accesos.filter(usuario__uuid=filtro_usuario)
        cambios = cambios.filter(usuario__uuid=filtro_usuario)
    if filtro_desde:
        accesos = accesos.filter(fecha__gte=filtro_desde)
        cambios = cambios.filter(fecha__date__gte=filtro_desde)
    if filtro_hasta:
        accesos = accesos.filter(fecha__lte=filtro_hasta)
        cambios = cambios.filter(fecha__date__lte=filtro_hasta)

    total_fallidos = accesos.filter(resultado=HistorialAcceso.Resultado.FALLIDO).count()

    eventos = []

    if filtro_tipo in ('', 'acceso'):
        for a in accesos:
            if a.hora:
                fecha_hora = datetime.combine(a.fecha, a.hora)

                if timezone.is_naive(fecha_hora):
                    fecha_hora = timezone.make_aware(fecha_hora)
            else:
                fecha_hora = datetime.combine(a.fecha, datetime.min.time())
                if timezone.is_naive(fecha_hora):
                    fecha_hora = timezone.make_aware(fecha_hora)
            eventos.append({
                'fecha': fecha_hora,
                'usuario': a.usuario,
                'usuario_label': a.usuario.nombre if a.usuario else (a.correo_intento or '—'),
                'rol': a.rol,
                'tipo': 'Inicio de sesión',
                'detalle': 'Acceso exitoso' if a.resultado == HistorialAcceso.Resultado.EXITOSO else 'Intento fallido',
                'resultado': a.resultado,
                'ip': a.ip_origen,
                'realizado_por_label': None,
            })

    if filtro_tipo in ('', 'cambio'):
        for b in cambios:
            if b.campo_modificado:
                detalle = (
                    f'{etiqueta_campo(b.campo_modificado)}: '
                    f'{valor_legible(b.valor_anterior)} → {valor_legible(b.valor_nuevo)}'
                )
            else:
                detalle = b.accion
            eventos.append({
                'fecha': b.fecha,
                'usuario': b.usuario,
                'usuario_label': b.usuario.nombre if b.usuario else '—',
                'rol': getattr(b.usuario.rol, 'nombre', None) if b.usuario else None,
                'tipo': b.accion,
                'detalle': detalle,
                'resultado': b.resultado,
                'ip': b.ip_origen,
                'realizado_por_label': b.realizado_por.nombre if b.realizado_por and b.realizado_por_id != b.usuario_id else None,
            })

    if filtro_rol:
        eventos = [e for e in eventos if e['rol'] == filtro_rol]

    eventos.sort(key=lambda e: e['fecha'], reverse=True)

    paginador = Paginator(eventos, 20)
    pagina = request.GET.get('pagina')
    eventos_pagina = paginador.get_page(pagina)

    return render(request, 'simulactores/bitacora_actividad.html', {
        'eventos': eventos_pagina,
        'usuarios': Usuario.objects.all().order_by('nombre'),
        'roles': Rol.objects.all(),
        'filtro_usuario': filtro_usuario,
        'filtro_rol': filtro_rol,
        'filtro_tipo': filtro_tipo,
        'filtro_desde': filtro_desde,
        'filtro_hasta': filtro_hasta,
        'total_fallidos': total_fallidos,
    })


@modulo_requerido('dashboard_administrador')
def dashboard_administrador_view(request):
    cerrar_vencidas()

    usuarios = Usuario.objects.all()
    solicitudes = Solicitud.objects.all()

    resumen = {
        'usuarios_total': usuarios.count(),
        'usuarios_activos': usuarios.filter(estado='Activo').count(),
        'solicitudes_pendientes': solicitudes.filter(estado=Solicitud.Estado.PENDIENTE).count(),
        'solicitudes_en_revision': solicitudes.filter(estado=Solicitud.Estado.EN_REVISION).count(),
        'solicitudes_confirmadas': solicitudes.filter(estado=Solicitud.Estado.CONFIRMADA).count(),
        'intentos_fallidos_recientes': HistorialAcceso.objects.filter(
            resultado=HistorialAcceso.Resultado.FALLIDO
        ).count(),
    }

    solicitudes_recientes = solicitudes.select_related('cliente', 'escenario').order_by('-fecha_solicitud')[:5]

    # Tareas pendientes y tarjetas del panel (todo calculado con datos reales).
    pendientes = {
        'solicitudes': resumen['solicitudes_pendientes'],
        'pagos': Pago.objects.filter(estado=Pago.Estado.PENDIENTE).count(),
        'por_asignar': solicitudes.filter(estado=Solicitud.Estado.APROBADA).count(),
    }
    totales = {
        'actores': Actor.objects.count(),
        'escenarios': Escenario.objects.filter(estado='Activo').count(),
    }
    por_estado = [
        {'etiqueta': estado.label, 'cantidad': solicitudes.filter(estado=estado.value).count(), 'clase': clase}
        for estado, clase in (
            (Solicitud.Estado.PENDIENTE, 'pe'), (Solicitud.Estado.EN_REVISION, 'rv'),
            (Solicitud.Estado.APROBADA, 'ap'), (Solicitud.Estado.ACTOR_ASIGNADO, 'as'),
            (Solicitud.Estado.CONFIRMADA, 'ok'), (Solicitud.Estado.COMPLETADA, 'co'),
            (Solicitud.Estado.CANCELADA, 'ca'),
        )
    ]
    por_estado = [e for e in por_estado if e['cantidad']]

    # T12: simulaciones por escuela en el mes o cuatrimestre elegido.
    periodo_escuelas = reporte_escuelas.leer_periodo(request.GET)
    por_escuela, total_por_escuela = reporte_escuelas.simulaciones_por_escuela(
        periodo_escuelas['desde'], periodo_escuelas['hasta'])

    return render(request, 'simulactores/dashboard_administrador.html', {
        'periodo_escuelas': periodo_escuelas,
        'por_escuela': por_escuela,
        'total_por_escuela': total_por_escuela,
        'total_solicitudes_periodo': reporte_escuelas.solicitudes_del_periodo(
            periodo_escuelas['desde'], periodo_escuelas['hasta']).count(),
        'cuatrimestres': reporte_escuelas.CUATRIMESTRES,
        'resumen': resumen,
        'solicitudes_recientes': solicitudes_recientes,
        'pendientes': pendientes,
        'totales': totales,
        'por_estado': por_estado,
        'actividad': Bitacora.objects.select_related('usuario').order_by('-fecha', '-id_bitacora')[:4],
    })


@modulo_requerido('dashboard_actor')
def dashboard_actor_view(request):

    actor = Actor.objects.filter(usuario=request.user).select_related('usuario').first()
    asignaciones = []
    resumen = {'total': 0, 'pendientes': 0, 'confirmadas': 0}

    if actor:
        asignaciones = actor.asignaciones.select_related('solicitud').order_by('-id_asignacion')
        resumen = {
            'total': asignaciones.count(),
            'pendientes': asignaciones.filter(estado='Pendiente').count(),
            'confirmadas': asignaciones.filter(estado='Confirmada').count(),
        }

    return render(request, 'simulactores/dashboard_actor.html', {
        'actor': actor,
        'asignaciones': asignaciones,
        'resumen': resumen,
    })


def _parse_fecha(texto):
    """Convierte 'AAAA-MM-DD' en date; si viene vacío o mal escrito devuelve None."""
    try:
        return datetime.strptime(texto, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def _querystring(**parametros):
    """Arma 'a=1&b=2' solo con los parámetros que tienen valor."""
    return urlencode({clave: valor for clave, valor in parametros.items() if valor})


FILTRO_ATENCION = 'atencion'


def _contar_actores(solicitudes):
    """R05: columna «Actores» de la lista («1 de 2 · rechazó»)."""
    from .asignacion_posterior import ESTADOS_QUE_OCUPAN
    ids = [s.pk for s in solicitudes]
    conteo = {}
    for solicitud_id, estado in Asignacion.objects.filter(solicitud_id__in=ids).values_list('solicitud_id', 'estado'):
        ocupa, rechazos = conteo.get(solicitud_id, (0, 0))
        conteo[solicitud_id] = (
            ocupa + (estado in ESTADOS_QUE_OCUPAN),
            rechazos + (estado == Asignacion.Estado.RECHAZADA),
        )
    for s in solicitudes:
        s.actores_ocupados, s.actores_rechazos = conteo.get(s.pk, (0, 0))


@modulo_requerido('gestion_solicitudes')
def solicitudes_admin_view(request):
    """Listado de solicitudes con búsqueda (HU-20).

    Filtros que se pueden combinar (se aplican todos a la vez):
      q      -> número de solicitud, nombre o correo del cliente
      estado -> estado de la solicitud
      desde / hasta -> rango de la fecha del evento
    Siempre ordenadas de la más reciente a la más antigua por fecha de creación.
    """
    cerrar_vencidas()

    solicitudes = (
        Solicitud.objects.select_related('cliente', 'escenario').order_by('-fecha_solicitud')
        .prefetch_related(Prefetch(
            'asignaciones',
            queryset=Asignacion.objects.filter(estado__in=asignacion_service.ESTADOS_VIGENTES)
            .select_related('actor__usuario'),
            to_attr='actores_vigentes',
        ))
    )

    filtro_estado = request.GET.get('estado', '')
    filtro_actor = request.GET.get('actor', '').strip()
    try:
        filtro_actor = str(uuid_lib.UUID(filtro_actor)) if filtro_actor else ''
    except ValueError:
        filtro_actor = ''
    busqueda = request.GET.get('q', '').strip()
    desde_txt = request.GET.get('desde', '').strip()
    hasta_txt = request.GET.get('hasta', '').strip()
    desde = _parse_fecha(desde_txt)
    hasta = _parse_fecha(hasta_txt)

    # R05: las que «requieren atención» (D-5) tienen su propio botón y aviso.
    ids_atencion = list(solicitudes_que_requieren_atencion().values_list('pk', flat=True))
    if filtro_estado == FILTRO_ATENCION:
        solicitudes = solicitudes.filter(pk__in=ids_atencion)
    elif filtro_estado:
        solicitudes = solicitudes.filter(estado=filtro_estado)
    if filtro_actor:
        solicitudes = solicitudes.filter(
            asignaciones__actor__uuid=filtro_actor,
            asignaciones__estado__in=asignacion_service.ESTADOS_VIGENTES,
        ).distinct()
    if busqueda:
        solicitudes = solicitudes.filter(
            Q(numero_solicitud__icontains=busqueda)
            | Q(cliente__nombre__icontains=busqueda)
            | Q(cliente__email__icontains=busqueda)
        )
    if desde and hasta and desde > hasta:
        messages.error(request, 'La fecha «Desde» no puede ser posterior a la fecha «Hasta». Se ignoró el rango de fechas.')
        desde = hasta = None
        desde_txt = hasta_txt = ''
    if desde:
        solicitudes = solicitudes.filter(fecha_evento__gte=desde)
    if hasta:
        solicitudes = solicitudes.filter(fecha_evento__lte=hasta)

    paginador = Paginator(solicitudes, 10)
    pagina = request.GET.get('pagina')
    solicitudes_pagina = paginador.get_page(pagina)
    _contar_actores(solicitudes_pagina)

    return render(request, 'simulactores/solicitudes_admin.html', {
        'solicitudes': solicitudes_pagina,
        'total_atencion': len(ids_atencion),
        'filtro_atencion': FILTRO_ATENCION,
        'busqueda': busqueda,
        'filtro_estado': filtro_estado,
        'filtro_actor': filtro_actor,
        'actores': Actor.objects.select_related('usuario').order_by('usuario__nombre'),
        'estados': Solicitud.Estado.choices,
        'filtro_desde': desde_txt if desde else '',
        'filtro_hasta': hasta_txt if hasta else '',
        'hay_filtros': bool(filtro_estado or filtro_actor or busqueda or desde or hasta),
        # Se usan en los enlaces de las pestañas y de la paginación para no perder filtros.
        'qs_sin_estado': _querystring(
            q=busqueda, actor=filtro_actor, desde=desde_txt if desde else '', hasta=hasta_txt if hasta else ''),
        'qs_completo': _querystring(
            q=busqueda, estado=filtro_estado, actor=filtro_actor,
            desde=desde_txt if desde else '', hasta=hasta_txt if hasta else '',
        ),
    })


@modulo_requerido('gestion_solicitudes')
def solicitud_admin_detalle_view(request, solicitud_uuid):
    """HU-18: el administrador asigna (o reemplaza) el escenario de una solicitud."""

    solicitud = get_object_or_404(
        Solicitud.objects.select_related('cliente', 'escenario'), uuid=solicitud_uuid
    )

    # Escenarios que ofrece el selector: activos, del mismo tipo que la solicitud
    # o de tipo "Otro" (generales). El escenario actual siempre se conserva.
    disponibles = Escenario.objects.filter(
        estado=Escenario.Estado.ACTIVO,
        tipo__in=[solicitud.tipo_simulacion, TipoSimulacion.OTRO],
    ).exclude(pk=solicitud.escenario_id)
    sin_escenarios = not disponibles.exists()
    opciones = Escenario.objects.filter(
        Q(pk__in=disponibles.values('pk')) | Q(pk=solicitud.escenario_id)
    ).order_by('nombre')

    form = AsignarEscenarioForm(initial={'escenario': solicitud.escenario_id})

    if request.method == 'POST':
        form = AsignarEscenarioForm(request.POST)
        if form.is_valid():
            if solicitud.estado not in (Solicitud.Estado.PENDIENTE, Solicitud.Estado.EN_REVISION):
                messages.error(request, 'Esta solicitud ya no está en un estado donde se pueda asignar un escenario.')
                return redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)

            nuevo = form.cleaned_data['escenario']
            actual = solicitud.escenario

            if actual and actual.pk == nuevo.pk:
                messages.info(request, 'Esta solicitud ya tiene ese escenario asignado, así que no hay nada que cambiar.')
                return redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)

            # Reemplazar un escenario ya asignado exige confirmación (el modal la envía).
            if actual and request.POST.get('confirmar_reemplazo') != '1':
                messages.warning(
                    request,
                    f'Esta solicitud ya tiene el escenario «{actual.nombre}». Confirma el reemplazo para continuar.',
                )
                return redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)

            escenario_anterior = actual.nombre if actual else None
            estado_anterior = solicitud.estado

            solicitud.escenario = nuevo
            if solicitud.estado == Solicitud.Estado.PENDIENTE:
                solicitud.estado = Solicitud.Estado.EN_REVISION
            solicitud.save()

            cambios = [('escenario', escenario_anterior, solicitud.escenario.nombre)]
            if estado_anterior != solicitud.estado:
                cambios.append(('estado', estado_anterior, solicitud.estado))

            registrar_cambios(
                solicitud.cliente,
                'Escenario reemplazado por administrador' if actual else 'Escenario asignado por administrador',
                cambios,
                realizado_por=request.user, ip_origen=_ip_del_request(request),
            )
            if actual:
                notificar(
                    solicitud.cliente,
                    f'Cambiamos el escenario propuesto para tu solicitud {solicitud.numero_solicitud}. Revisa el nuevo y apruébalo o recházalo.',
                    asunto='Escenario actualizado en Simulactores',
                    enlace=_enlace_cliente(solicitud),
                )
                messages.success(request, 'Escenario reemplazado correctamente. El cliente fue notificado.')
            else:
                notificar(
                    solicitud.cliente,
                    f'Te propusimos un escenario para tu solicitud {solicitud.numero_solicitud}. Revísalo y apruébalo o recházalo.',
                    asunto='Escenario propuesto en Simulactores',
                    enlace=_enlace_cliente(solicitud),
                )
                messages.success(request, 'Escenario asignado correctamente. El cliente fue notificado.')
            return redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)

    # Solo para mostrar: el selector ofrece los escenarios compatibles.
    form.fields['escenario'].queryset = opciones

    # HU-44 / HU-45: botones para asignar o reasignar actor
    puede_asignar_actor = (
        solicitud.estado in asignacion_service.ESTADOS_PARA_ASIGNAR
        and asignacion_service.cupos_libres(solicitud) > 0
    )
    # M08: aprobar y asignar actor en un solo paso (solicitud En Revisión que ya se puede aprobar)
    puede_aprobar_y_asignar = (
        solicitud.estado == Solicitud.Estado.EN_REVISION
        and asignacion_service.problema_para_aprobar_y_asignar(solicitud) is None
    )
    return render(request, 'simulactores/solicitud_admin_detalle.html', {
        'solicitud': solicitud,
        'form': form,
        'sin_escenarios': sin_escenarios,
        'puede_asignar_actor': puede_asignar_actor,
        'hay_rechazos': bool(asignacion_service.rechazos(solicitud)),
        'puede_aprobar_y_asignar': puede_aprobar_y_asignar,
        # R05: etapas, respuesta del cliente y panel «Siguiente paso»
        **guia_solicitud.contexto_guia(solicitud, puede_asignar_actor, puede_aprobar_y_asignar),
        # C-2 / R04: actores que pidieron dejar la simulación y esperan respuesta
        'cambios_pendientes': list(asignacion_service.cambios_pendientes(solicitud)),
        'puede_reasignar_actor': (
            solicitud.estado in asignacion_service.ESTADOS_PARA_REASIGNAR
            and asignacion_service.asignaciones_vigentes(solicitud).exists()
        ),
        # T09: simulación ya pasada sin actor -> registrar quién la realizó
        'puede_registrar_posterior': asignacion_posterior.puede_registrar_posterior(solicitud),
        # HU-19: estados a los que se puede pasar desde el estado actual
        'estado_form': CambiarEstadoSolicitudForm(initial={'estado': solicitud.estado}),
        'transiciones_permitidas': [
            (valor, etiqueta) for valor, etiqueta in Solicitud.Estado.choices
            if solicitud.puede_transicionar_a(valor)
        ],
    })


@modulo_requerido('gestion_solicitudes')
@require_POST
def cambiar_estado_solicitud_view(request, solicitud_uuid):
    """HU-19: el administrador cambia el estado de una solicitud.

    Reglas:
      - Solo se permiten las transiciones de Solicitud.TRANSICIONES_VALIDAS
        (p. ej. Completada -> Pendiente se rechaza y el estado no cambia).
      - Pasar a Cancelada exige el motivo; se guarda, se le explica al cliente
        y se liberan las asignaciones de actores de esa solicitud.
      - Cada estado exige sus condiciones (Solicitud.motivo_no_puede_pasar_a):
        Aprobada, escenario aceptado y fecha futura; Actor Asignado, todos los
        actores pedidos; Confirmada, todos confirmados; Completada, evento ya realizado.
      - En todos los casos se notifica al cliente y se escribe en la bitácora.
    """
    solicitud = get_object_or_404(Solicitud.objects.select_related('cliente', 'escenario'), uuid=solicitud_uuid)
    destino = redirect('simulactores:solicitud_admin_detalle', solicitud_uuid=solicitud.uuid)

    form = CambiarEstadoSolicitudForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Selecciona un estado válido.')
        return destino

    nuevo_estado = form.cleaned_data['estado']
    motivo = form.cleaned_data['motivo'].strip()
    estado_anterior = solicitud.estado

    if nuevo_estado == estado_anterior:
        messages.error(request, f'La solicitud ya está en estado «{estado_anterior}».')
        return destino

    if not solicitud.puede_transicionar_a(nuevo_estado):
        messages.error(
            request,
            f'No se permite cambiar de «{estado_anterior}» a «{nuevo_estado}». '
            f'La solicitud se mantiene en «{estado_anterior}».',
        )
        return destino

    problema = solicitud.motivo_no_puede_pasar_a(nuevo_estado)
    if problema:
        messages.error(request, f'{problema} La solicitud se mantiene en «{estado_anterior}».')
        return destino

    es_cancelacion = nuevo_estado == Solicitud.Estado.CANCELADA
    if es_cancelacion and not motivo:
        messages.error(request, 'Para cancelar la solicitud debes escribir el motivo de la cancelación.')
        return destino

    actores_a_avisar = []
    with transaction.atomic():
        solicitud.estado = nuevo_estado
        cambios = [('estado', estado_anterior, nuevo_estado)]

        if es_cancelacion:
            solicitud.motivo_cancelacion = motivo
            cambios.append(('motivo_cancelacion', None, motivo))
            # "Libera los recursos asignados": los actores asignados quedan liberados.

            actores_a_avisar = [
                a.actor.usuario for a in solicitud.asignaciones.filter(
                    estado__in=[Asignacion.Estado.PENDIENTE, Asignacion.Estado.CONFIRMADA]
                ).select_related('actor__usuario')
            ]
            liberadas = solicitud.asignaciones.exclude(
                estado__in=[Asignacion.Estado.EJECUTADA, Asignacion.Estado.CANCELADA]
            ).update(estado=Asignacion.Estado.CANCELADA)
            if liberadas:
                cambios.append(('asignaciones_liberadas', None, liberadas))

        if nuevo_estado == Solicitud.Estado.COMPLETADA:
            # La simulación se realizó: las participaciones confirmadas pasan a «Ejecutada»
            # con el horario agendado, para que cuenten en las horas del actor y en los pagos.
            ejecutadas = 0
            for asignacion in solicitud.asignaciones.filter(estado=Asignacion.Estado.CONFIRMADA):
                asignacion.estado = Asignacion.Estado.EJECUTADA
                asignacion.hora_inicio_real = asignacion.hora_inicio_real or solicitud.hora_inicio
                asignacion.hora_fin_real = asignacion.hora_fin_real or solicitud.hora_fin
                asignacion.save(update_fields=['estado', 'hora_inicio_real', 'hora_fin_real'])
                ejecutadas += 1
            if ejecutadas:
                cambios.append(('asignaciones_ejecutadas', None, ejecutadas))

        solicitud.save()
        registrar_cambios(
            solicitud.cliente, 'Cambio de estado por administrador', cambios,
            realizado_por=request.user, ip_origen=_ip_del_request(request),
        )

    if es_cancelacion:
        mensaje = (
            f'Tu solicitud {solicitud.numero_solicitud} fue cancelada por el equipo de Simulactores. '
            f'Motivo: {motivo}'
        )
        asunto = 'Solicitud cancelada en Simulactores'
    elif nuevo_estado == Solicitud.Estado.APROBADA:
        mensaje = (
            f'Tu solicitud {solicitud.numero_solicitud} fue aprobada. '
            'En breve te asignaremos un actor y te avisaremos.'
        )
        asunto = 'Tu solicitud fue aprobada en Simulactores'
    else:
        mensaje = (
            f'El estado de tu solicitud {solicitud.numero_solicitud} cambió de '
            f'«{estado_anterior}» a «{nuevo_estado}».'
        )
        asunto = 'Tu solicitud cambió de estado en Simulactores'
    notificar(solicitud.cliente, mensaje, asunto=asunto, enlace=_enlace_cliente(solicitud))
    for usuario_actor in actores_a_avisar:
        notificar(
            usuario_actor,
            f'La simulación {_resumen_solicitud(solicitud)} fue cancelada. Ya no debes asistir.',
            asunto='Simulación cancelada',
            enlace=reverse('simulactores:dashboard_actor'),
        )

    messages.success(request, f'Estado actualizado a «{nuevo_estado}». El cliente fue notificado.')
    return destino


# --------------------------------------------------------------------------
# Biblioteca de escenarios
# --------------------------------------------------------------------------

@modulo_requerido('biblioteca_escenarios')
def crear_escenario_view(request):
    """HU-21: el administrador crea un escenario nuevo.

    - Campos obligatorios incompletos -> el formulario vuelve con los errores
      resaltados y no se guarda nada (criterio 2).
    - Nombre repetido -> "Ya existe un escenario con ese nombre" (criterio 3).
    - Todo correcto -> se guarda con estado 'Activo' (criterio 1).
    """
    if request.method == 'POST':
        form = EscenarioForm(request.POST)
        if form.is_valid():
            escenario = form.save()  # el estado queda 'Activo' por defecto del modelo
            registrar_cambios(
                request.user, 'Creación de escenario',
                [('escenario', None, escenario.nombre)],
                realizado_por=request.user, ip_origen=_ip_del_request(request),
            )
            messages.success(request, f'Escenario «{escenario.nombre}» creado correctamente.')
            return redirect('simulactores:biblioteca_escenarios')
    else:
        form = EscenarioForm()

    return render(request, 'simulactores/escenario_form.html', {'form': form})


def _es_cliente(request):
    return getattr(request.user.rol, 'nombre', None) == 'Cliente'


# HU 11 - Resumen del dashboard del cliente
# Las solicitudes "activas" son todas las que no están completadas ni canceladas
# (incluye Actor Asignado, que está entre Aprobada y Confirmada en el flujo).
ESTADOS_HISTORIAL = (Solicitud.Estado.COMPLETADA, Solicitud.Estado.CANCELADA)

# Orden y color (clase "estado-<clase>" / "seg-<clase>") del indicador de estados activos.
INDICADOR_ACTIVAS = (
    (Solicitud.Estado.PENDIENTE, 'pe'),
    (Solicitud.Estado.EN_REVISION, 'rv'),
    (Solicitud.Estado.APROBADA, 'ap'),
    (Solicitud.Estado.ACTOR_ASIGNADO, 'as'),
    (Solicitud.Estado.CONFIRMADA, 'ok'),
)


@modulo_requerido('dashboard_cliente')
def dashboard_cliente_view(request):
    cerrar_vencidas()

    todas = Solicitud.objects.filter(cliente=request.user)
    activas = (
        todas.exclude(estado__in=ESTADOS_HISTORIAL)
        .select_related('escenario')
        .order_by('-fecha_solicitud')
    )

    # Una sola consulta con el conteo por estado.
    conteo = {
        fila['estado']: fila['n']
        for fila in todas.values('estado').annotate(n=Count('pk')).order_by()
    }

    indicador = [
        {
            'etiqueta': estado.label,
            'clase': clase,
            'cantidad': conteo.get(estado.value, 0),
        }
        for estado, clase in INDICADOR_ACTIVAS
        if conteo.get(estado.value, 0)
    ]

    completadas = conteo.get(Solicitud.Estado.COMPLETADA.value, 0)
    canceladas = conteo.get(Solicitud.Estado.CANCELADA.value, 0)

    resumen = {
        'total': sum(conteo.values()),
        'activas': sum(item['cantidad'] for item in indicador),
        'completadas': completadas,
        'canceladas': canceladas,
        'historial': completadas + canceladas,
    }

    pagina = Paginator(activas, 10).get_page(request.GET.get('pagina'))
    return render(request, 'simulactores/dashboard_cliente.html', {
        'solicitudes': pagina,
        'pagina': pagina,
        'resumen': resumen,
        'indicador': indicador,
        'recientes': request.user.notificaciones.order_by('-fecha', '-id_notificacion')[:3],
    })


@modulo_requerido('dashboard_cliente')
def mis_solicitudes_view(request):
    """HU 17 - Listado completo de las solicitudes del cliente, con filtros."""
    cerrar_vencidas()

    todas = Solicitud.objects.filter(cliente=request.user)

    # Contador por estado para las pestañas (una sola consulta, sin filtros de fecha).
    conteo = {
        fila['estado']: fila['n']
        for fila in todas.values('estado').annotate(n=Count('pk')).order_by()
    }
    total = sum(conteo.values())

    filtro = FiltroSolicitudesForm(request.GET or None)
    datos = filtro.cleaned_data if filtro.is_valid() else {}

    estado_activo = datos.get('estado') or ''
    desde = datos.get('desde')
    hasta = datos.get('hasta')

    solicitudes = todas.select_related('escenario').order_by('-fecha_solicitud')
    if estado_activo:
        solicitudes = solicitudes.filter(estado=estado_activo)
    # Buscador por folio o palabra clave (mockup «Mis solicitudes»).
    busqueda = request.GET.get('q', '').strip()[:100]
    if busqueda:
        solicitudes = solicitudes.filter(
            Q(numero_solicitud__icontains=busqueda)
            | Q(tipo_simulacion__icontains=busqueda)
            | Q(escenario__nombre__icontains=busqueda)
            | Q(ubicacion__icontains=busqueda)
            | Q(observaciones__icontains=busqueda)
        )
    if desde:
        solicitudes = solicitudes.filter(fecha_evento__gte=desde)
    if hasta:
        solicitudes = solicitudes.filter(fecha_evento__lte=hasta)

    # Solo se muestran las pestañas de estados que el cliente realmente tiene
    # (más la que esté seleccionada).
    pestanas = [
        {
            'valor': estado.value,
            'etiqueta': estado.label,
            'cantidad': conteo.get(estado.value, 0),
        }
        for estado in Solicitud.Estado
        if conteo.get(estado.value, 0) or estado.value == estado_activo
    ]

    paginador = Paginator(solicitudes, 10)
    solicitudes_pagina = paginador.get_page(request.GET.get('pagina'))

    return render(request, 'simulactores/mis_solicitudes.html', {
        'solicitudes': solicitudes_pagina,
        'pestanas': pestanas,
        'total': total,
        'filtro': filtro,
        'estado_activo': estado_activo,
        'busqueda': busqueda,
        'desde': desde.isoformat() if desde else '',
        'hasta': hasta.isoformat() if hasta else '',
        'hay_filtros': bool(estado_activo or desde or hasta),
    })


@modulo_requerido('dashboard_cliente')
def historial_solicitudes_view(request):
    cerrar_vencidas()

    solicitudes = (
        Solicitud.objects.filter(cliente=request.user, estado__in=ESTADOS_HISTORIAL)
        .select_related('escenario')
        .order_by('-fecha_solicitud')
    )

    filtro_estado = request.GET.get('estado', '')
    if filtro_estado in ESTADOS_HISTORIAL:
        solicitudes = solicitudes.filter(estado=filtro_estado)
    else:
        filtro_estado = ''

    paginador = Paginator(solicitudes, 10)
    solicitudes_pagina = paginador.get_page(request.GET.get('pagina'))

    return render(request, 'simulactores/historial_solicitudes.html', {
        'solicitudes': solicitudes_pagina,
        'filtro_estado': filtro_estado,
    })


@modulo_requerido('dashboard_cliente')
def crear_solicitud_view(request):

    if request.method == 'POST':
        form = SolicitudForm(request.POST, request.FILES, cliente=request.user)
        if form.is_valid():
            solicitud = form.save(commit=False)
            solicitud.cliente = request.user
            solicitud.save()
            for archivo in form.cleaned_data['documentos']:
                SolicitudDocumento.objects.create(solicitud=solicitud, archivo=archivo, nombre_original=archivo.name[:255])

            registrar_cambios(
                request.user, 'Creación de solicitud',
                [('numero_solicitud', None, solicitud.numero_solicitud)],
                realizado_por=request.user, ip_origen=_ip_del_request(request),
            )
            notificar(
                request.user,
                f'Tu solicitud {solicitud.numero_solicitud} fue registrada y está Pendiente de revisión.',
                asunto='Solicitud registrada en Simulactores',
                enlace=_enlace_cliente(solicitud),
            )

            for admin_usuario in Usuario.objects.filter(rol__nombre='Administrador', estado='Activo'):
                notificar(
                    admin_usuario,
                    f'Hay una nueva solicitud {solicitud.numero_solicitud} pendiente de revisión.',
                    asunto='Nueva solicitud en Simulactores',
                    enlace=_enlace_admin(solicitud),
                )

            messages.success(request, f'Solicitud {solicitud.numero_solicitud} creada correctamente.')
            return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)
    else:
        form = SolicitudForm(cliente=request.user)

    return render(request, 'simulactores/solicitud_form.html', {'form': form})


def _actores_para_el_cliente(solicitud):
    """M01: actores que el cliente ve en su solicitud.

    Solo los vigentes o ya ejecutados; los rechazados y cancelados son
    parte del trabajo interno del administrador y no se le muestran.
    """
    return solicitud.asignaciones.filter(
        estado__in=(
            Asignacion.Estado.PENDIENTE,
            Asignacion.Estado.CONFIRMADA,
            Asignacion.Estado.EJECUTADA,
        )
    ).select_related('actor__usuario').order_by('id_asignacion')


def _obtener_solicitud_del_cliente(request, solicitud_uuid):

    return get_object_or_404(Solicitud, uuid=solicitud_uuid, cliente=request.user)


@modulo_requerido('dashboard_cliente')
def detalle_solicitud_view(request, solicitud_uuid):

    try:
        solicitud = _obtener_solicitud_del_cliente(request, solicitud_uuid)
    except Http404:
        return render(request, 'simulactores/solicitud_no_encontrada.html', status=404)

    return render(request, 'simulactores/solicitud_detalle.html', {
        'solicitud': solicitud,
        'actores_asignados': _actores_para_el_cliente(solicitud),
        'rechazar_form': RechazarEscenarioForm(),
        'cancelar_form': CancelarSolicitudForm(),
    })


@modulo_requerido('dashboard_cliente')
def aprobar_escenario_view(request, solicitud_uuid):

    try:
        solicitud = _obtener_solicitud_del_cliente(request, solicitud_uuid)
    except Http404:
        return render(request, 'simulactores/solicitud_no_encontrada.html', status=404)

    if request.method != 'POST' or not solicitud.esperando_aprobacion_cliente():
        if solicitud.plazo_aprobacion_vencido():
            messages.error(request, 'El plazo para aprobar o rechazar este escenario ya venció. Por favor contacta al administrador.')
        return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)

    if solicitud.fecha_evento < timezone.localdate():
        messages.error(request, 'La fecha del evento ya pasó, así que esta solicitud ya no se puede aprobar.')
        return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)

    estado_anterior = solicitud.estado
    solicitud.estado = Solicitud.Estado.APROBADA
    solicitud.save()

    registrar_cambios(
        request.user, 'Aprobación de escenario propuesto',
        [('estado', estado_anterior, solicitud.estado)],
        realizado_por=request.user, ip_origen=_ip_del_request(request),
    )
    notificar(
        request.user,
        f'Tu solicitud {solicitud.numero_solicitud} quedó aprobada. En breve te asignaremos un actor y te avisaremos.',
        asunto='Tu solicitud fue aprobada en Simulactores',
        enlace=_enlace_cliente(solicitud),
    )
    for admin_usuario in Usuario.objects.filter(rol__nombre='Administrador', estado='Activo'):
        notificar(
            admin_usuario,
            f'El cliente aprobó el escenario propuesto para la solicitud {solicitud.numero_solicitud}.',
            asunto='Escenario aprobado en Simulactores',
            enlace=_enlace_admin(solicitud),
        )
    messages.success(request, 'Escenario aprobado correctamente.')
    return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)


@modulo_requerido('dashboard_cliente')
def rechazar_escenario_view(request, solicitud_uuid):

    try:
        solicitud = _obtener_solicitud_del_cliente(request, solicitud_uuid)
    except Http404:
        return render(request, 'simulactores/solicitud_no_encontrada.html', status=404)

    if not solicitud.esperando_aprobacion_cliente():
        if solicitud.plazo_aprobacion_vencido():
            messages.error(request, 'El plazo para aprobar o rechazar este escenario ya venció. Por favor contacta al administrador.')
        return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)

    if request.method == 'POST':
        form = RechazarEscenarioForm(request.POST)
        if form.is_valid():
            estado_anterior = solicitud.estado
            solicitud.estado = Solicitud.Estado.PENDIENTE
            solicitud.comentario_rechazo = form.cleaned_data['comentario']
            solicitud.escenario = None
            solicitud.fecha_limite_aprobacion = None
            solicitud.save()

            registrar_cambios(
                request.user, 'Rechazo de escenario propuesto',
                [
                    ('estado', estado_anterior, solicitud.estado),
                    ('comentario_rechazo', None, solicitud.comentario_rechazo),
                ],
                realizado_por=request.user, ip_origen=_ip_del_request(request),
            )
            for admin_usuario in Usuario.objects.filter(rol__nombre='Administrador', estado='Activo'):
                notificar(
                    admin_usuario,
                    f'El cliente rechazó el escenario propuesto para la solicitud {solicitud.numero_solicitud}: {solicitud.comentario_rechazo}',
                    asunto='Escenario rechazado en Simulactores',
                    enlace=_enlace_admin(solicitud),
                )
            messages.success(request, 'Escenario rechazado. La solicitud vuelve a estar Pendiente de reasignación.')
            return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)
    else:
        form = RechazarEscenarioForm()

    return render(request, 'simulactores/solicitud_detalle.html', {
        'solicitud': solicitud,
        'actores_asignados': _actores_para_el_cliente(solicitud),
        'rechazar_form': form,
        'cancelar_form': CancelarSolicitudForm(),
        'mostrar_modal_rechazo': True,
    })


@modulo_requerido('dashboard_cliente')
def cancelar_solicitud_view(request, solicitud_uuid):

    try:
        solicitud = _obtener_solicitud_del_cliente(request, solicitud_uuid)
    except Http404:
        return render(request, 'simulactores/solicitud_no_encontrada.html', status=404)

    if not solicitud.puede_cancelar():
        messages.error(request, 'Esta solicitud ya tiene un actor confirmado; para cancelarla debes contactar al administrador.')
        return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)

    if request.method == 'POST':
        form = CancelarSolicitudForm(request.POST)
        if form.is_valid():
            estado_anterior = solicitud.estado
            solicitud.estado = Solicitud.Estado.CANCELADA
            solicitud.motivo_cancelacion = form.cleaned_data.get('motivo') or None
            solicitud.save()

            registrar_cambios(
                request.user, 'Cancelación de solicitud',
                [('estado', estado_anterior, solicitud.estado)],
                realizado_por=request.user, ip_origen=_ip_del_request(request),
            )
            notificar(
                request.user,
                f'Cancelaste la solicitud {solicitud.numero_solicitud}. La fecha quedó libre nuevamente.',
                asunto='Solicitud cancelada en Simulactores',
                enlace=_enlace_cliente(solicitud),
            )
            for admin_usuario in Usuario.objects.filter(rol__nombre='Administrador', estado='Activo'):
                notificar(
                    admin_usuario,
                    f'El cliente canceló la solicitud {solicitud.numero_solicitud}.',
                    asunto='Solicitud cancelada en Simulactores',
                    enlace=_enlace_admin(solicitud),
                )
            messages.success(request, f'Solicitud {solicitud.numero_solicitud} cancelada. La fecha queda libre nuevamente.')
            return redirect('simulactores:dashboard_cliente')

    return redirect('simulactores:detalle_solicitud', solicitud_uuid=solicitud.uuid)


@modulo_requerido('biblioteca_escenarios')
def editar_escenario_view(request, escenario_uuid):
    """HU-22: el administrador edita un escenario existente.

    - Cambios válidos -> 'Escenario actualizado correctamente' (criterio 1).
    - Si el escenario está en solicitudes activas, antes de guardar se muestra
      una advertencia y se pide confirmación (criterio 2). La confirmación
      viaja en el campo oculto 'confirmar_cambio' y se valida aquí en el servidor.
    - Campo obligatorio vacío -> se resalta y no se guarda nada (criterio 3).
    """
    escenario = get_object_or_404(Escenario, uuid=escenario_uuid)
    estados_activos = [
        Solicitud.Estado.PENDIENTE, Solicitud.Estado.EN_REVISION,
        Solicitud.Estado.APROBADA, Solicitud.Estado.ACTOR_ASIGNADO,
        Solicitud.Estado.CONFIRMADA,
    ]
    solicitudes_activas = escenario.solicitudes.filter(estado__in=estados_activos).count()
    requiere_confirmacion = False

    if request.method == 'POST':
        form = EscenarioForm(request.POST, instance=escenario)
        if form.is_valid():
            if solicitudes_activas and request.POST.get('confirmar_cambio') != '1':
                # Se vuelve a mostrar el formulario (con lo escrito) y la advertencia.
                requiere_confirmacion = True
            else:
                anterior = Escenario.objects.get(pk=escenario.pk)
                cats_antes = ', '.join(anterior.categorias.order_by('nombre').values_list('nombre', flat=True))
                datos_antes = {
                    'nombre': anterior.nombre, 'descripcion': anterior.descripcion,
                    'tipo': anterior.tipo, 'guion': anterior.guion,
                }
                escenario = form.save()
                cats_despues = ', '.join(escenario.categorias.order_by('nombre').values_list('nombre', flat=True))
                cambios = [
                    (campo, antes, getattr(escenario, campo))
                    for campo, antes in datos_antes.items()
                    if antes != getattr(escenario, campo)
                ]
                if cats_antes != cats_despues:
                    cambios.append(('categorias', cats_antes, cats_despues))
                if cambios:
                    registrar_cambios(
                        request.user, f'Edición de escenario: {escenario.nombre}'[:150], cambios,
                        realizado_por=request.user, ip_origen=_ip_del_request(request),
                    )
                messages.success(request, 'Escenario actualizado correctamente')
                return redirect('simulactores:biblioteca_escenarios')
    else:
        form = EscenarioForm(instance=escenario)

    return render(request, 'simulactores/escenario_form.html', {
        'form': form,
        'escenario': escenario,
        'solicitudes_activas': solicitudes_activas,
        'requiere_confirmacion': requiere_confirmacion,
    })