"""Identificador público (uuid) para no exponer los ids consecutivos en URLs ni formularios.

Se hace en tres pasos para que funcione con filas existentes: agregar el campo sin
restricción, llenar un uuid distinto por fila y, al final, volverlo único y obligatorio.
"""
import uuid

from django.db import migrations, models

MODELOS = ['actor', 'disponibilidad', 'escenario', 'asignacion', 'pago', 'notificacion']


def llenar_uuid(apps, schema_editor):
    for nombre in MODELOS:
        Modelo = apps.get_model('simulactores', nombre)
        for pk in Modelo.objects.values_list('pk', flat=True):
            Modelo.objects.filter(pk=pk).update(uuid=uuid.uuid4())


class Migration(migrations.Migration):

    dependencies = [
        ('simulactores', '0014_solicitud_estado_vencida'),
    ]

    operations = (
        [migrations.AddField(model_name=m, name='uuid', field=models.UUIDField(null=True, editable=False))
         for m in MODELOS]
        + [migrations.RunPython(llenar_uuid, migrations.RunPython.noop)]
        + [migrations.AlterField(
            model_name=m, name='uuid',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True))
           for m in MODELOS]
    )
