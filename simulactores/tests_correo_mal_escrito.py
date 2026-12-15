"""P1-2: aviso al registrar con dominios de correo mal escritos."""
from .forms import RegistroClienteForm, sugerir_dominio_correo
from .tests import BaseSprint2


class CorreoMalEscritoTests(BaseSprint2):
    """P1-2: aviso al registrar con dominios mal escritos (gmmail.com, gmial.com, hotmial.com)."""

    def test_sugiere_el_dominio_correcto(self):
        self.assertEqual(sugerir_dominio_correo('cristian@gmmail.com'), 'cristian@gmail.com')
        self.assertEqual(sugerir_dominio_correo('a@GMIAL.com'), 'a@gmail.com')
        self.assertEqual(sugerir_dominio_correo('a@hotmial.com'), 'a@hotmail.com')
        self.assertIsNone(sugerir_dominio_correo('a@gmail.com'))
        self.assertIsNone(sugerir_dominio_correo('sin-arroba'))

    def test_el_registro_rechaza_el_dominio_mal_escrito_con_sugerencia(self):
        form = RegistroClienteForm({'nombre': 'Cristian Lopez', 'email': 'cristian@gmmail.com',
                                    'password': 'Clave123!x', 'password2': 'Clave123!x'})
        self.assertFalse(form.is_valid())
        self.assertIn('cristian@gmail.com', ' '.join(form.errors['email']))
