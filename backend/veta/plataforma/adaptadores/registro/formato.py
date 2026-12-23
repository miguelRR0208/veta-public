"""Formato JSON de una línea por registro, con ids de correlación y sin datos personales (ADR-029, R9)."""

import json
import logging
from datetime import UTC, datetime

from veta.compartido.datos_personales import retirar_datos_personales

from . import contexto

# Solo estos campos extra salen del registro; cualquier otro atributo se ignora.
CAMPOS_EXTRA = ("metodo", "ruta", "estado", "duracion_ms", "evento", "conjunto", "version_id", "filas")


class FiltroContexto(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.contexto_veta = contexto.actual()
        return True


class FormateadorJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        momento = datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds")
        datos: dict[str, object] = {
            "momento": momento.replace("+00:00", "Z"),
            "nivel": record.levelname,
            "registrador": record.name,
            "mensaje": retirar_datos_personales(record.getMessage()),
        }
        datos.update(getattr(record, "contexto_veta", {}))
        for campo in CAMPOS_EXTRA:
            if hasattr(record, campo):
                valor = getattr(record, campo)
                datos[campo] = retirar_datos_personales(valor) if isinstance(valor, str) else valor
        if record.exc_info:
            datos["error"] = retirar_datos_personales(self.formatException(record.exc_info))
        return json.dumps(datos, ensure_ascii=False, default=str)
