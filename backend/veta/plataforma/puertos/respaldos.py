"""Puertos de los respaldos (RT-09, ADR-032): quién copia y cifra, quién restaura y dónde se registra."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from veta.plataforma.dominio.respaldos import RespaldoGuardado


class ErrorRespaldo(RuntimeError):
    """Falló un respaldo o su prueba. El mensaje no lleva secretos ni rutas internas de la clave.

    `tipo_aviso`: `configuracion_incompleta` si falta la clave pública o la privada; si no, el de quien llama.
    """

    def __init__(self, mensaje: str, tipo_aviso: str | None = None) -> None:
        super().__init__(mensaje)
        self.tipo_aviso = tipo_aviso


@dataclass(frozen=True)
class ArchivoCifrado:
    ruta: Path
    sha256: str
    bytes: int
    conteos: Mapping[str, int]  # por tabla (`esquema.tabla`) o, en bronce y privado, `archivos` y `bytes`


@dataclass(frozen=True)
class RespaldoNuevo:
    momento: datetime
    tipo: str
    clase: str
    ruta: str  # relativa a la carpeta de respaldos
    sha256: str
    bytes: int
    conteos: Mapping[str, int]
    creado_por: int | None = None


class Respaldador(Protocol):
    def respaldar_base(self, destino: Path) -> ArchivoCifrado:
        """`pg_dump` cifrado en `destino`, con los conteos por tabla de la misma instantánea."""
        ...

    def respaldar_bronce(self, destino: Path) -> ArchivoCifrado:
        """Archivo del volumen `bronce` cifrado en `destino`, con cuántos archivos y bytes lleva."""
        ...

    def restaurar_base(self, origen: Path) -> Mapping[str, int]:
        """Restaura en un clúster temporal (que se borra al terminar) y devuelve los conteos por tabla."""
        ...

    def leer_bronce(self, origen: Path) -> Mapping[str, int]:
        """Descifra y recorre el archivo del volumen `bronce`; devuelve cuántos archivos y bytes trae."""
        ...

    def respaldar_privado(self, destino: Path) -> ArchivoCifrado:
        """Archivo de la carpeta privada (datos reales de actores) cifrado en `destino`."""
        ...

    def leer_privado(self, origen: Path) -> Mapping[str, int]:
        """Descifra y recorre el archivo de la carpeta privada; devuelve cuántos archivos y bytes trae."""
        ...

    def eliminar(self, ruta: Path) -> None: ...


class RepositorioRespaldos(Protocol):
    def guardar(self, nuevo: RespaldoNuevo) -> int: ...

    def todos(self) -> list[RespaldoGuardado]: ...

    def marcar_eliminado(self, respaldo_id: int, momento: datetime) -> None: ...

    def registrar_prueba(
        self, respaldo_id: int, momento: datetime, correcta: bool, detalle: Mapping[str, Any]
    ) -> None: ...

    def ultima_prueba_correcta(self) -> datetime | None: ...

    def hay_aviso_abierto(self, tipo: str) -> bool:
        """Si ya hay un aviso de ese tipo sin resolver (para avisar una sola vez)."""
        ...
