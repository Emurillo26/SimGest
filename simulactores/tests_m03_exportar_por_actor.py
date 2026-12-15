"""
M03: exportación del reporte actor por actor (PDF y Excel).

Cómo correrlas:  python manage.py test simulactores.tests_m03_exportar_por_actor
"""
from io import BytesIO

from django.urls import reverse

from .tests_exportacion_reporte import ExportacionReporteTests


class M03ExportarPorActorTests(ExportacionReporteTests):

    def test_cada_fila_del_reporte_tiene_su_exportacion(self):
        r = self.client.get(reverse('simulactores:reporte_mensual_actores'), {'mes': 11, 'anio': 2026})
        for actor in (self.actor, self.otro):
            self.assertContains(r, f'actor={actor.uuid}&amp;formato=pdf')
            self.assertContains(r, f'actor={actor.uuid}&amp;formato=excel')

    def test_detalle_de_horas_del_actor_tiene_botones_de_exportar(self):
        r = self.client.get(reverse('simulactores:detalle_horas_actor', args=[self.actor.uuid]),
                            {'mes': 11, 'anio': 2026})
        self.assertContains(r, 'Exportar PDF')
        self.assertContains(r, f'actor={self.actor.uuid}&amp;formato=excel')

    def test_pdf_de_un_actor_lleva_su_nombre_en_el_archivo(self):
        r = self.exportar('pdf', actor=self.actor.uuid)
        self.assertEqual(r.status_code, 200)
        self.assertIn('reporte_horas_pagos_actor-pago_2026-11.pdf', r['Content-Disposition'])

    def test_excel_de_un_actor_trae_solo_sus_datos(self):
        from openpyxl import load_workbook
        r = self.exportar('excel', actor=self.actor.uuid)
        self.assertIn('reporte_horas_pagos_actor-pago_2026-11.xlsx', r['Content-Disposition'])
        libro = load_workbook(BytesIO(r.content))
        texto = ' '.join(str(c.value) for hoja in libro for fila in hoja.iter_rows() for c in fila if c.value)
        self.assertIn('Horas y pagos de Actor Pago', texto)
        self.assertNotIn('Otro Export', texto)

    def test_reporte_general_mantiene_su_nombre(self):
        r = self.exportar('pdf')
        self.assertIn('reporte_horas_pagos_2026-11.pdf', r['Content-Disposition'])


# Las pruebas heredadas ya corren en su propio archivo.
for _nombre in [n for n in dir(ExportacionReporteTests) if n.startswith('test_')]:
    setattr(M03ExportarPorActorTests, _nombre, None)
