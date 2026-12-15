"""
P1-1: escenarios y categorías de demostración con sentido, para reemplazar
los datos basura de producción («Prueba 1», «XXX»).

Uso:
    python manage.py cargar_escenarios_demo                    # crea o actualiza los 4 escenarios
    python manage.py cargar_escenarios_demo --archivar-prueba  # además archiva los escenarios de prueba

No borra nada: los escenarios de prueba quedan «Archivado» (C-3: no se borra, se inactiva).
Las categorías de prueba que ya no usa ningún escenario se listan para revisarlas a mano.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from simulactores.models import Categoria, Escenario, TipoSimulacion

CATEGORIAS = [
    'Medicina General', 'Emergencias', 'Enfermería', 'Pediatría',
    'Comunicación clínica', 'Salud Mental',
]

ESCENARIOS = [
    {
        'nombre': 'Dolor torácico en el servicio de emergencias',
        'tipo': TipoSimulacion.ECOE,
        'categorias': ['Medicina General', 'Emergencias'],
        'descripcion': (
            'Paciente de 58 años que llega a emergencias con dolor en el pecho de una hora de evolución. '
            'La estación evalúa la entrevista clínica dirigida, la identificación de señales de alarma, '
            'la explicación de los siguientes pasos al paciente y el trato durante una situación de urgencia.'
        ),
        'guion': (
            'Personaje: Carlos, 58 años, chofer de autobús, casado, dos hijos.\n'
            'Motivo: «Me empezó un dolor aquí en el pecho, como si me apretaran, desde hace como una hora».\n'
            'Solo si le preguntan: el dolor se va hacia el brazo izquierdo, está sudando y tiene náuseas; '
            'fuma desde joven y le dijeron que tenía la presión alta, pero dejó las pastillas.\n'
            'Actitud: preocupado, se toca el pecho y pregunta varias veces si es un infarto. '
            'Se calma si el estudiante le explica con claridad lo que van a hacer.'
        ),
    },
    {
        'nombre': 'Comunicación de malas noticias: resultado de biopsia',
        'tipo': TipoSimulacion.COMUNICACION_SPIKES,
        'categorias': ['Comunicación clínica', 'Medicina General'],
        'descripcion': (
            'Una paciente regresa a consulta por el resultado de una biopsia de mama que confirma un tumor maligno. '
            'Se evalúa la aplicación del protocolo SPIKES: preparar el entorno, explorar lo que la paciente sabe, '
            'dar la noticia con lenguaje claro, acompañar la reacción emocional y acordar un plan.'
        ),
        'guion': (
            'Personaje: Marta, 45 años, maestra de escuela, viene sola a la cita.\n'
            'Al inicio: conversadora y optimista, cree que «seguro no es nada».\n'
            'Al recibir la noticia: se queda en silencio unos segundos, luego llora y pregunta '
            '«¿Me voy a morir?» y «¿Cómo se lo digo a mis hijos?».\n'
            'Si el estudiante usa términos técnicos sin explicarlos, se muestra confundida y lo dice. '
            'Si el estudiante valida sus emociones y le ofrece un siguiente paso concreto, acepta seguir conversando.'
        ),
    },
    {
        'nombre': 'Madre angustiada con lactante con fiebre',
        'tipo': TipoSimulacion.MANEJO_CRISIS,
        'categorias': ['Pediatría', 'Enfermería', 'Emergencias'],
        'descripcion': (
            'Una madre llega al servicio de urgencias pediátricas con su bebé de 8 meses que tiene fiebre desde la noche anterior. '
            'El ejercicio se centra en el triaje, la toma de la historia con una acompañante muy ansiosa '
            'y la contención emocional mientras se organiza la atención.'
        ),
        'guion': (
            'Personaje: Daniela, 24 años, primera hija, vive con su mamá.\n'
            'Actitud: muy nerviosa, habla rápido, interrumpe y exige que atiendan a la bebé de inmediato.\n'
            'Datos si los preguntan bien: la bebé come menos, está más dormida de lo normal y le dio '
            'acetaminofén en la madrugada sin saber bien la cantidad.\n'
            'Sube el tono si la hacen esperar sin explicación; baja la ansiedad si el personal se presenta, '
            'le explica qué van a revisar y le da una tarea (por ejemplo, sostener a la bebé).'
        ),
    },
    {
        'nombre': 'Crisis de ansiedad en la consulta de atención primaria',
        'tipo': TipoSimulacion.ECOE,
        'categorias': ['Salud Mental', 'Comunicación clínica'],
        'descripcion': (
            'Un estudiante universitario consulta por palpitaciones y sensación de ahogo antes de sus exámenes finales. '
            'Se evalúa la escucha activa, descartar causas físicas con preguntas adecuadas, explicar qué es una crisis '
            'de ansiedad sin minimizarla y orientar hacia el apoyo psicológico disponible.'
        ),
        'guion': (
            'Personaje: Sebastián, 21 años, estudiante de ingeniería, trabaja medio tiempo.\n'
            'Motivo: «Siento que el corazón se me va a salir y que no puedo respirar».\n'
            'Durante la consulta: respira rápido al inicio y se va calmando si el estudiante lo guía con calma.\n'
            'Si le preguntan: duerme poco, toma mucho café y le da vergüenza decir que está estresado.\n'
            'Reacciona mal a frases como «eso son nervios nada más»; responde bien cuando lo escuchan sin juzgarlo.'
        ),
    },
]


def _es_de_prueba(texto):
    texto = (texto or '').strip().lower()
    return texto.startswith('prueba') or texto in {'xxx', 'xx', 'x', 'test', 'asd', 'asdf'}


class Command(BaseCommand):
    help = 'P1-1: crea escenarios y categorías de demostración reales; opcionalmente archiva los de prueba.'

    def add_arguments(self, parser):
        parser.add_argument('--archivar-prueba', action='store_true',
                            help='Archiva los escenarios cuyo nombre o descripción es de prueba («Prueba…», «XXX»).')

    @transaction.atomic
    def handle(self, *args, **opciones):
        categorias = {nombre: Categoria.objects.get_or_create(nombre=nombre)[0] for nombre in CATEGORIAS}

        creados = actualizados = 0
        for datos in ESCENARIOS:
            escenario, nuevo = Escenario.objects.update_or_create(
                nombre=datos['nombre'],
                defaults={
                    'tipo': datos['tipo'], 'descripcion': datos['descripcion'],
                    'guion': datos['guion'], 'estado': Escenario.Estado.ACTIVO,
                },
            )
            escenario.categorias.set([categorias[c] for c in datos['categorias']])
            creados += nuevo
            actualizados += not nuevo
        self.stdout.write(self.style.SUCCESS(
            f'Escenarios de demostración: {creados} creados, {actualizados} actualizados.'))

        if opciones['archivar_prueba']:
            sospechosos = Escenario.objects.filter(
                Q(nombre__istartswith='prueba') | Q(descripcion__iexact='xxx')
                | Q(categorias__nombre__istartswith='prueba')
            ).exclude(estado=Escenario.Estado.ARCHIVADO).distinct()
            sospechosos = [e for e in sospechosos
                           if _es_de_prueba(e.nombre) or _es_de_prueba(e.descripcion)
                           or e.categorias.filter(nombre__istartswith='prueba').exists()]
            for escenario in sospechosos:
                escenario.estado = Escenario.Estado.ARCHIVADO
                escenario.save(update_fields=['estado'])
                self.stdout.write(f'  Archivado: {escenario.nombre}')
            self.stdout.write(self.style.SUCCESS(f'Escenarios de prueba archivados: {len(sospechosos)}.'))

        sin_uso = [c.nombre for c in Categoria.objects.filter(nombre__istartswith='prueba')
                   if not c.escenarios.filter(estado=Escenario.Estado.ACTIVO).exists()]
        if sin_uso:
            self.stdout.write(self.style.WARNING(
                'Categorías de prueba sin escenarios activos (revisar y renombrar o quitar a mano): '
                + ', '.join(sin_uso)))
