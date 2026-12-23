"""Caso de uso: corregir la ficha de una versión de bronce (ADR-041).

Bronce es inmutable; la única excepción es la ficha, cuando se capturó mal: versión, licencia, URL de origen
y fechas. Cada corrección pide un motivo y deja en la bitácora el antes y el después. El archivo, su huella,
su conjunto y su mecanismo nunca cambian (lo hace cumplir también un disparador en la base).
"""

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from typing import Any

from veta.ingesta.dominio.ficha import corregir_ficha
from veta.ingesta.puertos.bronce import RepositorioCorreccion
from veta.plataforma.aplicacion import operacion as servicios

Transaccion = Callable[[], AbstractContextManager[Any]]


def corregir_ficha_version(
    version_id: int,
    cambios: Mapping[str, object],
    *,
    motivo: str,
    repo: RepositorioCorreccion,
    usuario_id: int | None = None,
    registrar_en_bitacora: Callable[..., None] = servicios.registrar_en_bitacora,
    transaccion: Transaccion = nullcontext,
) -> dict[str, dict[str, str | None]]:
    if not motivo.strip():
        raise ValueError("Toda corrección de ficha necesita un motivo")
    with transaccion():
        nueva, antes, despues = corregir_ficha(repo.leer_ficha(version_id), cambios)
        repo.guardar_ficha_corregida(version_id, nueva)
        registrar_en_bitacora(
            "cambio",
            objeto_tipo="bronce.version",
            objeto_id=version_id,
            usuario_id=usuario_id,
            detalle={"antes": antes, "despues": despues, "motivo": motivo.strip()},
        )
    return {"antes": antes, "despues": despues}
