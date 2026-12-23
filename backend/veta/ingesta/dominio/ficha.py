"""Ficha obligatoria de cada versión de bronce (RT-02; regla `ficha_faltante` de RT-18).

Todo archivo que entra a VETA dice de dónde viene, qué es, bajo qué licencia y cómo y cuándo se obtuvo.
Sin eso no se procesa: la ficha es lo que permite responder «¿de dónde sale esto?».
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

CAMPOS_OBLIGATORIOS: tuple[str, ...] = (
    "fuente",
    "conjunto",
    "version",
    "licencia",
    "mecanismo",
    "fecha_obtencion",
)
CAMPOS_FECHA_OPCIONALES: tuple[str, ...] = ("fecha_publicacion", "fecha_corte")
# Corrección controlada (ADR-041): solo lo que describe el archivo y puede capturarse mal. Lo que lo
# identifica o decide cómo se procesa (fuente, conjunto, mecanismo) no se corrige.
CAMPOS_CORREGIBLES: tuple[str, ...] = (
    "version",
    "licencia",
    "url_origen",
    "fecha_obtencion",
    "fecha_publicacion",
    "fecha_corte",
)

_PATRON_FUENTE = re.compile(r"F-\d{2}")
_PATRON_MECANISMO = re.compile(r"M-0[1-8]")
_PATRON_HUELLA = re.compile(r"[0-9a-f]{64}")


class FichaIncompleta(ValueError):
    """Faltan campos obligatorios de la ficha; se reportan todos, en el orden de la ficha."""

    def __init__(self, faltantes: tuple[str, ...]) -> None:
        self.faltantes = faltantes
        super().__init__(f"Ficha incompleta; faltan: {', '.join(faltantes)}")


@dataclass(frozen=True)
class FichaVersion:
    fuente: str
    conjunto: str
    version: str
    licencia: str
    mecanismo: str
    fecha_obtencion: date
    fecha_publicacion: date | None = None
    fecha_corte: date | None = None
    url_origen: str | None = None

    def como_dict(self) -> dict[str, str | None]:
        """Forma de intercambio (fechas AAAA-MM-DD) para guardarla en `bronce.version.ficha`."""

        def texto(valor: date | None) -> str | None:
            return valor.isoformat() if valor else None

        return {
            "fuente": self.fuente,
            "conjunto": self.conjunto,
            "version": self.version,
            "licencia": self.licencia,
            "mecanismo": self.mecanismo,
            "fecha_obtencion": self.fecha_obtencion.isoformat(),
            "fecha_publicacion": texto(self.fecha_publicacion),
            "fecha_corte": texto(self.fecha_corte),
            "url_origen": self.url_origen,
        }


def es_huella_valida(huella: str) -> bool:
    """SHA-256 en hexadecimal, minúsculas, 64 caracteres: también es el nombre del archivo en bronce."""
    return _PATRON_HUELLA.fullmatch(huella) is not None


def _texto(valor: object) -> str:
    return "" if valor is None else str(valor).strip()


def _fecha(campo: str, valor: str) -> date:
    try:
        return date.fromisoformat(valor)
    except ValueError as error:
        raise ValueError(f"{campo}: «{valor}» no es una fecha AAAA-MM-DD") from error


def validar_ficha(datos: Mapping[str, object]) -> FichaVersion:
    """Valida la ficha y la devuelve tipada. Faltantes primero; luego, formato de cada campo."""
    limpios = {campo: _texto(datos.get(campo)) for campo in (*CAMPOS_OBLIGATORIOS, *CAMPOS_FECHA_OPCIONALES)}
    faltantes = tuple(campo for campo in CAMPOS_OBLIGATORIOS if not limpios[campo])
    if faltantes:
        raise FichaIncompleta(faltantes)

    if not _PATRON_FUENTE.fullmatch(limpios["fuente"]):
        raise ValueError(f"fuente: «{limpios['fuente']}» no es una clave F-nn")
    if not _PATRON_MECANISMO.fullmatch(limpios["mecanismo"]):
        raise ValueError(f"mecanismo: «{limpios['mecanismo']}» no está entre M-01 y M-08")

    opcionales = {
        campo: _fecha(campo, limpios[campo]) if limpios[campo] else None for campo in CAMPOS_FECHA_OPCIONALES
    }
    return FichaVersion(
        fuente=limpios["fuente"],
        conjunto=limpios["conjunto"],
        version=limpios["version"],
        licencia=limpios["licencia"],
        mecanismo=limpios["mecanismo"],
        fecha_obtencion=_fecha("fecha_obtencion", limpios["fecha_obtencion"]),
        fecha_publicacion=opcionales["fecha_publicacion"],
        fecha_corte=opcionales["fecha_corte"],
        url_origen=_texto(datos.get("url_origen")) or None,
    )


def corregir_ficha(
    ficha: FichaVersion, cambios: Mapping[str, object]
) -> tuple[FichaVersion, dict[str, str | None], dict[str, str | None]]:
    """Aplica una corrección y devuelve la ficha nueva con el antes y el después de lo que cambió.

    Un texto vacío deja vacío un campo opcional; la ficha corregida se valida completa.
    """
    ajenos = [campo for campo in cambios if campo not in CAMPOS_CORREGIBLES]
    if ajenos:
        raise ValueError(f"No se puede corregir: {', '.join(ajenos)} (ADR-041)")
    actual = ficha.como_dict()
    propuesta: dict[str, object] = dict(actual)
    for campo, valor in cambios.items():
        propuesta[campo] = _texto(valor) or None
    cambiados = [campo for campo in cambios if propuesta[campo] != actual[campo]]
    if not cambiados:
        raise ValueError("Corrección sin cambios: la ficha ya dice eso")
    nueva = validar_ficha(propuesta)
    despues = nueva.como_dict()
    return nueva, {c: actual[c] for c in cambiados}, {c: despues[c] for c in cambiados}
