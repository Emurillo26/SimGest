"""Carga los datos de la demo (video y revisión) al correr «migrate», SOLO si el .env lo pide.

Por defecto no hace nada, para que `migrate` en una base real (o en las pruebas) no la llene de datos
falsos. Para cargar los datos de la demo en el servidor:

    1. En el .env agregar:   SIMGEST_CARGAR_DEMO=True
    2. Correr:               sudo bash deploy/actualizar.sh      (o python manage.py migrate)
    3. Volver a poner:       SIMGEST_CARGAR_DEMO=False

Una migración corre una sola vez por base. Para volver a cargar o refrescar las fechas después, use
python manage.py cargar_datos_demo --reset   o   python manage.py resetear_aplicacion --modo demo
"""
import io

from decouple import config
from django.core.management import call_command
from django.db import migrations


def cargar_demo(apps, schema_editor):
    if not config('SIMGEST_CARGAR_DEMO', default=False, cast=bool):
        return
    call_command('cargar_datos_demo', stdout=io.StringIO())


class Migration(migrations.Migration):

    dependencies = [
        ('simulactores', '0021_ejecutar_participaciones_de_completadas'),
    ]

    operations = [
        migrations.RunPython(cargar_demo, migrations.RunPython.noop),
    ]
