"""Suscriptor y tarea de los mecanismos asistidos (E6, sesión 3).

- Suscriptor de `fuente.version_cargada` (`ingesta.seguimiento`): la versión nueva cierra la descarga asistida
  pendiente de su conjunto (M-03) o la solicitud de transparencia abierta (M-07); si es un PDF de un conjunto
  M-05 se extraen sus tablas para revisión humana (R7). Idempotente: lo cerrado no se vuelve a cerrar y las
  tablas de una versión se extraen una vez.
- `revisar_solicitudes` (cada día, la programa `programar_tareas`): avisos de solicitudes por vencer.
"""

from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import seguimiento, tablas_pdf

from ..archivos.pdf import ExtractorPdfplumber
from ..orm.repositorio_seguimiento import RepositorioSeguimientoOrm, RepositorioTablasPdfOrm


def al_cargar_version(evento: EventoDominio) -> None:
    version_id = int(evento.carga["version_id"])
    conjunto_id = int(evento.carga["conjunto_id"])
    with transaction.atomic():
        seguimiento.al_registrar_version(version_id, conjunto_id, repo=RepositorioSeguimientoOrm())
    with transaction.atomic():
        tablas_pdf.extraer_tablas(
            version_id,
            repo=RepositorioTablasPdfOrm(),
            extractor=ExtractorPdfplumber(),
            raiz_bronce=Path(settings.VETA_BRONCE_DIR),
        )


def revisar_solicitudes() -> int:
    with transaction.atomic():
        return seguimiento.revisar_solicitudes(timezone.localdate(), repo=RepositorioSeguimientoOrm())
