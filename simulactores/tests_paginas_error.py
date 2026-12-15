"""P2-6: páginas 404 y 500 en español."""
from django.test import Client, override_settings

from .tests import BaseSprint2


class PaginasDeErrorTests(BaseSprint2):
    """P2-6: 404 y 500 en español con el estilo del sistema."""

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver'])
    def test_404_en_espanol(self):
        r = Client().get('/esta-pagina-no-existe/')
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, 'Página no encontrada', status_code=404)
        self.assertContains(r, 'Volver al inicio', status_code=404)
        self.assertNotContains(r, 'Not Found', status_code=404)

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver'])
    def test_500_en_espanol(self):
        from django.template.loader import render_to_string
        html = render_to_string('500.html')
        self.assertIn('Error del servidor', html)
        self.assertIn('Volver al inicio', html)
        self.assertNotIn('Server Error', html)
