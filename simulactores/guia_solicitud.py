"""R05: guía del detalle de solicitud del administrador.

Según la pantalla de referencia de la profesora, el detalle muestra:
  - una barra de etapas (Pendiente → Completada) con un texto bajo cada una,
  - la respuesta del cliente al escenario propuesto,
  - un panel «Siguiente paso» que explica qué falta y ofrece solo la acción que corresponde.

Aquí solo se arma lo que se muestra. Las reglas de cada estado siguen validándose en el
servidor (Solicitud.motivo_no_puede_pasar_a y cambiar_estado_solicitud_view).
"""
from django.utils import timezone

from .asignacion_posterior import ESTADOS_QUE_OCUPAN, puede_registrar_posterior
from .models import Asignacion, Solicitud

E = Solicitud.Estado

ETAPAS = [
    (E.PENDIENTE, 'Pendiente'),
    (E.EN_REVISION, 'En revisión'),
    (E.APROBADA, 'Aprobada'),
    (E.ACTOR_ASIGNADO, 'Actores asignados'),
    (E.CONFIRMADA, 'Confirmada'),
    (E.COMPLETADA, 'Completada'),
]
ORDEN = [estado for estado, _ in ETAPAS]


def _conteo_actores(solicitud):
    estados = list(solicitud.asignaciones.values_list('estado', flat=True))
    ocupados = sum(1 for e in estados if e in ESTADOS_QUE_OCUPAN)
    confirmados = sum(1 for e in estados if e in (Asignacion.Estado.CONFIRMADA, Asignacion.Estado.EJECUTADA))
    return ocupados, confirmados


def respuesta_cliente(solicitud):
    """(texto, destacar) sobre el escenario propuesto al cliente."""
    if solicitud.estado == E.CANCELADA:
        return ('La solicitud está cancelada.', False)
    if solicitud.estado in ORDEN[2:]:
        return ('Aceptó el escenario.', False)
    if not solicitud.escenario_id:
        if solicitud.comentario_rechazo:
            return (f'Rechazó el escenario anterior: «{solicitud.comentario_rechazo}»', True)
        return ('Todavía no hay un escenario propuesto.', False)
    if solicitud.esperando_aprobacion_cliente():
        return ('Esperando aprobación del escenario.', True)
    if solicitud.plazo_aprobacion_vencido():
        return ('Venció el plazo para responder al escenario.', True)
    return ('Escenario recibido.', False)


def etapas(solicitud, ocupados, confirmados):
    actual = ORDEN.index(solicitud.estado) if solicitud.estado in ORDEN else -1
    if solicitud.estado == E.COMPLETADA:
        actual = len(ORDEN)  # todas hechas
    esperando = solicitud.esperando_aprobacion_cliente()
    detalles = [
        f"{timezone.localtime(solicitud.fecha_solicitud):%d/%m} · recibida" if solicitud.fecha_solicitud else 'recibida',
        'escenario propuesto' if solicitud.escenario_id else 'sin escenario',
        'escenario aceptado' if actual >= 2 else ('falta el sí del cliente' if esperando else 'falta aprobar'),
        f'{ocupados} de {solicitud.cantidad_interpretes}',
        f'{confirmados} de {solicitud.cantidad_interpretes} confirmaron' if ocupados else 'los actores confirman',
        'simulación realizada' if solicitud.estado == E.COMPLETADA else 'se registran las horas',
    ]
    resultado = []
    for i, (estado, nombre) in enumerate(ETAPAS):
        if actual < 0:
            situacion = 'cancelada'
        elif i < actual:
            situacion = 'hecha'
        elif i == actual:
            situacion = 'actual'
        else:
            situacion = 'pendiente'
        resultado.append({'nombre': nombre, 'detalle': detalles[i], 'situacion': situacion})
    return resultado


def siguiente_paso(solicitud, ocupados, puede_asignar_actor, puede_aprobar_y_asignar):
    """Qué falta y qué acción ofrecer.

    accion: None | {'tipo': 'estado', 'estado': ..., 'texto': ...}
                 | {'tipo': 'enlace', 'url_name': ..., 'texto': ...}
    bloqueada: texto del botón desactivado cuando todavía no se puede avanzar.
    """
    paso = {'texto': '', 'accion': None, 'bloqueada': None, 'aviso': False}
    estado = solicitud.estado

    if estado == E.CANCELADA:
        paso['texto'] = 'La solicitud está cancelada y ya no admite cambios.'
        if solicitud.motivo_cancelacion:
            paso['texto'] += f' Motivo: {solicitud.motivo_cancelacion}'
        return paso
    if estado == E.COMPLETADA:
        paso['texto'] = 'La simulación se realizó. Revisa las horas y registra el pago de los actores.'
        paso['accion'] = {'tipo': 'enlace', 'url_name': 'simulactores:registrar_pago', 'texto': 'Registrar pago'}
        return paso
    if puede_registrar_posterior(solicitud):
        paso.update(aviso=True, texto=(
            'La simulación ya terminó y falta registrar quién la realizó. Si no se realizó, cancela la solicitud.'))
        paso['accion'] = {'tipo': 'enlace', 'url_name': 'simulactores:registrar_actor_posterior',
                          'texto': 'Registrar actor que la realizó'}
        return paso

    if estado == E.PENDIENTE:
        faltan = solicitud.datos_cliente_faltantes()
        if faltan:
            paso.update(aviso=True, texto=f'El cliente todavía no ha enviado: {", ".join(faltan)}. '
                                          'Puedes revisarla igual o esperar a que la complete.')
        else:
            paso['texto'] = 'El cliente envió toda la información. Pasa la solicitud a revisión.'
        paso['accion'] = {'tipo': 'estado', 'estado': E.EN_REVISION, 'texto': 'Pasar a revisión'}
        return paso

    if estado == E.EN_REVISION:
        if puede_aprobar_y_asignar:
            paso['texto'] = 'El cliente aceptó el escenario. Ya puedes aprobar la solicitud y asignar los actores.'
            paso['accion'] = {'tipo': 'enlace', 'url_name': 'simulactores:asignar_actor',
                              'texto': 'Aprobar y asignar actor'}
            return paso
        motivo = solicitud.motivo_no_puede_pasar_a(E.APROBADA)
        if solicitud.esperando_aprobacion_cliente():
            limite = solicitud.fecha_limite_aprobacion and timezone.localtime(solicitud.fecha_limite_aprobacion)
            cuando = f' El plazo para responder vence el {limite:%d/%m a las %H:%M}.' if limite else ''
            paso.update(aviso=True, texto='Para aprobar falta que el cliente acepte el escenario.' + cuando)
            paso['bloqueada'] = 'Aprobar solicitud'
        elif motivo:
            paso.update(aviso=True, texto=motivo)
            paso['bloqueada'] = 'Aprobar solicitud'
        else:
            paso['texto'] = 'La solicitud cumple lo necesario para aprobarse.'
            paso['accion'] = {'tipo': 'estado', 'estado': E.APROBADA, 'texto': 'Aprobar solicitud'}
        return paso

    if estado == E.APROBADA:
        faltan = max(solicitud.cantidad_interpretes - ocupados, 0)
        paso['texto'] = (f'Falta asignar {faltan} de {solicitud.cantidad_interpretes} actores.' if faltan
                         else 'Ya están todos los actores; cuando lo confirmes, pasa a «Actor Asignado».')
        if puede_asignar_actor:
            paso['accion'] = {'tipo': 'enlace', 'url_name': 'simulactores:asignar_actor', 'texto': 'Asignar actor'}
        elif not solicitud.motivo_no_puede_pasar_a(E.ACTOR_ASIGNADO):
            paso['accion'] = {'tipo': 'estado', 'estado': E.ACTOR_ASIGNADO, 'texto': 'Marcar actores asignados'}
        return paso

    if estado == E.ACTOR_ASIGNADO:
        motivo = solicitud.motivo_no_puede_pasar_a(E.CONFIRMADA)
        if motivo:
            paso['texto'] = motivo + ' Cada actor confirma desde su panel.'
            paso['bloqueada'] = 'Confirmar solicitud'
        else:
            paso['texto'] = 'Todos los actores confirmaron su participación.'
            paso['accion'] = {'tipo': 'estado', 'estado': E.CONFIRMADA, 'texto': 'Confirmar solicitud'}
        return paso

    if estado == E.CONFIRMADA:
        motivo = solicitud.motivo_no_puede_pasar_a(E.COMPLETADA)
        if motivo:
            paso['texto'] = f'Todo está listo para el {solicitud.fecha_evento:%d/%m/%Y}. ' \
                            'Después de la simulación podrás marcarla como completada.'
            paso['bloqueada'] = 'Marcar como completada'
        else:
            paso['texto'] = 'La simulación ya se realizó. Márcala como completada para registrar las horas.'
            paso['accion'] = {'tipo': 'estado', 'estado': E.COMPLETADA, 'texto': 'Marcar como completada'}
        return paso

    return paso


def contexto_guia(solicitud, puede_asignar_actor, puede_aprobar_y_asignar):
    ocupados, confirmados = _conteo_actores(solicitud)
    texto, destacar = respuesta_cliente(solicitud)
    return {
        'etapas': etapas(solicitud, ocupados, confirmados),
        'respuesta_cliente': texto,
        'respuesta_cliente_destacada': destacar,
        'actores_ocupados': ocupados,
        'siguiente_paso': siguiente_paso(solicitud, ocupados, puede_asignar_actor, puede_aprobar_y_asignar),
        'puede_cancelar_desde_panel': solicitud.puede_transicionar_a(E.CANCELADA),
    }
