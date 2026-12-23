"""Archivos exportados en el volumen `exportaciones` (ADR-020): una carpeta por campaña.

La ruta que se guarda es relativa a la raíz del volumen; `web` lo monta solo para leer y entrega la descarga.
Se escribe en un temporal y se renombra, así nunca queda un archivo a medias con el nombre final.
"""

import os
from pathlib import Path

from django.conf import settings


class RutaFuera(ValueError):
    pass


class AlmacenArchivos:
    def __init__(self, raiz: Path | str | None = None) -> None:
        self.raiz = Path(raiz or settings.VETA_EXPORTACIONES_DIR).resolve()

    def guardar(self, campana_id: int, nombre: str, contenido: bytes) -> str:
        carpeta = self.raiz / str(int(campana_id))
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / Path(nombre).name
        temporal = destino.with_name(destino.name + ".parcial")
        temporal.write_bytes(contenido)
        os.replace(temporal, destino)
        return destino.relative_to(self.raiz).as_posix()

    def ruta(self, relativa: str) -> Path:
        archivo = (self.raiz / relativa).resolve()
        if not archivo.is_relative_to(self.raiz):
            raise RutaFuera(relativa)
        return archivo

    def borrar(self, ruta: str) -> None:
        self.ruta(ruta).unlink(missing_ok=True)
