"""Lectura de la evidencia y del discurso de un municipio (patrón de ADR-039).

`hallazgos` y la API necesitan ubicar un id de evidencia, abrirla hasta su documento y su párrafo, y contar
lo que se dice de un municipio. Los demás módulos usan estas funciones y nunca las tablas de `entorno`.
`EntornoConfig.ready()` conecta la implementación del ORM.
"""

import re
from collections.abc import Collection
from typing import Protocol

from veta.entorno.puertos.evidencia import (
    TIPOS_DE_ENTORNO,
    ActorLeido,
    DiscursoMunicipio,
    DocumentoLeido,
    EvidenciaLeida,
    FragmentoLeido,
    Ubicacion,
)

__all__ = [
    "TIPOS_DE_ENTORNO",
    "ActorLeido",
    "ClaveNoValida",
    "DiscursoMunicipio",
    "DocumentoLeido",
    "EvidenciaLeida",
    "FragmentoLeido",
    "LectorEntorno",
    "NoEncontrado",
    "Ubicacion",
    "configurar",
    "discurso_del_municipio",
    "leer_documento",
    "leer_evidencia",
    "temas_de_discurso",
    "ubicar_evidencia",
]

LIMITE_RECIENTES = 40
_CVEGEO = re.compile(r"\d{5}")


class NoEncontrado(LookupError):
    pass


class ClaveNoValida(ValueError):
    pass


class LectorEntorno(Protocol):
    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]: ...

    def temas(self) -> dict[str, int]: ...

    def evidencia(self, tipo: str, clave: str) -> EvidenciaLeida | None: ...

    def documento(self, doc_id: str) -> DocumentoLeido | None: ...

    def discurso_municipio(self, cvegeo: str, limite: int) -> DiscursoMunicipio: ...


_lector: LectorEntorno | None = None


def configurar(lector: LectorEntorno | None) -> None:
    global _lector
    _lector = lector


def _actual(lector: LectorEntorno | None) -> LectorEntorno:
    if lector is not None:
        return lector
    if _lector is None:
        raise RuntimeError(
            "Lectura de entorno sin configurar: EntornoConfig.ready() debe llamar a configurar()"
        )
    return _lector


def ubicar_evidencia(
    ids: Collection[str], *, lector: LectorEntorno | None = None
) -> dict[str, list[Ubicacion]]:
    """Cada id con las tablas de hechos de `entorno` donde existe (vigente). Lo que no existe no aparece."""
    salida: dict[str, list[Ubicacion]] = {}
    if ids:
        for u in _actual(lector).ubicar(ids):
            salida.setdefault(u.clave, []).append(u)
    return salida


def temas_de_discurso(*, lector: LectorEntorno | None = None) -> dict[str, int]:
    return _actual(lector).temas()


def leer_evidencia(tipo: str, clave: str, *, lector: LectorEntorno | None = None) -> EvidenciaLeida:
    if tipo not in TIPOS_DE_ENTORNO:
        raise NoEncontrado(f"«{tipo}» no es un tipo de evidencia de entorno")
    evidencia = _actual(lector).evidencia(tipo, clave)
    if evidencia is None:
        raise NoEncontrado(f"No existe la evidencia {tipo} «{clave}»")
    return evidencia


def leer_documento(doc_id: str, *, lector: LectorEntorno | None = None) -> DocumentoLeido | None:
    return _actual(lector).documento(doc_id)


def discurso_del_municipio(
    cvegeo: str, *, limite: int = LIMITE_RECIENTES, lector: LectorEntorno | None = None
) -> DiscursoMunicipio:
    if not _CVEGEO.fullmatch(cvegeo):
        raise ClaveNoValida(f"«{cvegeo}» no es una clave de municipio de cinco dígitos")
    return _actual(lector).discurso_municipio(cvegeo, limite)
