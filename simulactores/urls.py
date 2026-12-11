from django.urls import path
from django.contrib.auth import views as auth_views

from . import foto_perfil, views
from .actor_views import (
    calendario_actor_view,
    confirmar_participacion_view,
    dashboard_actor_view,
    detalle_simulacion_actor_view,
    rechazar_participacion_view,
)
from .disponibilidad_views import (
    consulta_disponibilidad_view,
    editar_disponibilidad_view,
    atajo_disponibilidad_view,
    eliminar_disponibilidad_view,
    mi_disponibilidad_view,
)

from .asignacion_views import asignar_actor_view, reasignar_actor_view, resolver_cambio_actor_view
from .asignacion_posterior_views import registrar_actor_posterior_view
from .historial_actor_views import historial_actor_view
from .perfil_actor_views import actores_admin_view, editar_perfil_actor_view
from .escenario_estado_views import (
    archivar_escenario_view,
    biblioteca_escenarios_hu24_view,
    detalle_escenario_hu24_view,
    reactivar_escenario_view,
)

from .notificaciones_views import (
    abrir_notificacion_view,
    marcar_notificacion_leida_view,
    marcar_todas_leidas_view,
    notificaciones_view,
)

from .contador_views import panel_contador_view
from .pagos_views import (
    anular_pago_view,
    consulta_pendiente_view,
    editar_pago_view,
    pagos_admin_view,
    registrar_pago_view,
    reporte_mensual_view,
    detalle_horas_actor_view,
)
from .reporte_export_views import exportar_reporte_mensual_view
from .password_reset_views import recuperar_contrasena_view
from .tarifas_views import tarifas_modalidad_view


app_name = 'simulactores'


urlpatterns = [
    # ------------------------------------------------------------
    # Inicio
    # ------------------------------------------------------------

    path(
        '',
        views.home_view,
        name='home'
    ),

    # ------------------------------------------------------------
    # Registro
    # ------------------------------------------------------------

    path(
        'registro/',
        views.registro_view,
        name='registro'
    ),

    path(
        'confirmar/<str:token>/',
        views.confirmar_correo_view,
        name='confirmar_correo'
    ),

    # ------------------------------------------------------------
    # Login / Logout
    # ------------------------------------------------------------

    path(
        'login/',
        views.login_view,
        name='login'
    ),

    path(
        'logout/',
        views.logout_view,
        name='logout'
    ),

    # ------------------------------------------------------------
    # HU-03 - Recuperación de contraseña
    # ------------------------------------------------------------

    path(
        'recuperar-contrasena/',
        recuperar_contrasena_view,
        name='password_reset'
    ),

    path(
        'recuperar-contrasena/enviado/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='simulactores/password_reset_done.html'
        ),
        name='password_reset_done'
    ),

    path(
        'restablecer-contrasena/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='simulactores/password_reset_confirm.html',
            success_url='/restablecer-contrasena/completado/'
        ),
        name='password_reset_confirm'
    ),

    path(
        'restablecer-contrasena/completado/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='simulactores/password_reset_complete.html'
        ),
        name='password_reset_complete'
    ),

    # ------------------------------------------------------------
    # Perfil
    # ------------------------------------------------------------

    path(
        'perfil/',
        views.perfil_view,
        name='perfil'
    ),

    # Foto de perfil
    path(
        'perfil/foto/',
        foto_perfil.subir_foto_view,
        name='subir_foto_perfil'
    ),

    path(
        'perfil/foto/quitar/',
        foto_perfil.quitar_foto_view,
        name='quitar_foto_perfil'
    ),

    # ------------------------------------------------------------
    # Usuarios
    # ------------------------------------------------------------

    path(
        'usuarios/',
        views.listado_usuarios,
        name='listado_usuarios'
    ),

    path(
        'usuarios/nuevo/',
        views.crear_usuario_view,
        name='crear_usuario'
    ),

    path(
        'usuarios/<uuid:usuario_uuid>/rol/',
        views.actualizar_rol,
        name='actualizar_rol'
    ),

    # ------------------------------------------------------------
    # Bitácora
    # ------------------------------------------------------------

    path(
        'bitacora-actividad/',
        views.bitacora_actividad_view,
        name='bitacora_actividad'
    ),

    # ------------------------------------------------------------
    # Dashboards
    # ------------------------------------------------------------

    path(
        'dashboard/',
        views.dashboard_cliente_view,
        name='dashboard_cliente'
    ),

    path(
        'dashboard/admin/',
        views.dashboard_administrador_view,
        name='dashboard_administrador'
    ),

    # HU-26 - Dashboard del actor
    path(
        'dashboard/actor/',
        dashboard_actor_view,
        name='dashboard_actor'
    ),

    # HU-27 - Calendario de simulaciones del actor
    path(
        'dashboard/actor/calendario/',
        calendario_actor_view,
        name='calendario_actor'
    ),

    # HU-28 - Detalle de simulación del actor
    path(
        'dashboard/actor/simulaciones/<uuid:solicitud_uuid>/',
        detalle_simulacion_actor_view,
        name='detalle_simulacion_actor'
    ),

    # HU-29 - Confirmar o rechazar participación
    path(
        'dashboard/actor/simulaciones/<uuid:solicitud_uuid>/confirmar/',
        confirmar_participacion_view,
        name='confirmar_participacion'
    ),

    path(
        'dashboard/actor/simulaciones/<uuid:solicitud_uuid>/rechazar/',
        rechazar_participacion_view,
        name='rechazar_participacion'
    ),

    # #37 y #40 - Disponibilidad del actor
    path(
        'disponibilidad/',
        mi_disponibilidad_view,
        name='mi_disponibilidad'
    ),

    path(
        'disponibilidad/atajo/',
        atajo_disponibilidad_view,
        name='atajo_disponibilidad'
    ),
    path(
        'disponibilidad/<uuid:bloque_uuid>/editar/',
        editar_disponibilidad_view,
        name='editar_disponibilidad'
    ),

    path(
        'disponibilidad/<uuid:bloque_uuid>/eliminar/',
        eliminar_disponibilidad_view,
        name='eliminar_disponibilidad'
    ),

    # #38 - Consulta de disponibilidad (administrador)
    path(
        'disponibilidad-actores/',
        consulta_disponibilidad_view,
        name='consulta_disponibilidad'
    ),

    # ------------------------------------------------------------
    # Solicitudes del cliente
    # ------------------------------------------------------------

    path(
        'solicitudes/',
        views.mis_solicitudes_view,
        name='mis_solicitudes'
    ),

    path(
        'solicitudes/nueva/',
        views.crear_solicitud_view,
        name='crear_solicitud'
    ),

    path(
        'solicitudes/historial/',
        views.historial_solicitudes_view,
        name='historial_solicitudes'
    ),

    path(
        'solicitudes/<uuid:solicitud_uuid>/',
        views.detalle_solicitud_view,
        name='detalle_solicitud'
    ),

    path(
        'solicitudes/<uuid:solicitud_uuid>/aprobar/',
        views.aprobar_escenario_view,
        name='aprobar_escenario'
    ),

    path(
        'solicitudes/<uuid:solicitud_uuid>/rechazar/',
        views.rechazar_escenario_view,
        name='rechazar_escenario'
    ),

    path(
        'solicitudes/<uuid:solicitud_uuid>/cancelar/',
        views.cancelar_solicitud_view,
        name='cancelar_solicitud'
    ),

    # ------------------------------------------------------------
    # Gestión de solicitudes del administrador
    # ------------------------------------------------------------

    path(
        'gestion-solicitudes/',
        views.solicitudes_admin_view,
        name='solicitudes_admin'
    ),

    path(
        'gestion-solicitudes/<uuid:solicitud_uuid>/',
        views.solicitud_admin_detalle_view,
        name='solicitud_admin_detalle'
    ),

    # HU-19
    path(
        'gestion-solicitudes/<uuid:solicitud_uuid>/estado/',
        views.cambiar_estado_solicitud_view,
        name='cambiar_estado_solicitud'
    ),

    # HU-37: perfil operativo del actor
    path(
        'actores/',
        actores_admin_view,
        name='actores_admin'
    ),
    path(
        'actores/<uuid:actor_uuid>/perfil/',
        editar_perfil_actor_view,
        name='editar_perfil_actor'
    ),

    # HU-38: historial de asignaciones del actor
    path(
        'actores/<uuid:actor_uuid>/historial/',
        historial_actor_view,
        name='historial_actor'
    ),

    # HU-44 y HU-45
    path(
        'gestion-solicitudes/<uuid:solicitud_uuid>/asignar-actor/',
        asignar_actor_view,
        name='asignar_actor'
    ),

    path(
        'gestion-solicitudes/<uuid:solicitud_uuid>/cambio-actor/<uuid:asignacion_uuid>/',
        resolver_cambio_actor_view,
        name='resolver_cambio_actor'
    ),

    path(
        'gestion-solicitudes/<uuid:solicitud_uuid>/reasignar-actor/',
        reasignar_actor_view,
        name='reasignar_actor'
    ),
    # T09 - Registrar el actor que realizó una simulación ya pasada
    path(
        'gestion-solicitudes/<uuid:solicitud_uuid>/registrar-actor/',
        registrar_actor_posterior_view,
        name='registrar_actor_posterior'
    ),

    # ------------------------------------------------------------
    # Biblioteca de escenarios
    # HU-21 / HU-22 / HU-23 / HU-24 / HU-25
    # ------------------------------------------------------------

    path(
        'escenarios/',
        biblioteca_escenarios_hu24_view,
        name='biblioteca_escenarios'
    ),

    path(
        'escenarios/nuevo/',
        views.crear_escenario_view,
        name='crear_escenario'
    ),

    path(
        'escenarios/<uuid:escenario_uuid>/',
        detalle_escenario_hu24_view,
        name='detalle_escenario'
    ),

    path(
        'escenarios/<uuid:escenario_uuid>/editar/',
        views.editar_escenario_view,
        name='editar_escenario'
    ),

    # HU-24 - Archivar escenario
    path(
        'escenarios/<uuid:escenario_uuid>/archivar/',
        archivar_escenario_view,
        name='archivar_escenario'
    ),

    # HU-24 - Reactivar escenario
    path(
        'escenarios/<uuid:escenario_uuid>/reactivar/',
        reactivar_escenario_view,
        name='reactivar_escenario'
    ),

    # ------------------------------------------------------------
    # HU-43 - Pagos a actores (administrador)
    # ------------------------------------------------------------

    path('contador/', panel_contador_view, name='panel_contador'),
    path(
        'pagos/',
        pagos_admin_view,
        name='pagos_admin'
    ),

    path(
        'pagos/consulta/',
        consulta_pendiente_view,
        name='consulta_pagos'
    ),

    path(
        'pagos/nuevo/',
        registrar_pago_view,
        name='registrar_pago'
    ),

    path(
        'pagos/<uuid:pago_uuid>/editar/',
        editar_pago_view,
        name='editar_pago'
    ),

    path(
        'pagos/<uuid:pago_uuid>/anular/',
        anular_pago_view,
        name='anular_pago'
    ),

    # T02 - Tarifas por modalidad (administrador)
    path(
        'tarifas/',
        tarifas_modalidad_view,
        name='tarifas_modalidad'
    ),

    # HU-41 - Reporte mensual de horas ejecutadas por actor
    path(
        'pagos/reporte/',
        reporte_mensual_view,
        name='reporte_mensual_actores'
    ),

    # Issue 45 - Exportar el reporte mensual a PDF o Excel
    path(
        'pagos/reporte/exportar/',
        exportar_reporte_mensual_view,
        name='exportar_reporte_mensual'
    ),

    # HU-42 - Detalle de horas de un actor
    path(
        'pagos/reporte/actor/<uuid:actor_uuid>/',
        detalle_horas_actor_view,
        name='detalle_horas_actor'
    ),

    # ------------------------------------------------------------
    # HU-30 - Notificaciones
    # ------------------------------------------------------------

    path(
        'notificaciones/',
        notificaciones_view,
        name='notificaciones'
    ),

    path(
        'notificaciones/<uuid:notificacion_uuid>/abrir/',
        abrir_notificacion_view,
        name='abrir_notificacion'
    ),

    path(
        'notificaciones/<uuid:notificacion_uuid>/leida/',
        marcar_notificacion_leida_view,
        name='marcar_notificacion_leida'
    ),

    path(
        'notificaciones/marcar-todas/',
        marcar_todas_leidas_view,
        name='marcar_notificaciones_leidas'
    ),
]