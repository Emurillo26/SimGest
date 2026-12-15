"""Etiquetas legibles para los campos que se guardan en la bitácora (P2-7).

Un solo diccionario para la vista y el filtro de plantilla, así la
bitácora nunca muestra nombres técnicos como «estado_asignacion».
"""

ETIQUETAS_CAMPOS = {
    # Usuarios y perfil
    'nombre': 'Nombre',
    'correo': 'Correo',
    'email': 'Correo',
    'telefono': 'Teléfono',
    'rol': 'Rol',
    'estado': 'Estado',
    'foto': 'Foto de perfil',
    'perfil_actor': 'Perfil del actor',
    'genero': 'Género',
    'estatura_cm': 'Estatura (cm)',
    'peso_kg': 'Peso (kg)',
    'contextura': 'Contextura',
    'tono_piel': 'Tono de piel',
    'color_cabello': 'Color de cabello',
    'color_ojos': 'Color de ojos',
    'talla_ropa': 'Talla de ropa',
    'talla_calzado': 'Talla de calzado',
    'categorias': 'Categorías',
    # Solicitudes
    'numero_solicitud': 'N.º de solicitud',
    'estado_solicitud': 'Estado de la solicitud',
    'fecha_evento': 'Fecha del evento',
    'escenario': 'Escenario',
    'comentario_rechazo': 'Comentario del rechazo',
    'motivo_cancelacion': 'Motivo de la cancelación',
    'aprobada_con_asignacion': 'Aprobada y asignada',
    'asignaciones_liberadas': 'Asignaciones liberadas',
    # Asignaciones (C-1, C-2, M08, T08, T09)
    'actor': 'Actor',
    'estado_asignacion': 'Estado de la asignación',
    'cambio_actor': 'Cambio de actor',
    'cambio_solicitado': 'Cambio solicitado',
    'motivo_cambio': 'Motivo del cambio',
    'respuesta_cambio': 'Respuesta al cambio',
    'excepcion_manual': 'Excepción manual',
    'actor_registrado_posterior': 'Actor registrado después de la simulación',
    'horario_real': 'Horario real',
    # Pagos
    'estado_pago': 'Estado del pago',
    'monto_pagado': 'Monto pagado',
    'monto_pendiente_calculado': 'Monto pendiente calculado',
    'metodo_pago': 'Método de pago',
    'fecha_pago': 'Fecha del pago',
    'referencia': 'N.º de factura',
    'motivo_anulacion': 'Motivo de la anulación',
    'pago_complementario': 'Pago complementario',
    'diferencia_confirmada': 'Diferencia de monto confirmada',
    'periodo_anio': 'Año del período',
    'tarifas_modalidad': 'Tarifas por modalidad',
    # Exportaciones (R03)
    'numero_documento': 'N.º de documento',
}

VALORES_LEGIBLES = {
    'True': 'Sí',
    'False': 'No',
    'None': '—',
    '': '—',
}


def etiqueta_campo(campo):
    """Nombre legible de un campo; si no está en el diccionario, lo humaniza."""
    if not campo:
        return ''
    if campo in ETIQUETAS_CAMPOS:
        return ETIQUETAS_CAMPOS[campo]
    texto = campo.replace('__', ' ').replace('_', ' ').strip()
    return texto[:1].upper() + texto[1:]


def valor_legible(valor):
    """Muestra booleanos y vacíos de la bitácora en español."""
    if valor is None:
        return '—'
    return VALORES_LEGIBLES.get(str(valor), str(valor))
