"""Reglas puras para leer un paquete ZIP aportado por M-08 (IC-08, IC-16) sin fiarse de su contenido.

Un paquete reúne varias tablas CSV, textos y un manifiesto. Llega de fuera de VETA, así que se revisa antes de
leerlo: el nombre de cada miembro no puede escapar de su carpeta, los tamaños tienen tope (contra bombas de
compresión) y de cada tabla solo se leen las columnas que el conjunto permite (RT-13). Nada aquí toca
archivos.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

LIMITE_MIEMBRO = 64 * 1024 * 1024  # bytes ya descomprimidos de un solo miembro
LIMITE_TOTAL = 256 * 1024 * 1024  # bytes ya descomprimidos de todo el paquete
LIMITE_MIEMBROS = 10_000

_TABLAS = (".csv",)
_TEXTOS = (".txt", ".json", ".md")


class PaqueteInvalido(ValueError):
    """El paquete no se puede leer con seguridad: no entra."""


@dataclass(frozen=True)
class PaqueteLeido:
    """Lo que ingesta entrega a otro módulo de un paquete de bronce.

    - `tablas`: cada miembro .csv como filas de texto, solo con las columnas permitidas.
    - `textos`: cada miembro .txt, .json o .md decodificado (UTF-8).
    - `huellas`: SHA-256 del contenido original de cada miembro leído.
    - `columnas_descartadas`: por tabla, las columnas que no se leyeron.
    """

    version_id: int
    tablas: Mapping[str, list[dict[str, str]]]
    textos: Mapping[str, str]
    huellas: Mapping[str, str]
    columnas_descartadas: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def nombre_seguro(nombre: str) -> bool:
    """Un nombre relativo, con «/», sin «..», sin letra de unidad, sin caracteres de control."""
    if not nombre or nombre.startswith(("/", "./")) or "\\" in nombre or ":" in nombre:
        return False
    if any(ord(c) < 32 for c in nombre):
        return False
    partes = nombre.split("/")
    return all(p not in ("", ".", "..") for p in partes)


def clasificar_miembro(nombre: str) -> str:
    """`tabla` (CSV), `texto` (TXT, JSON, MD) o `ignorado` (no se lee)."""
    minuscula = nombre.lower()
    if minuscula.endswith(_TABLAS):
        return "tabla"
    if minuscula.endswith(_TEXTOS):
        return "texto"
    return "ignorado"


def proyectar(
    filas: Sequence[Mapping[str, str]], campos_permitidos: Sequence[str]
) -> tuple[list[dict[str, str]], tuple[str, ...]]:
    """Deja en cada fila solo las columnas permitidas. Sin lista de campos se deja todo.

    Devuelve las filas y los nombres de las columnas descartadas (de la primera fila, que fija el encabezado).
    """
    if not campos_permitidos:
        return [dict(f) for f in filas], ()
    permitidas = set(campos_permitidos)
    descartadas = tuple(c for c in (filas[0] if filas else {}) if c not in permitidas)
    return [{c: v for c, v in f.items() if c in permitidas} for f in filas], descartadas
