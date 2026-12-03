"""HU-45: exportación del reporte mensual de horas y pagos a Excel o PDF.

Este módulo no toca la base de datos por su cuenta: recibe el resultado de
pagos_service.reporte_mensual(mes, anio) y arma las filas y los archivos.
"""
from decimal import Decimal
from io import BytesIO

from . import pagos_service as servicio

MESES = [
    'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto',
    'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
]

ENCABEZADOS = ['Actor', 'Fecha', 'Horas', 'Tarifa por hora', 'Monto', 'Estado del pago']
COLOR_MARCA = '79242F'


def nombre_mes(mes):
    return MESES[int(mes) - 1]


def nombre_archivo(resultado, extension):
    return f"reporte_horas_pagos_{resultado['anio']}-{int(resultado['mes']):02d}.{extension}"


def estado_pago(actor, mes, anio):
    """Estado del pago del actor en el período: Pendiente si aún no hay pago."""
    pago = servicio.pago_del_periodo(actor, mes, anio)
    if pago is None:
        return 'Pendiente'
    return pago.get_estado_display()


def filas_exportacion(resultado):
    """Una fila por simulación ejecutada, con el estado de pago de su actor."""
    mes, anio = resultado['mes'], resultado['anio']
    filas = []
    for fila_actor in resultado['filas']:
        actor = fila_actor['actor']
        estado = estado_pago(actor, mes, anio)
        for item in fila_actor['detalle']:
            asignacion = item['asignacion']
            filas.append({
                'actor': actor.usuario.nombre,
                'fecha': asignacion.solicitud.fecha_evento,
                'horas': item['horas'],
                'tarifa': item['desglose']['tarifa'],
                'monto': item['monto'],
                'estado': estado,
            })
    return filas


def _decimal(valor):
    return Decimal(str(valor))


def generar_excel(resultado, filas):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    libro = Workbook()
    hoja = libro.active
    hoja.title = 'Reporte mensual'

    titulo = f"Reporte mensual de horas y pagos - {nombre_mes(resultado['mes'])} {resultado['anio']}"
    hoja['A1'] = titulo
    hoja['A1'].font = Font(bold=True, size=14, color=COLOR_MARCA)

    for col, texto in enumerate(ENCABEZADOS, start=1):
        celda = hoja.cell(row=3, column=col, value=texto)
        celda.font = Font(bold=True, color='FFFFFF')
        celda.fill = PatternFill('solid', fgColor=COLOR_MARCA)
        celda.alignment = Alignment(horizontal='center')

    fila_excel = 4
    for fila in filas:
        hoja.cell(row=fila_excel, column=1, value=fila['actor'])
        hoja.cell(row=fila_excel, column=2, value=fila['fecha']).number_format = 'DD/MM/YYYY'
        hoja.cell(row=fila_excel, column=3, value=float(fila['horas'])).number_format = '0.00'
        hoja.cell(row=fila_excel, column=4, value=float(fila['tarifa'])).number_format = '"₡"#,##0.00'
        hoja.cell(row=fila_excel, column=5, value=float(fila['monto'])).number_format = '"₡"#,##0.00'
        hoja.cell(row=fila_excel, column=6, value=fila['estado'])
        fila_excel += 1

    hoja.cell(row=fila_excel, column=1, value='Total').font = Font(bold=True)
    total_horas = hoja.cell(row=fila_excel, column=3, value=float(resultado['total_horas']))
    total_horas.number_format = '0.00'
    total_horas.font = Font(bold=True)
    total_monto = hoja.cell(row=fila_excel, column=5, value=float(resultado['total_monto']))
    total_monto.number_format = '"₡"#,##0.00'
    total_monto.font = Font(bold=True)

    for col, ancho in enumerate([30, 14, 10, 18, 18, 18], start=1):
        hoja.column_dimensions[get_column_letter(col)].width = ancho

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def generar_pdf(resultado, filas):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def colones(valor):
        # Helvetica no trae el símbolo ₡, por eso el PDF usa el código CRC.
        return f"CRC {_decimal(valor):,.2f}"

    salida = BytesIO()
    doc = SimpleDocTemplate(
        salida, pagesize=landscape(A4),
        leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
        title=nombre_archivo(resultado, 'pdf'),
    )
    estilos = getSampleStyleSheet()
    marca = colors.HexColor(f'#{COLOR_MARCA}')

    elementos = [
        Paragraph(
            f"Reporte mensual de horas y pagos - {nombre_mes(resultado['mes'])} {resultado['anio']}",
            estilos['Title'],
        ),
        Spacer(1, 0.4 * cm),
    ]

    datos = [ENCABEZADOS]
    for fila in filas:
        datos.append([
            fila['actor'],
            fila['fecha'].strftime('%d/%m/%Y'),
            f"{_decimal(fila['horas']):.2f}",
            colones(fila['tarifa']),
            colones(fila['monto']),
            fila['estado'],
        ])
    datos.append([
        'Total', '', f"{_decimal(resultado['total_horas']):.2f}", '',
        colones(resultado['total_monto']), '',
    ])

    tabla = Table(datos, repeatRows=1, colWidths=[7 * cm, 3 * cm, 2.5 * cm, 4 * cm, 4.5 * cm, 4 * cm])
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), marca),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (2, 0), (4, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, colors.HexColor('#F3F6F8')]),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#E6EEF2')),
    ]))
    elementos.append(tabla)
    doc.build(elementos)
    return salida.getvalue()
