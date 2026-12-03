import django.db.models.deletion
from django.db import migrations, models

ESCUELAS = [
    'Medicina', 'Enfermería', 'Odontología', 'Farmacia', 'Nutrición',
    'Fisioterapia', 'Psicología', 'Otra',
]


def crear_escuelas(apps, schema_editor):
    Escuela = apps.get_model('simulactores', 'Escuela')
    for nombre in ESCUELAS:
        Escuela.objects.get_or_create(nombre=nombre)


class Migration(migrations.Migration):

    dependencies = [
        ('simulactores', '0012_rol_contador'),
    ]

    operations = [
        migrations.CreateModel(
            name='Escuela',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=120, unique=True)),
                ('activa', models.BooleanField(default=True)),
            ],
            options={'db_table': 'escuela', 'ordering': ['nombre']},
        ),
        migrations.AddField(
            model_name='solicitud',
            name='escuela',
            field=models.ForeignKey(blank=True, db_column='id_escuela', null=True, on_delete=django.db.models.deletion.PROTECT, related_name='solicitudes', to='simulactores.escuela'),
        ),
        migrations.CreateModel(
            name='SolicitudDocumento',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('archivo', models.FileField(upload_to='solicitudes/%Y/%m/')),
                ('nombre_original', models.CharField(max_length=255)),
                ('subido', models.DateTimeField(auto_now_add=True)),
                ('solicitud', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='documentos', to='simulactores.solicitud')),
            ],
            options={'db_table': 'solicitud_documento', 'ordering': ['id']},
        ),
        migrations.RunPython(crear_escuelas, migrations.RunPython.noop),
    ]