"""PostgreSQL que espera a que la base despierte.

En Railway la base se suspende cuando no hay tráfico. La primera conexión la
despierta, pero mientras arranca (uno o dos segundos) la rechaza, y ese
rechazo terminaba en un error 500 para el visitante. Acá se reintenta unos
segundos antes de darse por vencido.

Solo se reintentan los fallos propios de una base que está arrancando o
apagándose. Una clave mala o una base que no existe fallan de inmediato.
"""

import logging
import time

from django.db.backends.postgresql import base
from psycopg2 import OperationalError

logger = logging.getLogger(__name__)

# Con el connect_timeout de settings, lo peor que puede tardar una petición
# queda por debajo del timeout de gunicorn (30 s por defecto).
ESPERA_MAXIMA = 12
PAUSA = 0.3
# Si la base no despertó, no tiene sentido que cada consulta vuelva a esperar
# todo: durante este rato se intenta una sola vez.
TREGUA = 10

MENSAJES_TRANSITORIOS = (
    "connection refused",
    "starting up",
    "shutting down",
    "server closed the connection",
    "connection reset",
    "timeout expired",
    "timed out",
)

_sin_esperar_hasta = 0.0


def _es_transitorio(error):
    texto = str(error).lower()
    return any(mensaje in texto for mensaje in MENSAJES_TRANSITORIOS)


class DatabaseWrapper(base.DatabaseWrapper):
    def get_new_connection(self, conn_params):
        global _sin_esperar_hasta

        inicio = time.monotonic()
        limite = inicio + (0 if inicio < _sin_esperar_hasta else ESPERA_MAXIMA)
        intentos = 0
        while True:
            intentos += 1
            try:
                conexion = super().get_new_connection(conn_params)
            except OperationalError as error:
                if not _es_transitorio(error):
                    raise
                if time.monotonic() + PAUSA >= limite:
                    if limite > inicio:
                        _sin_esperar_hasta = time.monotonic() + TREGUA
                    raise
                time.sleep(PAUSA)
                continue
            _sin_esperar_hasta = 0.0
            if intentos > 1:
                logger.info(
                    "La base despertó tras %.1f s (%d intentos).",
                    time.monotonic() - inicio,
                    intentos,
                )
            return conexion
