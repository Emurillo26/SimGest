"""Arreglo de datos, una sola vez.

Antes, al marcar una solicitud como «Completada», las participaciones confirmadas
se quedaban en «Confirmada» y sus horas no se contaban ni se podían pagar.
Aquí pasan a «Ejecutada» con el horario agendado, igual que hace ahora el sistema.
"""
from django.db import migrations


def ejecutar_confirmadas(apps, schema_editor):
    Asignacion = apps.get_model('simulactores', 'Asignacion')
    pendientes = Asignacion.objects.filter(
        estado='Confirmada', solicitud__estado='Completada'
    ).select_related('solicitud')
    for asignacion in pendientes:
        asignacion.estado = 'Ejecutada'
        asignacion.hora_inicio_real = asignacion.hora_inicio_real or asignacion.solicitud.hora_inicio
        asignacion.hora_fin_real = asignacion.hora_fin_real or asignacion.solicitud.hora_fin
        asignacion.save(update_fields=['estado', 'hora_inicio_real', 'hora_fin_real'])


class Migration(migrations.Migration):

    dependencies = [
        ('simulactores', '0020_solicitud_de_cambio_de_actor'),
    ]

    operations = [
        migrations.RunPython(ejecutar_confirmadas, migrations.RunPython.noop),
    ]
