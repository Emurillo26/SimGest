"""M07, M10, M11 y M12: varios días a la vez, desbloquear, textos y ayuda."""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Disponibilidad
from .tests_disponibilidad import BaseDisponibilidad


class M07VariosDiasTests(BaseDisponibilidad):

    url = reverse('simulactores:atajo_disponibilidad')

    def dia(self, n):
        return self.fecha + datetime.timedelta(days=n)

    def ocupados(self):
        return sorted(Disponibilidad.objects.filter(actor=self.actor, tipo_bloque='Bloqueado')
                      .values_list('fecha', flat=True))

    def test_ocupar_fechas_sueltas(self):
        fechas = f'{self.dia(0).isoformat()},{self.dia(3).isoformat()},{self.dia(7).isoformat()}'
        r = self.client.post(self.url, {'accion': 'ocupada_dia', 'fechas': fechas}, follow=True)
        self.assertEqual(self.ocupados(), [self.dia(0), self.dia(3), self.dia(7)])
        self.assertContains(r, 'en 3 fechas')

    def test_ocupar_un_rango(self):
        self.client.post(self.url, {'accion': 'ocupada_dia', 'fecha': self.dia(0).isoformat(),
                                    'fecha_hasta': self.dia(2).isoformat()})
        self.assertEqual(self.ocupados(), [self.dia(0), self.dia(1), self.dia(2)])

    def test_libre_en_fechas_sueltas(self):
        fechas = f'{self.dia(1).isoformat()},{self.dia(4).isoformat()}'
        self.client.post(self.url, {'accion': 'libre_dia', 'fechas': fechas})
        libres = sorted(Disponibilidad.objects.filter(actor=self.actor, tipo_bloque='Disponible')
                        .values_list('fecha', flat=True))
        self.assertEqual(libres, [self.dia(1), self.dia(4)])

    def test_desbloquear_un_rango(self):
        self.client.post(self.url, {'accion': 'vacaciones', 'fecha': self.dia(0).isoformat(),
                                    'fecha_hasta': self.dia(5).isoformat()})
        r = self.client.post(self.url, {'accion': 'desbloquear', 'fecha': self.dia(1).isoformat(),
                                        'fecha_hasta': self.dia(3).isoformat()}, follow=True)
        self.assertEqual(self.ocupados(), [self.dia(0), self.dia(4), self.dia(5)])
        self.assertContains(r, 'Desbloqueaste')

    def test_desbloquear_fechas_sueltas_no_toca_lo_libre(self):
        self.bloque(8, 12, 'Disponible')
        self.bloque(13, 17, 'Bloqueado')
        otro = Disponibilidad.objects.create(actor=self.actor, fecha=self.dia(2), hora_inicio=datetime.time(0),
                                             hora_fin=datetime.time(23, 59), tipo_bloque='Bloqueado')
        self.client.post(self.url, {'accion': 'desbloquear', 'fechas': self.fecha.isoformat()})
        tipos = list(Disponibilidad.objects.filter(actor=self.actor, fecha=self.fecha).values_list('tipo_bloque', flat=True))
        self.assertEqual(tipos, ['Disponible'])
        self.assertTrue(Disponibilidad.objects.filter(pk=otro.pk).exists())

    def test_desbloquear_sin_bloques_avisa(self):
        r = self.client.post(self.url, {'accion': 'desbloquear', 'fecha': self.fecha.isoformat()}, follow=True)
        self.assertContains(r, 'No tenías bloques ocupados')

    def test_solo_desbloquea_lo_propio(self):
        from .models import Actor, Rol, Usuario
        rol = Rol.objects.get(nombre='Actor')
        otro = Actor.objects.create(usuario=Usuario.objects.create_user(
            email='otro.varios@simgest.com', password='x', nombre='Otro', rol=rol, estado='Activo'))
        self.bloque(8, 12, 'Bloqueado', actor=otro)
        self.client.post(self.url, {'accion': 'desbloquear', 'fecha': self.fecha.isoformat()})
        self.assertTrue(Disponibilidad.objects.filter(actor=otro).exists())

    def test_fechas_sueltas_validan(self):
        ayer = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()
        for fechas in ('2026-13-40', ayer, ','.join((self.dia(n)).isoformat() for n in range(61))):
            self.client.post(self.url, {'accion': 'ocupada_dia', 'fechas': fechas})
        self.assertEqual(self.ocupados(), [])

    def test_ocupar_fechas_sueltas_respeta_simulaciones(self):
        self.simulacion_asignada(hora=10)
        fechas = f'{self.fecha.isoformat()},{self.dia(2).isoformat()}'
        r = self.client.post(self.url, {'accion': 'ocupada_dia', 'fechas': fechas}, follow=True)
        self.assertEqual(self.ocupados(), [])
        self.assertContains(r, 'tienes simulaciones asignadas')


class M10M11M12TextosTests(BaseDisponibilidad):

    def test_mi_disponibilidad_usa_ocupado_y_explica_como_desbloquear(self):
        self.bloque(8, 12, 'Bloqueado')
        r = self.client.get(reverse('simulactores:mi_disponibilidad'))
        html = r.content.decode()
        self.assertNotIn('No disponible', html)
        self.assertNotIn('Bloqueo (No disponible)', html)
        self.assertNotIn('>Bloqueado<', html)
        self.assertIn('Ocupado', html)
        self.assertIn('id="como-desbloquear"', html)
        self.assertIn('Desbloquear', html)
        for pestaña in ('Un día', 'Varios días', 'Vacaciones'):
            self.assertIn(pestaña, html)

    def test_el_calendario_dice_ocupado_y_como_desbloquear(self):
        self.bloque(8, 12, 'Bloqueado')
        mes = f'{self.fecha.year:04d}-{self.fecha.month:02d}'
        r = self.client.get(reverse('simulactores:calendario_actor') + f'?mes={mes}')
        self.assertNotContains(r, 'Bloqueado</span>')
        self.assertContains(r, 'Ocupado')
        self.assertContains(r, 'Para desbloquear un día')


class M12DesbloquearDesdeElBloqueTests(BaseDisponibilidad):

    def test_al_editar_un_bloque_ocupado_se_puede_desbloquear(self):
        b = self.bloque(8, 12, 'Bloqueado')
        r = self.client.get(reverse('simulactores:editar_disponibilidad', args=[b.uuid]))
        self.assertContains(r, 'Desbloquear este horario')
        self.client.post(reverse('simulactores:eliminar_disponibilidad', args=[b.uuid]))
        self.assertFalse(Disponibilidad.objects.filter(pk=b.pk).exists())
