"""
Pruebas del panel de detalle lateral en Solicitudes (administrador).

Cómo correrlas:  python manage.py test simulactores.tests_solicitudes_panel
"""
from django.urls import reverse

from .tests_pagos import BasePagos


class PanelDetalleSolicitudesTests(BasePagos):

    url_lista = reverse("simulactores:solicitudes_admin")

    def test_la_lista_incluye_el_panel_y_los_datos_de_cada_fila(self):
        solicitud = self.crear_solicitud(estado="Pendiente")
        r = self.client.get(self.url_lista)
        self.assertContains(r, 'id="detalle-lateral"')
        self.assertContains(r, "Detalle de solicitud")
        self.assertContains(r, f'data-numero="{solicitud.numero_solicitud}"')
        self.assertContains(r, reverse("simulactores:solicitud_admin_detalle", args=[solicitud.uuid]))

    def test_se_conserva_el_boton_gestionar(self):
        self.crear_solicitud(estado="Pendiente")
        self.assertContains(self.client.get(self.url_lista), "Gestionar")

    def test_sin_solicitudes_no_muestra_el_panel(self):
        r = self.client.get(self.url_lista)
        self.assertNotContains(r, 'id="detalle-lateral"')
        self.assertContains(r, "Todavía no hay solicitudes")
