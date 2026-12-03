"""
Pruebas de la solicitud completa por el cliente: escuela y documentos obligatorios.

Cómo correrlas:  python manage.py test simulactores.tests_escuela_documentos
"""
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from .models import Escuela, Solicitud, SolicitudDocumento
from .tests import BaseSprint2


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class EscuelaDocumentosTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.cliente)
        self.url = reverse('simulactores:crear_solicitud')
        self.escuela = Escuela.objects.first()

    def datos(self, **extra):
        d = {
            'tipo_simulacion': 'Otro', 'modalidad': 'Virtual', 'fecha_evento': '2027-03-10',
            'hora_inicio': '09:00', 'hora_fin': '10:00', 'cantidad_interpretes': 1,
            'ubicacion': 'Sede central', 'observaciones': '', 'escuela': self.escuela.pk,
        }
        d.update(extra)
        return d

    def archivo(self, nombre='guion.pdf', contenido=b'%PDF-1.4 prueba'):
        return SimpleUploadedFile(nombre, contenido)

    def test_el_formulario_pide_escuela_y_documentos(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'multipart/form-data')
        self.assertContains(r, 'name="escuela"')
        self.assertContains(r, 'name="documentos"')

    def test_sin_documentos_se_rechaza(self):
        r = self.client.post(self.url, self.datos())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertContains(r, 'campo-error')

    def test_sin_escuela_se_rechaza(self):
        r = self.client.post(self.url, self.datos(escuela='', documentos=self.archivo()))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_acepta_cualquier_tipo_de_archivo_y_varios(self):
        r = self.client.post(self.url, self.datos(documentos=[
            self.archivo('guion.docx', b'x'), self.archivo('foto.png', b'y'), self.archivo('datos.xlsx', b'z')]), follow=True)
        solicitud = Solicitud.objects.get()
        self.assertEqual(solicitud.escuela, self.escuela)
        self.assertEqual(solicitud.documentos.count(), 3)
        self.assertContains(r, 'guion.docx')

    def test_el_admin_ve_escuela_y_documentos(self):
        self.client.post(self.url, self.datos(documentos=self.archivo()))
        solicitud = Solicitud.objects.get()
        self.client.force_login(self.admin)
        r = self.client.get(reverse('simulactores:solicitud_admin_detalle', args=[solicitud.uuid]))
        self.assertContains(r, self.escuela.nombre)
        self.assertContains(r, 'guion.pdf')


class NotificacionesConEnlaceTests(BaseSprint2):
    """Las notificaciones de solicitudes llevan directo a la solicitud."""

    def test_nueva_solicitud_avisa_al_admin_con_enlace_a_la_solicitud(self):
        from .models import Notificacion
        solicitud = self.crear_solicitud()
        self.client.force_login(self.cliente)
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            self.client.post(reverse('simulactores:crear_solicitud'), {
                'tipo_simulacion': 'Otro', 'modalidad': 'Virtual', 'fecha_evento': '2027-04-10',
                'hora_inicio': '09:00', 'hora_fin': '10:00', 'cantidad_interpretes': 1,
                'ubicacion': 'Sede', 'escuela': Escuela.objects.first().pk,
                'documentos': SimpleUploadedFile('a.txt', b'x')})
        nueva = Solicitud.objects.exclude(pk=solicitud.pk).get()
        aviso_admin = Notificacion.objects.get(usuario=self.admin, mensaje__contains=nueva.numero_solicitud)
        self.assertEqual(aviso_admin.enlace, reverse('simulactores:solicitud_admin_detalle', args=[nueva.uuid]))
        aviso_cliente = Notificacion.objects.get(usuario=self.cliente, mensaje__contains=nueva.numero_solicitud)
        self.assertEqual(aviso_cliente.enlace, reverse('simulactores:detalle_solicitud', args=[nueva.uuid]))

    def test_abrir_la_notificacion_lleva_a_la_solicitud_y_la_marca_leida(self):
        from .models import Notificacion
        solicitud = self.crear_solicitud()
        destino = reverse('simulactores:detalle_solicitud', args=[solicitud.uuid])
        n = Notificacion.objects.create(usuario=self.cliente, mensaje='Prueba', enlace=destino)
        self.client.force_login(self.cliente)
        r = self.client.get(reverse('simulactores:abrir_notificacion', args=[n.id_notificacion]))
        self.assertRedirects(r, destino, fetch_redirect_response=False)
        n.refresh_from_db()
        self.assertTrue(n.leido)