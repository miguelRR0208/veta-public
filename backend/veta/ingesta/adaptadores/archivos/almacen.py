"""Almacén de bronce en disco (volumen `bronce`, ADR-013): cada archivo se nombra por su huella SHA-256.

La copia va por partes de 1 MB calculando la huella al mismo tiempo, así que un paquete de varios GB no se
carga en memoria. Se escribe primero a un temporal dentro del mismo volumen y se renombra al final: nunca
queda un archivo a medias con nombre de huella. El archivo guardado queda de solo lectura.
"""

import hashlib
import os
import uuid
from collections.abc import Callable
from pathlib import Path

from veta.ingesta.dominio.almacen import nombre_en_bronce
from veta.ingesta.puertos.bronce import ArchivoGuardado

_PARTE = 1024 * 1024


class AlmacenEnDisco:
    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz

    def guardar(self, origen: Path) -> ArchivoGuardado:
        temporales = self.raiz / ".temporal"
        temporales.mkdir(parents=True, exist_ok=True)
        temporal = temporales / uuid.uuid4().hex
        huella = hashlib.sha256()
        total = 0
        try:
            with origen.open("rb") as lectura, temporal.open("wb") as escritura:
                while parte := lectura.read(_PARTE):
                    huella.update(parte)
                    escritura.write(parte)
                    total += len(parte)
                escritura.flush()
                os.fsync(escritura.fileno())
            ruta = nombre_en_bronce(huella.hexdigest(), origen.name)
            destino = self.raiz / ruta
            if destino.exists():
                temporal.unlink()
            else:
                destino.parent.mkdir(parents=True, exist_ok=True)
                os.replace(temporal, destino)
                destino.chmod(0o444)
        finally:
            temporal.unlink(missing_ok=True)
            if temporales.exists() and not any(temporales.iterdir()):
                temporales.rmdir()
        return ArchivoGuardado(sha256=huella.hexdigest(), ruta=ruta, bytes=total)


class CopiasEnDisco:
    """Copias por transcribir en `<bronce>/por_transcribir/` con nombre aleatorio (E10, archivos propios)."""

    CARPETA = "por_transcribir"

    def __init__(self, raiz: Path | Callable[[], Path]) -> None:
        self._raiz = raiz  # una función para leer el ajuste en cada uso (las pruebas lo cambian)

    @property
    def carpeta(self) -> Path:
        raiz = self._raiz() if callable(self._raiz) else self._raiz
        return Path(raiz) / self.CARPETA

    def guardar(self, nombre: str, contenido: bytes) -> str:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        ruta = f"{self.CARPETA}/{uuid.uuid4().hex}{Path(nombre).suffix.lower()}"
        (self.carpeta.parent / ruta).write_bytes(contenido)
        return ruta

    def ruta_local(self, ruta: str) -> Path:
        destino = (self.carpeta.parent / ruta).resolve()
        if destino.parent != self.carpeta.resolve():
            raise ValueError("La ruta no es una copia por transcribir")
        return destino

    def borrar(self, ruta: str) -> None:
        self.ruta_local(ruta).unlink(missing_ok=True)


def guardar_contenido(raiz: Path, nombre: str, contenido: bytes) -> ArchivoGuardado:
    """Guarda bytes en bronce por su huella (E10: originales de la recolección del discurso)."""
    temporales = raiz / ".temporal"
    temporales.mkdir(parents=True, exist_ok=True)
    carpeta = temporales / uuid.uuid4().hex
    carpeta.mkdir()
    origen = carpeta / nombre
    try:
        origen.write_bytes(contenido)
        return AlmacenEnDisco(raiz).guardar(origen)
    finally:
        origen.unlink(missing_ok=True)
        carpeta.rmdir()
        if temporales.exists() and not any(temporales.iterdir()):
            temporales.rmdir()
