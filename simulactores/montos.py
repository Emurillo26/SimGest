"""D-6 / P2-4: un solo formato de montos en todo el sistema.

₡123.500,00 → punto para los miles y coma para los decimales.
Lo usan las plantillas (filtro |colones), los avisos de pagos y el PDF.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

SIMBOLO = '₡'
DOS_DECIMALES = Decimal('0.01')


def formato_colones(valor, simbolo=SIMBOLO):
    """Devuelve el monto como «₡123.500,00». Sin valor devuelve «—»."""
    if valor is None or valor == '':
        return '—'
    try:
        numero = Decimal(str(valor)).quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return str(valor)
    signo = '-' if numero < 0 else ''
    entero, decimales = f'{abs(numero):,.2f}'.split('.')
    return f'{signo}{simbolo}{entero.replace(",", ".")},{decimales}'
