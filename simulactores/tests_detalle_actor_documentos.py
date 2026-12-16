"""M02: el actor ve profesor, escuela y documentos del cliente en el detalle de su simulación."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .models import Escuela, SolicitudDocumento
from .tests_asignacion import BaseAsignacion


class M02DetalleActorTests(BaseAsignacion):

    def setUp(self):
        super().setUp()
        self.solicitud.escuela = Escuela.objects.create(nombre='Escuela de Medicina')
        self.solicitud.save()
        self.client.post(self.url_asignar(), {'actor': self.actor.uuid})
        self.client.force_login(self.actor.usuario)
        self.url = reverse('simulactores:detalle_simulacion_actor', args=[self.solicitud.uuid])

    def test_muestra_profesor_y_escuela(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'Profesor y escuela')
        self.assertContains(r, self.solicitud.cliente.nombre)
        self.assertContains(r, self.solicitud.cliente.email)
        self.assertContains(r, 'Escuela de Medicina')

    def test_lista_los_documentos_para_descargar(self):
        doc = SolicitudDocumento.objects.create(
            solicitud=self.solicitud, nombre_original='Machote del caso.docx',
            archivo=SimpleUploadedFile('machote.docx', b'contenido'))
        r = self.client.get(self.url)
        self.assertContains(r, 'Machote del caso.docx')
        self.assertContains(r, doc.archivo.url)
        self.assertContains(r, 'hasta 10 archivos de 10 MB')
        doc.archivo.delete()

    def test_sin_documentos_lo_dice(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'no adjuntó documentos')

    def test_muestra_modalidad_duracion_e_interpretes(self):
        r = self.client.get(self.url)
        self.assertContains(r, self.solicitud.get_modalidad_display())
        self.assertContains(r, 'Intérpretes:')
        self.assertContains(r, ' h)')

    def test_otro_actor_no_ve_los_documentos(self):
        otro = self.crear_actor('otro.m02@simgest.com', 'Otro M02')
        self.client.force_login(otro.usuario)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 403)
        self.assertNotContains(r, 'Documentos del cliente', status_code=403)
