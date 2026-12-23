"""Puertos de hallazgos (ADR-012): lo que el caso de uso de importación necesita guardar y consultar."""

from collections.abc import Mapping
from typing import Protocol

from veta.hallazgos.dominio.importacion import ResultadoHallazgos


class RepositorioHallazgos(Protocol):
    def existentes_de(self, campana_id: int) -> set[str]:
        """Los `hallazgo_id` que la campaña ya tiene (en cualquier estado)."""
        ...

    def guardar(
        self,
        campana_id: int,
        resultado: ResultadoHallazgos,
        version_id: int,
        actores: Mapping[str, int],
        temas: Mapping[str, int],
    ) -> None:
        """Crea los hallazgos nuevos de la campaña con sus puentes y su evidencia, en borrador."""
        ...
