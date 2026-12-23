"""Filtro RT-13 por conjunto y por campo (R1, R4, R9).

Corre antes de leer el contenido de un archivo: decide, solo con el permiso del conjunto y los nombres de
las columnas, si el archivo entra y qué columnas se leen. Ningún motivo de rechazo lleva contenido, solo el
nombre de la columna.

Dos niveles de columnas personales:
- Absolutas (CURP, RFC, correo, clave de elector): el archivo se rechaza siempre. Un archivo público que
  las trae está mal o es peligroso, y no se lee aunque la columna quede fuera de la lista de campos.
- Posibles (nombre, apellido, teléfono, folio, número exterior, domicilio, calle): si el conjunto no tiene
  lista de campos permitidos, el archivo se rechaza; si la tiene, se descartan sin leerse, salvo que la
  lista las incluya a propósito (revisadas por el operador, por ejemplo `NOMBRE_MUNICIPIO`).
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

REGLA_CONJUNTO = "conjunto_no_permitido"
REGLA_PERSONAL = "padron_o_campo_personal"

_POSIBLES = frozenset(
    {
        "nombre",
        "nombres",
        "apellido",
        "apellidos",
        "paterno",
        "materno",
        "telefono",
        "tel",
        "celular",
        "movil",
        "folio",
        "exterior",
        "numext",
        "noext",
        "domicilio",
        "calle",
    }
)


class Sensibilidad(Enum):
    NINGUNA = "ninguna"
    POSIBLE = "posible"
    ABSOLUTA = "absoluta"


class ConfiguracionInvalida(ValueError):
    """La configuración de un conjunto permitiría leer una columna que nunca se lee."""


@dataclass(frozen=True)
class Motivo:
    regla: str
    columna: str | None
    detalle: str


@dataclass(frozen=True)
class ResultadoFiltro:
    aceptado: bool
    columnas_a_leer: tuple[str, ...]
    descartadas: tuple[str, ...]
    faltantes: tuple[str, ...]
    motivos: tuple[Motivo, ...]


def _fichas(columna: str) -> list[str]:
    """Parte un nombre de columna en palabras: sin acentos, en minúsculas, separando camelCase."""
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", columna) if not unicodedata.combining(c))
    separado = re.sub(r"([a-z])([A-Z])", r"\1 \2", sin_acentos)
    return [f for f in re.split(r"[^0-9a-zA-Z]+", separado.lower()) if f]


def clasificar_columna(columna: str) -> Sensibilidad:
    fichas = _fichas(columna)
    conjunto = set(fichas)
    if (
        any(f.startswith(("curp", "rfc", "correo")) for f in fichas)
        or conjunto & {"email", "mail"}
        or ("elector" in conjunto and conjunto & {"clave", "cve"})
        or "claveelector" in conjunto
    ):
        return Sensibilidad.ABSOLUTA
    if conjunto & _POSIBLES or ("ext" in conjunto and conjunto & {"num", "numero", "no"}):
        return Sensibilidad.POSIBLE
    return Sensibilidad.NINGUNA


def _rechazo(motivos: list[Motivo]) -> ResultadoFiltro:
    return ResultadoFiltro(False, (), (), (), tuple(motivos))


def _motivo_personal(columna: str, sensibilidad: Sensibilidad) -> Motivo:
    tipo = "dato personal" if sensibilidad is Sensibilidad.ABSOLUTA else "posible dato personal"
    return Motivo(REGLA_PERSONAL, columna, f"La columna «{columna}» parece un {tipo}; el archivo no se lee")


def filtrar(
    columnas: Sequence[str], *, permitido: bool, campos_permitidos: Sequence[str] | None
) -> ResultadoFiltro:
    """Decide si el archivo entra y qué columnas se leen, en el orden del archivo."""
    if not permitido:
        return _rechazo(
            [Motivo(REGLA_CONJUNTO, None, "El conjunto no está en la lista de conjuntos permitidos")]
        )

    sensibilidad = {c: clasificar_columna(c) for c in columnas}
    absolutas = [c for c in columnas if sensibilidad[c] is Sensibilidad.ABSOLUTA]
    if absolutas:
        return _rechazo([_motivo_personal(c, Sensibilidad.ABSOLUTA) for c in absolutas])

    if not campos_permitidos:
        posibles = [c for c in columnas if sensibilidad[c] is Sensibilidad.POSIBLE]
        if posibles:
            return _rechazo([_motivo_personal(c, Sensibilidad.POSIBLE) for c in posibles])
        return ResultadoFiltro(True, tuple(columnas), (), (), ())

    permitidas = set(campos_permitidos)
    presentes = set(columnas)
    return ResultadoFiltro(
        aceptado=True,
        columnas_a_leer=tuple(c for c in columnas if c in permitidas),
        descartadas=tuple(c for c in columnas if c not in permitidas),
        faltantes=tuple(c for c in campos_permitidos if c not in presentes),
        motivos=(),
    )


def validar_campos_permitidos(campos: Sequence[str] | None) -> None:
    """Una lista de campos permitidos nunca puede incluir una columna absoluta (R1, R4)."""
    absolutas = [c for c in campos or () if clasificar_columna(c) is Sensibilidad.ABSOLUTA]
    if absolutas:
        raise ConfiguracionInvalida(
            f"La lista de campos permitidos incluye datos personales: {', '.join(absolutas)}"
        )
