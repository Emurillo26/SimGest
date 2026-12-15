"""P2-2: el texto de información completa solo aparece cuando hay escuela y documentos."""
from django.urls import reverse

from .models import Bitacora, Usuario
from .tests import BaseSprint2


class TextoClienteCompletoTests(BaseSprint2):
    """P2-2: «El cliente completó toda la información» solo cuando hay escuela y documentos."""

    TEXTO = 'El cliente completó toda la información'

    def detalle(self, s):
        return self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[s.uuid]))

    def test_sin_escuela_ni_documentos_dice_que_falta(self):
        s = self.crear_solicitud(estado='Pendiente')
        r = self.detalle(s)
        self.assertNotContains(r, self.TEXTO)
        self.assertContains(r, 'todavía no ha enviado: la escuela, los documentos (guion y material)')

    def test_con_escuela_y_documentos_dice_que_esta_completo(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import Escuela, SolicitudDocumento
        s = self.crear_solicitud(estado='Pendiente')
        s.escuela = Escuela.objects.create(nombre='Escuela Demo')
        s.save()
        SolicitudDocumento.objects.create(
            solicitud=s, archivo=SimpleUploadedFile('guion.pdf', b'%PDF-1.4 x'), nombre_original='guion.pdf')
        r = self.detalle(s)
        self.assertContains(r, self.TEXTO)

    def test_con_escuela_y_sin_documentos_dice_que_faltan_documentos(self):
        from .models import Escuela
        s = self.crear_solicitud(estado='Pendiente')
        s.escuela = Escuela.objects.create(nombre='Escuela Demo 2')
        s.save()
        r = self.detalle(s)
        self.assertNotContains(r, self.TEXTO)
        self.assertContains(r, 'todavía no ha enviado: los documentos (guion y material)')
