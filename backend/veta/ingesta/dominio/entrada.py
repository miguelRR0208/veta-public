"""Reglas de la carpeta de entrada de M-08 (archivo aportado, IC-08).

Cada archivo llega con su ficha al lado (`<archivo>.ficha.json`); sin ficha no se procesa. Se ignoran los
restos del sistema operativo (`:Zone.Identifier` de Windows, archivos ocultos) y las descargas a medias.
Un archivo recién modificado se deja para la siguiente revisión: puede seguir copiándose.
"""

from enum import Enum

SUFIJO_FICHA = ".ficha.json"
SUFIJO_MOTIVO = ".motivo.txt"
_IGNORAR_SUFIJOS = (":Zone.Identifier", ".part", ".crdownload", ".tmp", SUFIJO_MOTIVO)


class TipoEntrada(Enum):
    ARCHIVO = "archivo"
    FICHA = "ficha"
    IGNORAR = "ignorar"


def clasificar_entrada(nombre: str) -> TipoEntrada:
    if nombre.startswith(".") or nombre.endswith(_IGNORAR_SUFIJOS):
        return TipoEntrada.IGNORAR
    if nombre.endswith(SUFIJO_FICHA):
        return TipoEntrada.FICHA
    return TipoEntrada.ARCHIVO


def nombre_ficha(archivo: str) -> str:
    return archivo + SUFIJO_FICHA


def esta_estable(*, modificado: float, ahora: float, espera: int = 60) -> bool:
    """Un archivo sin cambios en `espera` segundos ya terminó de copiarse."""
    return ahora - modificado >= espera
