
import datetime
from decimal import Decimal

from django.urls import reverse

from .models import Actor, Asignacion, Escuela, Pago, TarifaModalidad

from .models import MATRIZ_PERMISOS, Rol, Usuario
from .tests import BaseSprint2


class ContadorTests(BaseSprint2):

    def setUp(self):
        super().setUp()
        rol, _ = Rol.objects.get_or_create(nombre='Contador')
        self.contador = Usuario.objects.create_user(
            email='contador@simgest.com', password='Conta123!',
            nombre='Contador Prueba', rol=rol, estado='Activo')
        self.client.force_login(self.contador)
        self.solicitud = self.crear_solicitud(estado='Aprobada', escenario=self.escenario)

    def url(self, nombre, *args):
        return reverse(f'simulactores:{nombre}', args=args)

    def test_el_rol_existe_tras_migrar(self):
        self.assertTrue(Rol.objects.filter(nombre='Contador').exists())

    def test_al_entrar_va_al_panel_del_contador(self):
        r = self.client.get(self.url('home'))
        self.assertRedirects(r, self.url('panel_contador'))

    def test_ve_pagos_y_reporte_mensual(self):
        self.assertEqual(self.client.get(self.url('pagos_admin')).status_code, 200)
        self.assertEqual(self.client.get(self.url('reporte_mensual_actores')).status_code, 200)

    def test_el_menu_solo_trae_lo_permitido(self):
        r = self.client.get(self.url('pagos_admin'))
        etiquetas = {i['etiqueta'] for i in r.context['menu_lateral']}
        self.assertEqual(etiquetas, {'Panel del contador', 'Pagos a actores', 'Reportes', 'Notificaciones', 'Mi perfil'})

    def test_urls_no_permitidas_muestran_acceso_restringido(self):
        urls = [
            self.url('dashboard_administrador'), self.url('listado_usuarios'),
            self.url('solicitudes_admin'), self.url('solicitud_admin_detalle', self.solicitud.uuid),
            self.url('asignar_actor', self.solicitud.uuid), self.url('reasignar_actor', self.solicitud.uuid),
            self.url('actores_admin'), self.url('consulta_disponibilidad'),
            self.url('bitacora_actividad'), self.url('biblioteca_escenarios'),
            self.url('tarifas_modalidad'),
        ]
        for u in urls:
            r = self.client.get(u)
            self.assertEqual(r.status_code, 403, u)
            self.assertContains(r, 'Acceso restringido', status_code=403)

    def test_no_puede_asignar_ni_cambiar_roles_ni_tarifas_por_post(self):
        self.assertEqual(self.client.post(self.url('asignar_actor', self.solicitud.uuid), {'actor': '1'}).status_code, 403)
        self.assertEqual(self.client.post(self.url('actualizar_rol', self.admin.uuid),
                                          {'rol': self.contador.rol.nombre, 'estado': 'Activo'}).status_code, 403)
        self.assertEqual(self.client.post(self.url('tarifas_modalidad'),
                                          {'virtual': '1', 'presencial': '1'}).status_code, 403)

    def test_el_administrador_sigue_con_todo(self):
        self.client.force_login(self.admin)
        for nombre in ('tarifas_modalidad', 'pagos_admin', 'listado_usuarios', 'actores_admin'):
            self.assertEqual(self.client.get(self.url(nombre)).status_code, 200, nombre)
        self.assertIn('tarifas_modalidad', MATRIZ_PERMISOS['Administrador'])

    def test_el_administrador_puede_asignar_el_rol_contador(self):
        self.client.force_login(self.admin)
        r = self.client.get(self.url('listado_usuarios'))
        self.assertContains(r, 'Contador')


class C4PanelContadorTests(ContadorTests):
    """C-4 / M05: el contador ve pagos, escuelas y montos a cobrar por mes, y registra pagos con su factura."""

    def setUp(self):
        super().setUp()
        self.mes_pasado = (datetime.date.today().replace(day=1) - datetime.timedelta(days=1)).replace(day=10)
        rol_actor, _ = Rol.objects.get_or_create(nombre='Actor')
        u = Usuario.objects.create_user(email='ac@simgest.com', password='Actor123!', nombre='Actor Uno',
                                        rol=rol_actor, estado='Activo')
        self.actor = Actor.objects.create(usuario=u)
        self.esc_a = Escuela.objects.create(nombre='Escuela A')
        self.esc_b = Escuela.objects.create(nombre='Escuela B')

    def ejecutada(self, escuela, hora=9, duracion=2, tarifa='1000', fecha=None, actor=None):
        s = self.crear_solicitud(estado='Completada', fecha=fecha or self.mes_pasado, hora=hora)
        s.escuela = escuela
        s.tarifa_hora = Decimal(tarifa)
        s.hora_fin = datetime.time(hora + duracion)
        s.save()
        return Asignacion.objects.create(
            solicitud=s, actor=actor or self.actor, estado='Ejecutada',
            hora_inicio_real=s.hora_inicio, hora_fin_real=s.hora_fin)

    def panel(self, mes=None):
        mes = mes or f'{self.mes_pasado:%Y-%m}'
        return self.client.get(self.url('panel_contador'), {'mes': mes})

    def test_el_panel_abre_sin_datos(self):
        r = self.client.get(self.url('panel_contador'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Panel del contador')
        self.assertContains(r, 'Sin simulaciones ejecutadas')

    def test_horas_y_monto_por_escuela(self):
        # 2 h + 1 h de preparación = 3 h a ₡1000 = ₡3000 por la primera; 1 h + 1 = 2 h = ₡2000 la segunda.
        self.ejecutada(self.esc_a, hora=8, duracion=2)
        self.ejecutada(self.esc_a, hora=12, duracion=1)
        self.ejecutada(self.esc_b, hora=15, duracion=2, tarifa='2000')
        r = self.panel()
        filas = {f['escuela']: f for f in r.context['escuelas']}
        self.assertEqual(filas['Escuela A']['simulaciones'], 2)
        self.assertEqual(filas['Escuela A']['horas'], Decimal('3.00'))
        self.assertEqual(filas['Escuela A']['monto'], Decimal('5000.00'))
        self.assertEqual(filas['Escuela B']['monto'], Decimal('6000.00'))
        self.assertEqual(r.context['totales']['simulaciones'], 3)
        self.assertEqual(r.context['totales']['horas'], Decimal('5.00'))
        self.assertEqual(r.context['totales']['monto'], Decimal('11000.00'))
        self.assertContains(r, 'Escuela A')
        self.assertContains(r, '₡11.000,00')

    def test_las_simulaciones_sin_escuela_se_agrupan(self):
        self.ejecutada(None)
        r = self.panel()
        self.assertEqual([f['escuela'] for f in r.context['escuelas']], ['Sin escuela'])

    def test_solo_cuenta_el_mes_elegido_y_las_ejecutadas(self):
        self.ejecutada(self.esc_a)
        self.ejecutada(self.esc_a, fecha=datetime.date.today() + datetime.timedelta(days=30), hora=10)
        pendiente = self.crear_solicitud(estado='Aprobada', fecha=self.mes_pasado, hora=18)
        pendiente.escuela = self.esc_a
        pendiente.save()
        Asignacion.objects.create(solicitud=pendiente, actor=self.actor, estado='Pendiente')
        r = self.panel()
        self.assertEqual(r.context['totales']['simulaciones'], 1)

    def test_un_mes_invalido_usa_el_mes_actual(self):
        r = self.client.get(self.url('panel_contador'), {'mes': 'basura'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['mes_valor'], f'{datetime.date.today():%Y-%m}')

    def test_el_panel_resume_los_pagos_del_mes(self):
        a = self.ejecutada(self.esc_a)
        Pago.objects.create(actor=self.actor, periodo_mes=self.mes_pasado.month, periodo_anio=self.mes_pasado.year,
                            monto_total=Decimal('3000'), estado='Pagado', referencia='FAC-001')
        Pago.objects.create(actor=self.actor, periodo_mes=self.mes_pasado.month, periodo_anio=self.mes_pasado.year,
                            monto_total=Decimal('500'), estado='Anulado')
        r = self.panel()
        self.assertEqual(r.context['resumen_pagos']['pagado'], Decimal('3000'))
        self.assertEqual(r.context['resumen_pagos']['cantidad'], 1)
        self.assertContains(r, 'FAC-001')

    def test_el_contador_registra_y_modifica_pagos(self):
        self.assertEqual(self.client.get(self.url('registrar_pago')).status_code, 200)
        pago = Pago.objects.create(actor=self.actor, periodo_mes=1, periodo_anio=2026,
                                   monto_total=Decimal('1000'), estado='Pendiente')
        self.assertEqual(self.client.get(self.url('editar_pago', pago.uuid)).status_code, 200)

    def test_el_contador_no_puede_anular_pagos(self):
        pago = Pago.objects.create(actor=self.actor, periodo_mes=1, periodo_anio=2026,
                                   monto_total=Decimal('1000'), estado='Pagado', referencia='F-1')
        self.assertEqual(self.client.get(self.url('anular_pago', pago.uuid)).status_code, 403)
        r = self.client.post(self.url('anular_pago', pago.uuid), {'motivo': 'x', 'confirmar': '1'})
        self.assertEqual(r.status_code, 403)
        pago.refresh_from_db()
        self.assertEqual(pago.estado, 'Pagado')

    def test_el_listado_de_pagos_no_ofrece_anular_al_contador_pero_si_al_administrador(self):
        Pago.objects.create(actor=self.actor, periodo_mes=1, periodo_anio=2026,
                            monto_total=Decimal('1000'), estado='Pagado')
        self.assertNotContains(self.client.get(self.url('pagos_admin')), 'Anular pago')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url('pagos_admin')), 'Anular pago')

    def test_el_administrador_si_anula(self):
        pago = Pago.objects.create(actor=self.actor, periodo_mes=1, periodo_anio=2026,
                                   monto_total=Decimal('1000'), estado='Pagado')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url('anular_pago', pago.uuid)).status_code, 200)

    def test_otros_roles_no_entran_al_panel_del_contador(self):
        for usuario in (self.cliente,):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(self.url('panel_contador')).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url('panel_contador')).status_code, 302)
