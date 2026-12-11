MENU_LATERAL = [
    # --- Administrador ---
    {
        'modulo': 'dashboard_administrador',
        'seccion': 'dashboard_administrador',
        'etiqueta': 'Panel',
        'url_name': 'simulactores:dashboard_administrador',
    },
    {
        'modulo': 'listado_usuarios',
        'seccion': 'listado_usuarios',
        'etiqueta': 'Usuarios y accesos',
        'url_name': 'simulactores:listado_usuarios',
    },
    {
        'modulo': 'gestion_solicitudes',
        'seccion': 'gestion_solicitudes',
        'etiqueta': 'Solicitudes',
        'url_name': 'simulactores:solicitudes_admin',
    },
    {
        'modulo': 'perfil_actores',
        'seccion': 'perfil_actores',
        'etiqueta': 'Actores',
        'url_name': 'simulactores:actores_admin',
    },
    {
        'modulo': 'disponibilidad_actores',
        'seccion': 'disponibilidad_actores',
        'etiqueta': 'Disponibilidad de actores',
        'url_name': 'simulactores:consulta_disponibilidad',
    },
    {
        'modulo': 'panel_contador',
        'seccion': 'panel_contador',
        'etiqueta': 'Panel del contador',
        'url_name': 'simulactores:panel_contador',
    },
    {
        'modulo': 'pagos_actores',
        'seccion': 'pagos_actores',
        'etiqueta': 'Pagos a actores',
        'url_name': 'simulactores:pagos_admin',
    },
    {
        'modulo': 'tarifas_modalidad',
        'seccion': 'tarifas_modalidad',
        'etiqueta': 'Tarifas',
        'url_name': 'simulactores:tarifas_modalidad',
    },
    {
        'modulo': 'pagos_actores',
        'seccion': 'reporte_mensual_actores',
        'etiqueta': 'Reportes',
        'url_name': 'simulactores:reporte_mensual_actores',
    },
    {
        'modulo': 'bitacora_actividad',
        'seccion': 'bitacora_actividad',
        'etiqueta': 'Bitácora de actividad',
        'url_name': 'simulactores:bitacora_actividad',
    },
    {
        'modulo': 'biblioteca_escenarios',
        'seccion': 'biblioteca_escenarios',
        'etiqueta': 'Registro de escenarios',
        'url_name': 'simulactores:biblioteca_escenarios',
    },

    # --- Cliente ---
    {
        'modulo': 'dashboard_cliente',
        'seccion': 'dashboard_cliente',
        'etiqueta': 'Panel',
        'url_name': 'simulactores:dashboard_cliente',
    },
    {
        'modulo': 'dashboard_cliente',
        'seccion': 'mis_solicitudes',
        'etiqueta': 'Mis solicitudes',
        'url_name': 'simulactores:mis_solicitudes',
    },
    {
        'modulo': 'dashboard_cliente',
        'seccion': 'nueva_solicitud',
        'etiqueta': 'Nueva solicitud',
        'url_name': 'simulactores:crear_solicitud',
    },

    # --- Actor ---
    {
        'modulo': 'dashboard_actor',
        'seccion': 'dashboard_actor',
        'etiqueta': 'Mi panel',
        'url_name': 'simulactores:dashboard_actor',
    },
    {
        'modulo': 'dashboard_actor',
        'seccion': 'calendario_actor',
        'etiqueta': 'Mi calendario',
        'url_name': 'simulactores:calendario_actor',
    },
    {
        'modulo': 'disponibilidad_actor',
        'seccion': 'disponibilidad_actor',
        'etiqueta': 'Mi disponibilidad',
        'url_name': 'simulactores:mi_disponibilidad',
    },

    # --- Común a todos los roles ---
    {
        'modulo': 'notificaciones',
        'seccion': 'notificaciones',
        'etiqueta': 'Notificaciones',
        'url_name': 'simulactores:notificaciones',
    },
    {
        'modulo': 'perfil',
        'seccion': 'perfil',
        'etiqueta': 'Mi perfil',
        'url_name': 'simulactores:perfil',
    },
]


VISTA_A_SECCION = {
    'simulactores:dashboard_administrador': 'dashboard_administrador',
    'simulactores:listado_usuarios': 'listado_usuarios',
    'simulactores:actualizar_rol': 'listado_usuarios',
    'simulactores:solicitudes_admin': 'gestion_solicitudes',
    'simulactores:solicitud_admin_detalle': 'gestion_solicitudes',
    'simulactores:asignar_actor': 'gestion_solicitudes',
    'simulactores:actores_admin': 'perfil_actores',
    'simulactores:editar_perfil_actor': 'perfil_actores',
    'simulactores:historial_actor': 'perfil_actores',
    'simulactores:reasignar_actor': 'gestion_solicitudes',
    'simulactores:registrar_actor_posterior': 'gestion_solicitudes',
    'simulactores:panel_contador': 'panel_contador',
    'simulactores:pagos_admin': 'pagos_actores',
    'simulactores:registrar_pago': 'pagos_actores',
    'simulactores:consulta_pagos': 'pagos_actores',
    'simulactores:editar_pago': 'pagos_actores',
    'simulactores:anular_pago': 'pagos_actores',
    'simulactores:tarifas_modalidad': 'tarifas_modalidad',
    'simulactores:reporte_mensual_actores': 'reporte_mensual_actores',
    'simulactores:detalle_horas_actor': 'reporte_mensual_actores',
    'simulactores:bitacora_actividad': 'bitacora_actividad',
    'simulactores:biblioteca_escenarios': 'biblioteca_escenarios',
    'simulactores:crear_escenario': 'biblioteca_escenarios',
    'simulactores:editar_escenario': 'biblioteca_escenarios',
    'simulactores:detalle_escenario': 'biblioteca_escenarios',

    'simulactores:dashboard_cliente': 'dashboard_cliente',
    'simulactores:mis_solicitudes': 'mis_solicitudes',
    'simulactores:historial_solicitudes': 'mis_solicitudes',
    'simulactores:detalle_solicitud': 'mis_solicitudes',
    'simulactores:aprobar_escenario': 'mis_solicitudes',
    'simulactores:rechazar_escenario': 'mis_solicitudes',
    'simulactores:cancelar_solicitud': 'mis_solicitudes',
    'simulactores:crear_solicitud': 'nueva_solicitud',

    'simulactores:dashboard_actor': 'dashboard_actor',
        'simulactores:detalle_simulacion_actor': 'dashboard_actor',
    'simulactores:calendario_actor': 'calendario_actor',
    'simulactores:mi_disponibilidad': 'disponibilidad_actor',
    'simulactores:consulta_disponibilidad': 'disponibilidad_actores',
    'simulactores:editar_disponibilidad': 'disponibilidad_actor',
    'simulactores:eliminar_disponibilidad': 'disponibilidad_actor',

    'simulactores:notificaciones': 'notificaciones',
    'simulactores:abrir_notificacion': 'notificaciones',
    'simulactores:marcar_notificacion_leida': 'notificaciones',
    'simulactores:marcar_notificaciones_leidas': 'notificaciones',

    'simulactores:perfil': 'perfil',
}


MODULOS_SIN_VISTA_TODAVIA = set()  # la biblioteca de escenarios ya tiene vista (HU-21)