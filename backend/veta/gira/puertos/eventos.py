"""Puertos de gira (ADR-012): lo que el caso de uso de importación necesita guardar."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from veta.compartido.alcance_paquete import AlcancePaquete
from veta.gira.dominio.eventos import ResultadoEventos


@dataclass(frozen=True)
class Contadores:
    creadas: int = 0
    actualizadas: int = 0
    sin_cambio: int = 0
    retiradas: int = 0


class RepositorioEventos(Protocol):
    def guardar(
        self,
        resultado: ResultadoEventos,
        version_id: int,
        actores: Mapping[str, int],
        alcance: AlcancePaquete,
    ) -> Contadores | None:
        """Sincroniza los eventos con lo que trae esta versión: crea lo nuevo, actualiza lo corregido
        (con el valor anterior en `oro.evento_cambio`) y marca como no vigente, sin borrar, lo que ya no viene
        de un documento al alcance del paquete (`compartido.alcance_paquete`). Lo detenido conserva su versión
        anterior. Idempotente."""
        ...
