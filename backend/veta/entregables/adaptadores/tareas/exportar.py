"""Tarea del trabajador que genera los archivos (E5, sesión 3; ADR-007, ADR-020, ADR-025).

Se encola al confirmarse la transacción que registró la exportación. Corre en el contexto de seguridad de la
campaña y de quien la pidió, con un candado de PostgreSQL para exportar **de una en una** (Chromium pesa).
Si algo falla al imprimir, la exportación queda `fallida` con un motivo sin detalles internos y el error
completo va al registro del trabajador. Es idempotente: lo que ya no está `encolado` no se repite.
"""

import logging

from django.db import connection, transaction
from django.utils import timezone
from django_q.tasks import async_task

from veta.entregables.aplicacion.exportar import ajustes_de_campana, generar
from veta.plataforma.aplicacion import seguridad

from ..almacen import AlmacenArchivos
from ..impresion.playwright import ImpresorPlaywright
from ..orm.lector import LectorEntregablesOrm
from ..orm.repositorio import RepositorioExportacionesOrm
from ..tablas import TabuladorPandas

CANDADO = 42_006  # candado de PostgreSQL de las exportaciones (uno solo: de una en una)
TAREA = "veta.entregables.adaptadores.tareas.exportar.exportar"
logger = logging.getLogger(__name__)


class ColaDjangoQ:
    def encolar(self, exportacion_id: int, campana_id: int, usuario_id: int | None) -> None:
        transaction.on_commit(
            lambda: async_task(
                TAREA, exportacion_id, campana_id, usuario_id, task_name=f"exportacion-{exportacion_id}"
            )
        )


def exportar(exportacion_id: int, campana_id: int, usuario_id: int | None) -> str | None:
    """Genera el archivo; devuelve el estado en que quedó (vacío si no había nada que hacer)."""
    try:
        with seguridad.con_contexto(usuario_id, [campana_id]):
            with connection.cursor() as c:
                c.execute("SELECT pg_advisory_xact_lock(%s, 0)", [CANDADO])
            hecha = generar(
                campana_id,
                exportacion_id,
                hoy=timezone.localdate(),
                ahora=timezone.now(),
                ajustes=ajustes_de_campana(campana_id),
                lector=LectorEntregablesOrm(),
                repo=RepositorioExportacionesOrm(),
                impresor=ImpresorPlaywright(),
                tabulador=TabuladorPandas(),
                almacen=AlmacenArchivos(),
            )
    except Exception:
        logger.exception("No se generó la exportación %s", exportacion_id)
        with seguridad.con_contexto(usuario_id, [campana_id]):
            RepositorioExportacionesOrm().fallar(
                exportacion_id,
                "No se pudo generar el archivo; revisa el registro del trabajador",
                timezone.now(),
            )
        return "fallida"
    return None if hecha is None else hecha.estado
