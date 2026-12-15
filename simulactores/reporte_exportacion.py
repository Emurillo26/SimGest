"""HU-45: exportación del reporte de horas y pagos a Excel o PDF.

Recibe el mismo resultado que se muestra en pantalla (pagos_views.generar_reporte),
así que respeta el período (semana, mes o trimestre) y el filtro por actor.
"""
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from .montos import formato_colones

CARPETA_FUENTES = Path(__file__).resolve().parent / 'static' / 'simulactores' / 'fonts'
LOGO_PDF = Path(__file__).resolve().parent / 'static' / 'simulactores' / 'img' / 'logo-simulactores-pdf.png'

# R03: datos de la empresa para el encabezado de los documentos exportados
# (tomados de la carta de aprobación y del documento de Alcance).
# Se pueden cambiar sin tocar el código con SIMGEST_EMPRESA en settings.py.
EMPRESA_PREDETERMINADA = {
    'nombre': 'Simulactores',
    'razon_social': 'Escénica la Semilla S.A.',
    'correo': 'Simuladorescostarica@gmail.com',
    'telefono': '8323-9772 / 8642-0188',
    'sitio': 'simulactorescr.com',
}


def datos_empresa():
    from django.conf import settings

    datos = dict(EMPRESA_PREDETERMINADA)
    datos.update(getattr(settings, 'SIMGEST_EMPRESA', {}) or {})
    return datos


def lineas_empresa():
    """Líneas de contacto de la empresa para el encabezado (PDF y Excel)."""
    e = datos_empresa()
    return [
        f"{e['nombre']} · {e['razon_social']}",
        f"Tel. {e['telefono']} · {e['correo']} · {e['sitio']}",
    ]

COLOR_MARCA = '79242F'
NOTA_CALCULO = (
    'Cálculo: (horas de simulación + 1 h de preparación) × tarifa por hora de la modalidad, '
    'fijada al crear la solicitud. Una simulación está pagada cuando quedó incluida en un pago registrado.'
)

ENCABEZADOS_RESUMEN = [
    'Actor', 'Simulaciones', 'Horas de simulación', 'Horas de preparación', 'Horas pagables',
    'Monto', 'Pagado', 'Pendiente', 'Estado',
]
ENCABEZADOS = [
    'Actor', 'Solicitud', 'Fecha', 'Inicio', 'Fin', 'Modalidad', 'Escuela',
    'Horas de simulación', 'Preparación', 'Horas pagables', 'Tarifa por hora', 'Subtotal', 'Estado del pago',
]


def titulo_reporte(resultado):
    """M03: con un actor, el archivo es su estado de horas y pagos."""
    if resultado.get('actor'):
        return f"Horas y pagos de {resultado['actor'].usuario.nombre}"
    return 'Reporte de horas y pagos de actores'


def nombre_archivo(resultado, extension):
    from django.utils.text import slugify

    desde = resultado['desde']
    if resultado['tipo'] == 'semana':
        sufijo = f'semana_{desde:%Y-%m-%d}'
    elif resultado['tipo'] == 'trimestre':
        sufijo = f'{desde.year}-T{(desde.month - 1) // 3 + 1}'
    else:
        sufijo = f'{desde:%Y-%m}'
    if resultado.get('actor'):
        sufijo = f"{slugify(resultado['actor'].usuario.nombre) or 'actor'}_{sufijo}"
    return f'reporte_horas_pagos_{sufijo}.{extension}'


def filas_exportacion(resultado):
    """Una fila por simulación ejecutada, con el estado de pago de esa simulación."""
    filas = []
    for fila_actor in resultado['filas']:
        for item in fila_actor['detalle']:
            solicitud = item['solicitud']
            desglose = item['desglose']
            filas.append({
                'actor': fila_actor['actor'].usuario.nombre,
                'solicitud': solicitud.numero_solicitud,
                'fecha': solicitud.fecha_evento,
                'inicio': item['inicio'],
                'fin': item['fin'],
                'modalidad': solicitud.get_modalidad_display(),
                'escuela': solicitud.escuela.nombre if solicitud.escuela_id else '—',
                'horas': desglose['horas'],
                'preparacion': desglose['preparacion'],
                'horas_pago': desglose['horas_pago'],
                'tarifa': desglose['tarifa'],
                'monto': desglose['monto'],
                'estado': item['estado_pago'],
            })
    return filas


def filas_resumen(resultado):
    return [{
        'actor': f['actor'].usuario.nombre,
        'simulaciones': len(f['detalle']),
        'horas': f['horas'],
        'preparacion': f['horas_pago'] - f['horas'],
        'horas_pago': f['horas_pago'],
        'monto': f['monto'],
        'pagado': f['pagado'],
        'pendiente': f['pendiente'],
        'estado': f['estado_pago'],
    } for f in resultado['filas']]


def datos_encabezado(resultado):
    """Líneas de contexto que van arriba en los dos formatos."""
    lineas = []
    if resultado.get('numero_documento'):
        lineas.append(('N.º de documento', resultado['numero_documento']))
    lineas += [
        ('Período', f"{resultado['etiqueta']} ({resultado['desde']:%d/%m/%Y} al {resultado['hasta']:%d/%m/%Y})"),
        ('Actor', resultado['actor'].usuario.nombre if resultado.get('actor') else 'Todos'),
    ]
    if resultado.get('generado_el'):
        generado = resultado['generado_el']
        hora = f"{generado:%I:%M}".lstrip('0') + (' a. m.' if generado.hour < 12 else ' p. m.')
        lineas.append(('Generado', f"{generado:%d/%m/%Y} {hora} por {resultado.get('generado_por', '')}"))
    return lineas


def totales(resultado):
    return [
        ('Simulaciones ejecutadas', resultado['simulaciones']),
        ('Participaciones de actores', resultado['participaciones']),
        ('Horas de simulación', resultado['total_horas']),
        ('Horas de preparación', resultado['total_horas_pago'] - resultado['total_horas']),
        ('Horas pagables', resultado['total_horas_pago']),
        ('Total del período', resultado['total_monto']),
        ('Pagado', resultado['total_pagado']),
        ('Pendiente', resultado['total_pendiente']),
    ]


ENCABEZADOS_DIFERENCIAS = ['Actor', 'Período del pago', 'Calculado', 'Pagado', 'Diferencia', 'N.º de factura']


def filas_diferencias(resultado):
    return [{
        'actor': d['actor'].usuario.nombre,
        'periodo': d['periodo'] + (' (complementario)' if d['pago'].complementario else ''),
        'calculado': d['calculado'],
        'pagado': d['pagado'],
        'diferencia': d['diferencia'],
        'referencia': d['pago'].referencia or '—',
    } for d in resultado.get('diferencias', [])]


def _decimal(valor):
    return Decimal(str(valor))


# --- Excel -------------------------------------------------------------------

def generar_excel(resultado):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    COLONES = '"₡"#,##0.00'
    HORAS = '0.00'
    negrita = Font(bold=True)
    relleno_total = PatternFill('solid', fgColor='E6EEF2')
    borde = Border(top=Side(style='thin', color='999999'))

    def encabezados(hoja, fila, textos):
        for col, texto in enumerate(textos, start=1):
            celda = hoja.cell(row=fila, column=col, value=texto)
            celda.font = Font(bold=True, color='FFFFFF')
            celda.fill = PatternFill('solid', fgColor=COLOR_MARCA)
            celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        hoja.row_dimensions[fila].height = 30

    def anchos(hoja, valores):
        for col, ancho in enumerate(valores, start=1):
            hoja.column_dimensions[get_column_letter(col)].width = ancho

    def fila_total(hoja, fila, etiqueta, valores):
        hoja.cell(row=fila, column=1, value=etiqueta)
        for col, (valor, formato) in valores.items():
            hoja.cell(row=fila, column=col, value=float(valor)).number_format = formato
        for col in range(1, hoja.max_column + 1):
            celda = hoja.cell(row=fila, column=col)
            celda.font = negrita
            celda.fill = relleno_total
            celda.border = borde

    libro = Workbook()

    # Hoja 1: resumen del período y por actor
    hoja = libro.active
    hoja.title = 'Resumen'
    hoja['A1'] = titulo_reporte(resultado)
    hoja['A1'].font = Font(bold=True, size=14, color=COLOR_MARCA)
    fila = 2
    for linea in lineas_empresa():
        hoja.cell(row=fila, column=1, value=linea).font = Font(color='555555')
        fila += 1
    for etiqueta, valor in datos_encabezado(resultado):
        hoja.cell(row=fila, column=1, value=etiqueta).font = negrita
        hoja.cell(row=fila, column=2, value=valor)
        fila += 1
    hoja.cell(row=fila, column=1, value=NOTA_CALCULO).font = Font(italic=True, color='555555')
    fila += 2

    for etiqueta, valor in totales(resultado):
        hoja.cell(row=fila, column=1, value=etiqueta).font = negrita
        celda = hoja.cell(row=fila, column=2, value=float(valor) if isinstance(valor, Decimal) else valor)
        if 'Horas' in etiqueta:
            celda.number_format = HORAS
        elif isinstance(valor, Decimal):
            celda.number_format = COLONES
        fila += 1
    fila += 1

    encabezados(hoja, fila, ENCABEZADOS_RESUMEN)
    hoja.freeze_panes = None
    fila += 1
    for r in filas_resumen(resultado):
        valores = [r['actor'], r['simulaciones'], r['horas'], r['preparacion'], r['horas_pago'],
                   r['monto'], r['pagado'], r['pendiente'], r['estado']]
        for col, valor in enumerate(valores, start=1):
            celda = hoja.cell(row=fila, column=col, value=float(valor) if isinstance(valor, Decimal) else valor)
            celda.number_format = HORAS if col in (3, 4, 5) else COLONES if col in (6, 7, 8) else 'General'
        fila += 1
    fila_total(hoja, fila, 'Total', {
        2: (resultado['participaciones'], '0'),
        3: (resultado['total_horas'], HORAS),
        4: (resultado['total_horas_pago'] - resultado['total_horas'], HORAS),
        5: (resultado['total_horas_pago'], HORAS),
        6: (resultado['total_monto'], COLONES),
        7: (resultado['total_pagado'], COLONES),
        8: (resultado['total_pendiente'], COLONES),
    })
    if resultado.get('diferencias'):
        fila += 2
        hoja.cell(row=fila, column=1, value='Pagos registrados con un monto distinto al calculado').font = Font(
            bold=True, color=COLOR_MARCA)
        fila += 1
        encabezados(hoja, fila, ENCABEZADOS_DIFERENCIAS)
        fila += 1
        for r in filas_diferencias(resultado):
            valores = [r['actor'], r['periodo'], r['calculado'], r['pagado'], r['diferencia'], r['referencia']]
            for col, valor in enumerate(valores, start=1):
                celda = hoja.cell(row=fila, column=col, value=float(valor) if isinstance(valor, Decimal) else valor)
                if col in (3, 4, 5):
                    celda.number_format = COLONES
            fila += 1
    anchos(hoja, [30, 26, 14, 14, 14, 16, 16, 16, 12])

    # Hoja 2: una fila por simulación, con subtotal por actor
    hoja = libro.create_sheet('Detalle')
    encabezados(hoja, 1, ENCABEZADOS)
    hoja.freeze_panes = 'A2'
    fila = 2
    for fila_actor in resultado['filas']:
        nombre = fila_actor['actor'].usuario.nombre
        for r in (x for x in filas_exportacion(resultado) if x['actor'] == nombre):
            valores = [r['actor'], r['solicitud'], r['fecha'], r['inicio'], r['fin'], r['modalidad'],
                       r['escuela'], r['horas'], r['preparacion'], r['horas_pago'], r['tarifa'],
                       r['monto'], r['estado']]
            for col, valor in enumerate(valores, start=1):
                celda = hoja.cell(row=fila, column=col, value=float(valor) if isinstance(valor, Decimal) else valor)
                if col == 3:
                    celda.number_format = 'DD/MM/YYYY'
                elif col in (4, 5):
                    celda.number_format = 'HH:MM'
                elif col in (8, 9, 10):
                    celda.number_format = HORAS
                elif col in (11, 12):
                    celda.number_format = COLONES
            fila += 1
        fila_total(hoja, fila, f'Subtotal {nombre}', {
            8: (fila_actor['horas'], HORAS),
            9: (fila_actor['horas_pago'] - fila_actor['horas'], HORAS),
            10: (fila_actor['horas_pago'], HORAS),
            12: (fila_actor['monto'], COLONES),
        })
        fila += 1
    fila_total(hoja, fila, 'Total', {
        8: (resultado['total_horas'], HORAS),
        9: (resultado['total_horas_pago'] - resultado['total_horas'], HORAS),
        10: (resultado['total_horas_pago'], HORAS),
        12: (resultado['total_monto'], COLONES),
    })
    anchos(hoja, [28, 14, 12, 8, 8, 12, 24, 12, 12, 12, 14, 14, 14])

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


# --- PDF ---------------------------------------------------------------------

def _fuentes_pdf():
    """Registra DejaVu Sans, que sí trae el símbolo ₡ (Helvetica no lo tiene).

    Devuelve (normal, negrita). Si las fuentes no están, usa Helvetica.
    """
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if 'SimGest' in pdfmetrics.getRegisteredFontNames():
        return 'SimGest', 'SimGest-Negrita'
    try:
        pdfmetrics.registerFont(TTFont('SimGest', str(CARPETA_FUENTES / 'DejaVuSans.ttf')))
        pdfmetrics.registerFont(TTFont('SimGest-Negrita', str(CARPETA_FUENTES / 'DejaVuSans-Bold.ttf')))
    except Exception:
        return 'Helvetica', 'Helvetica-Bold'
    addMapping('SimGest', 0, 0, 'SimGest')
    addMapping('SimGest', 1, 0, 'SimGest-Negrita')
    addMapping('SimGest', 0, 1, 'SimGest')
    addMapping('SimGest', 1, 1, 'SimGest-Negrita')
    return 'SimGest', 'SimGest-Negrita'


def _encabezado_pdf(resultado, fuente, fuente_negrita, marca):
    """R03: logo, datos de la empresa y número de documento."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, Table, TableStyle

    e = datos_empresa()
    nombre = ParagraphStyle('emp-nombre', fontName=fuente_negrita, fontSize=13, leading=16, textColor=marca)
    texto = ParagraphStyle('emp-texto', fontName=fuente, fontSize=8.5, leading=11, textColor=colors.HexColor('#444444'))
    caja_eti = ParagraphStyle('doc-eti', fontName=fuente, fontSize=7.5, leading=9, textColor=colors.white)
    caja_num = ParagraphStyle('doc-num', fontName=fuente_negrita, fontSize=11, leading=13, textColor=colors.white)

    logo = Image(str(LOGO_PDF), width=1.35 * cm, height=1.88 * cm) if LOGO_PDF.exists() else ''
    empresa = [
        Paragraph(e['nombre'], nombre),
        Paragraph(e['razon_social'], texto),
        Paragraph(f"Tel. {e['telefono']} · {e['correo']}", texto),
        Paragraph(e['sitio'], texto),
    ]
    numero = resultado.get('numero_documento') or 'Sin número'
    caja = [Paragraph('Documento', caja_eti), Paragraph(numero, caja_num)]
    if resultado.get('generado_el'):
        caja.append(Paragraph(f"Emitido el {resultado['generado_el']:%d/%m/%Y}", caja_eti))

    tabla = Table([[logo, empresa, caja]], colWidths=[1.9 * cm, None, 5.4 * cm])
    tabla.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BACKGROUND', (2, 0), (2, 0), marca),
        ('LEFTPADDING', (2, 0), (2, 0), 10),
        ('TOPPADDING', (2, 0), (2, 0), 6),
        ('BOTTOMPADDING', (2, 0), (2, 0), 6),
        ('LINEBELOW', (0, 0), (1, 0), 1.2, marca),
    ]))
    return tabla


def generar_pdf(resultado):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    fuente, fuente_negrita = _fuentes_pdf()

    def colones(valor):
        # D-6: mismo formato que las pantallas («₡123.500,00»).
        if fuente == 'Helvetica':
            return formato_colones(valor, simbolo='CRC ')
        return formato_colones(valor)

    def horas(valor):
        # Mismo separador decimal que las pantallas («1,50»).
        return f"{_decimal(valor):.2f}".replace('.', ',')

    estilos = getSampleStyleSheet()
    for estilo in estilos.byName.values():
        if hasattr(estilo, 'fontName'):
            estilo.fontName = fuente_negrita if 'Bold' in estilo.fontName else fuente
    marca = colors.HexColor(f'#{COLOR_MARCA}')
    celda = ParagraphStyle('celda', parent=estilos['Normal'], fontSize=8, leading=9.5)
    nota = ParagraphStyle('nota', parent=estilos['Normal'], fontSize=8, textColor=colors.HexColor('#555555'))
    subtitulo = ParagraphStyle('subtitulo', parent=estilos['Heading3'], textColor=marca, spaceBefore=10)

    def estilo_tabla(con_total=True, filas_subtotal=()):
        reglas = [
            ('BACKGROUND', (0, 0), (-1, 0), marca),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, -1), fuente),
            ('FONTNAME', (0, 0), (-1, 0), fuente_negrita),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.3, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F3F6F8')]),
        ]
        for i in filas_subtotal:
            reglas += [('BACKGROUND', (0, i), (-1, i), colors.HexColor('#E6EEF2')),
                       ('FONTNAME', (0, i), (-1, i), fuente_negrita)]
        if con_total:
            reglas += [('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#D5E1E8')),
                       ('FONTNAME', (0, -1), (-1, -1), fuente_negrita)]
        return TableStyle(reglas)

    salida = BytesIO()
    doc = SimpleDocTemplate(
        salida, pagesize=landscape(A4),
        leftMargin=1.2 * cm, rightMargin=1.2 * cm, topMargin=1.2 * cm, bottomMargin=1.2 * cm,
        title=nombre_archivo(resultado, 'pdf'),
    )

    elementos = [_encabezado_pdf(resultado, fuente, fuente_negrita, marca), Spacer(1, 0.35 * cm),
                 Paragraph(titulo_reporte(resultado), estilos['Title'])]
    for etiqueta, valor in datos_encabezado(resultado):
        if etiqueta == 'N.º de documento':
            continue  # ya va en el recuadro del encabezado
        elementos.append(Paragraph(f'<b>{etiqueta}:</b> {valor}', estilos['Normal']))
    elementos += [Spacer(1, 0.15 * cm), Paragraph(NOTA_CALCULO, nota)]

    # Totales del período
    elementos.append(Paragraph('Resumen del período', subtitulo))
    datos = [[], []]
    for etiqueta, valor in totales(resultado):
        datos[0].append(Paragraph(f'<b>{etiqueta}</b>', celda))
        if isinstance(valor, Decimal):
            datos[1].append(horas(valor) if 'Horas' in etiqueta else colones(valor))
        else:
            datos[1].append(str(valor))
    tabla = Table(datos, colWidths=[3.4 * cm] * 8)
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F3F6F8')),
        ('GRID', (0, 0), (-1, -1), 0.3, colors.grey),
        ('FONTNAME', (0, 0), (-1, -1), fuente),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 1), (-1, 1), 'CENTER'),
    ]))
    elementos.append(tabla)

    # Resumen por actor
    elementos.append(Paragraph('Resumen por actor', subtitulo))
    datos = [[Paragraph(f'<font color="white"><b>{t}</b></font>', celda) for t in ENCABEZADOS_RESUMEN]]
    for r in filas_resumen(resultado):
        datos.append([Paragraph(r['actor'], celda), r['simulaciones'], horas(r['horas']), horas(r['preparacion']),
                      horas(r['horas_pago']), colones(r['monto']), colones(r['pagado']),
                      colones(r['pendiente']), r['estado']])
    datos.append(['Total', resultado['participaciones'], horas(resultado['total_horas']),
                  horas(resultado['total_horas_pago'] - resultado['total_horas']),
                  horas(resultado['total_horas_pago']), colones(resultado['total_monto']),
                  colones(resultado['total_pagado']), colones(resultado['total_pendiente']), ''])
    tabla = Table(datos, repeatRows=1, colWidths=[
        5.6 * cm, 2.6 * cm, 2.4 * cm, 2.4 * cm, 2.4 * cm, 3.2 * cm, 3.2 * cm, 3.2 * cm, 2.2 * cm])
    estilo = estilo_tabla()
    estilo.add('ALIGN', (1, 1), (7, -1), 'RIGHT')
    tabla.setStyle(estilo)
    elementos.append(tabla)

    if resultado.get('diferencias'):
        elementos.append(Paragraph('Pagos registrados con un monto distinto al calculado', subtitulo))
        datos = [[Paragraph(f'<font color="white"><b>{t}</b></font>', celda) for t in ENCABEZADOS_DIFERENCIAS]]
        for r in filas_diferencias(resultado):
            datos.append([Paragraph(r['actor'], celda), r['periodo'], colones(r['calculado']),
                          colones(r['pagado']), colones(r['diferencia']), r['referencia']])
        tabla = Table(datos, repeatRows=1, colWidths=[6 * cm, 4 * cm, 3.4 * cm, 3.4 * cm, 3.4 * cm, 4 * cm])
        estilo = estilo_tabla(con_total=False)
        estilo.add('ALIGN', (2, 1), (4, -1), 'RIGHT')
        tabla.setStyle(estilo)
        elementos.append(tabla)

    # Detalle por simulación, agrupado por actor
    elementos.append(Paragraph('Detalle por simulación', subtitulo))
    encabezados = ['Actor', 'Solicitud', 'Fecha', 'Horario', 'Modalidad', 'Escuela', 'Horas sim.',
                   'Prep.', 'Horas pag.', 'Tarifa/h', 'Subtotal', 'Estado']
    datos = [[Paragraph(f'<font color="white"><b>{t}</b></font>', celda) for t in encabezados]]
    subtotales = []
    todas = filas_exportacion(resultado)
    for fila_actor in resultado['filas']:
        nombre = fila_actor['actor'].usuario.nombre
        for r in (x for x in todas if x['actor'] == nombre):
            datos.append([
                Paragraph(r['actor'], celda), r['solicitud'], r['fecha'].strftime('%d/%m/%Y'),
                f"{r['inicio']:%H:%M} - {r['fin']:%H:%M}", r['modalidad'], Paragraph(r['escuela'], celda),
                horas(r['horas']), horas(r['preparacion']), horas(r['horas_pago']),
                colones(r['tarifa']), colones(r['monto']), r['estado'],
            ])
        datos.append([Paragraph(f'<b>Subtotal {nombre}</b>', celda), '', '', '', '', '',
                      horas(fila_actor['horas']), horas(fila_actor['horas_pago'] - fila_actor['horas']),
                      horas(fila_actor['horas_pago']), '', colones(fila_actor['monto']), fila_actor['estado_pago']])
        subtotales.append(len(datos) - 1)
    datos.append(['Total', '', '', '', '', '', horas(resultado['total_horas']),
                  horas(resultado['total_horas_pago'] - resultado['total_horas']),
                  horas(resultado['total_horas_pago']), '', colones(resultado['total_monto']), ''])
    tabla = Table(datos, repeatRows=1, colWidths=[
        4.2 * cm, 2.6 * cm, 1.9 * cm, 2.2 * cm, 2.2 * cm, 2.8 * cm, 1.6 * cm, 1.3 * cm, 1.6 * cm,
        2.4 * cm, 2.6 * cm, 1.9 * cm])
    estilo = estilo_tabla(filas_subtotal=subtotales)
    estilo.add('ALIGN', (6, 1), (10, -1), 'RIGHT')
    tabla.setStyle(estilo)
    elementos.append(tabla)

    def pie(lienzo, documento):
        lienzo.saveState()
        lienzo.setFont(fuente, 7.5)
        lienzo.setFillColor(colors.grey)
        numero = resultado.get('numero_documento')
        pie_texto = f"{datos_empresa()['nombre']} · {resultado['etiqueta']}" + (f' · {numero}' if numero else '')
        lienzo.drawString(1.2 * cm, 0.7 * cm, pie_texto)
        lienzo.drawRightString(landscape(A4)[0] - 1.2 * cm, 0.7 * cm, f'Página {documento.page}')
        lienzo.restoreState()

    doc.build(elementos, onFirstPage=pie, onLaterPages=pie)
    return salida.getvalue()
