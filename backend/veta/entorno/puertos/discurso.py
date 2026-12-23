"""Puertos del discurso (ADR-012): lo que el caso de uso de importación necesita guardar."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from veta.compartido.alcance_paquete import AlcancePaquete
from veta.entorno.dominio.discurso import ResultadoDiscurso


@dataclass(frozen=True)
class TextoOrigen:
    """De dónde salió el texto de un documento: el miembro del paquete y su huella (linaje, RT-02)."""

    miembro: str
    sha256: str


@dataclass(frozen=True)
class Contadores:
    creadas: int = 0
    actualizadas: int = 0
    sin_cambio: int = 0
    retiradas: int = 0
    # Claves del paquete que ya existen en VETA (alta propia): no se tocan.
    protegidas: int = 0


class RepositorioDiscurso(Protocol):
    def guardar(
        self,
        resultado: ResultadoDiscurso,
        version_id: int,
        actores: Mapping[str, int],
        textos: Mapping[str, TextoOrigen],
        alcance: AlcancePaquete,
    ) -> Mapping[str, Contadores]:
        """Sincroniza las tablas del discurso con lo que trae esta versión: crea lo nuevo, actualiza lo
        corregido (dejando el valor anterior en `oro.discurso_cambio`) y marca como no vigente, sin borrar,
        solo lo que el `alcance` del paquete permite retirar (`compartido.alcance_paquete`). Idempotente:
        repetir la misma versión no cambia nada."""
        ...
