"""La base suspendida de Railway no le puede costar un error 500 al visitante."""

from unittest import mock

from django.db.backends.postgresql import base as postgres
from django.test import SimpleTestCase
from psycopg2 import OperationalError

from dacars.postgres_paciente import base

DORMIDA = OperationalError("port 5432 failed: Connection refused")


class EsperarALaBase(SimpleTestCase):
    def setUp(self):
        for objetivo, atributo, valor in (
            (base, "ESPERA_MAXIMA", 0.05),
            (base, "PAUSA", 0.01),
            (base, "_sin_esperar_hasta", 0.0),
        ):
            parche = mock.patch.object(objetivo, atributo, valor)
            parche.start()
            self.addCleanup(parche.stop)
        parche = mock.patch.object(postgres.DatabaseWrapper, "get_new_connection")
        self.conectar = parche.start()
        self.addCleanup(parche.stop)
        self.motor = base.DatabaseWrapper({"NAME": "x", "OPTIONS": {}})

    def test_reintenta_hasta_que_despierta(self):
        self.conectar.side_effect = [DORMIDA, DORMIDA, "conexion"]
        self.assertEqual(self.motor.get_new_connection({}), "conexion")

    def test_una_clave_mala_falla_de_inmediato(self):
        self.conectar.side_effect = OperationalError("password authentication failed")
        with self.assertRaises(OperationalError):
            self.motor.get_new_connection({})
        self.assertEqual(self.conectar.call_count, 1)

    def test_si_no_despierta_las_siguientes_no_vuelven_a_esperar(self):
        self.conectar.side_effect = DORMIDA
        with self.assertRaises(OperationalError):
            self.motor.get_new_connection({})
        self.conectar.reset_mock()
        with self.assertRaises(OperationalError):
            self.motor.get_new_connection({})
        self.assertEqual(self.conectar.call_count, 1)
