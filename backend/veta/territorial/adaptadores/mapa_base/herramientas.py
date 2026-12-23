"""Herramientas reales del mapa base y las teselas de E7: GDAL, `pmtiles` y `tippecanoe` como procesos,
y descargas por HTTPS con huella.

Las órdenes llegan como listas de argumentos (nunca pasan por un shell). Solo se descarga por HTTPS. El
cliente se identifica como «VETA» sin datos de nadie. Si una orden falla, el error trae el final de su
salida de errores, no el contenido de los datos.
"""

import hashlib
import json
import shutil
import subprocess
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

AGENTE = "VETA (mapa base local)"
FINAL_ERROR = 1500


class OrdenFallida(RuntimeError):
    pass


def _solo_https(url: str) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"Solo se descarga por HTTPS: {url[:80]}")


PROGRAMAS = ("pmtiles", "tippecanoe", "gdaldem", "gdalwarp", "gdal_translate", "gdaladdo", "gdalbuildvrt")


class HerramientasSistema:
    def __init__(self, programas_permitidos: Sequence[str] = PROGRAMAS) -> None:
        self._permitidos = set(programas_permitidos)

    def ejecutar(self, orden: Sequence[str]) -> None:
        if not orden or orden[0] not in self._permitidos:
            raise ValueError(f"Programa no permitido: {orden[0] if orden else '(vacío)'}")
        programa = shutil.which(orden[0])
        if programa is None:
            raise OrdenFallida(f"No está instalado «{orden[0]}» en esta imagen")
        resultado = subprocess.run(  # noqa: S603  lista de argumentos, programa de una lista cerrada
            [programa, *orden[1:]], capture_output=True, text=True, check=False
        )
        if resultado.returncode != 0:
            raise OrdenFallida(
                f"{orden[0]} terminó con código {resultado.returncode}: {resultado.stderr[-FINAL_ERROR:]}"
            )

    def descargar(self, url: str, destino: Path, sha256: str | None = None) -> None:
        _solo_https(url)
        temporal = destino.with_name(destino.name + ".parcial")
        suma = hashlib.sha256()
        peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})  # noqa: S310  solo HTTPS
        try:
            with urllib.request.urlopen(peticion, timeout=60) as respuesta, temporal.open("wb") as salida:  # noqa: S310
                for bloque in iter(lambda: respuesta.read(1 << 20), b""):
                    suma.update(bloque)
                    salida.write(bloque)
            if sha256 is not None and suma.hexdigest() != sha256:
                raise OrdenFallida(f"La huella de {url[:80]} no coincide: {suma.hexdigest()} ≠ {sha256}")
            temporal.replace(destino)
        finally:
            temporal.unlink(missing_ok=True)

    def leer_json(self, url: str) -> Any:
        _solo_https(url)
        peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})  # noqa: S310  solo HTTPS
        with urllib.request.urlopen(peticion, timeout=60) as respuesta:  # noqa: S310
            return json.loads(respuesta.read())
