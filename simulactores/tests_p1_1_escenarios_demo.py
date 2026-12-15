"""
P1-1: comando cargar_escenarios_demo (escenarios y categorías reales; archiva los de prueba).

Cómo correrlas:  python manage.py test simulactores.tests_p1_1_escenarios_demo
"""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from .models import Categoria, Escenario


class P11EscenariosDemoTests(TestCase):

    def correr(self, *args):
        salida = StringIO()
        call_command('cargar_escenarios_demo', *args, stdout=salida)
        return salida.getvalue()

    def test_crea_cuatro_escenarios_con_categorias_y_sin_textos_de_prueba(self):
        self.correr()
        escenarios = Escenario.objects.filter(estado='Activo')
        self.assertEqual(escenarios.count(), 4)
        for e in escenarios:
            self.assertTrue(e.categorias.exists())
            self.assertGreater(len(e.descripcion), 80)
            self.assertGreater(len(e.guion), 80)
            for texto in (e.nombre, e.descripcion, e.guion):
                self.assertNotIn('Prueba', texto)
                self.assertNotIn('XXX', texto)

    def test_correrlo_dos_veces_no_duplica(self):
        self.correr()
        self.correr()
        self.assertEqual(Escenario.objects.count(), 4)
        self.assertEqual(Categoria.objects.filter(nombre='Pediatría').count(), 1)

    def test_archiva_los_de_prueba_sin_borrarlos(self):
        cat = Categoria.objects.create(nombre='Prueba 1')
        basura = Escenario.objects.create(nombre='Prueba 1', descripcion='XXX', tipo='Otro')
        basura.categorias.add(cat)
        real = Escenario.objects.create(nombre='Paciente con asma', descripcion='Caso real', tipo='Otro')
        salida = self.correr('--archivar-prueba')
        basura.refresh_from_db()
        real.refresh_from_db()
        self.assertEqual(basura.estado, 'Archivado')
        self.assertEqual(real.estado, 'Activo')
        self.assertTrue(Escenario.objects.filter(pk=basura.pk).exists())
        self.assertIn('Prueba 1', salida)

    def test_sin_la_opcion_no_archiva_nada(self):
        basura = Escenario.objects.create(nombre='Prueba 2', descripcion='XXX', tipo='Otro')
        self.correr()
        basura.refresh_from_db()
        self.assertEqual(basura.estado, 'Activo')
