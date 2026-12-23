"""Nombres de los municipios del catálogo territorial (E10, sesión 2; patrón de ADR-039).

Otros módulos (la captura del discurso en `entorno`) los usan para ofrecer y validar municipios sin leer las
tablas de territorial. `TerritorialConfig.ready()` conecta la implementación del ORM.
"""

from typing import Protocol


class LectorMunicipios(Protocol):
    def nombres_municipios(self) -> dict[str, str]: ...


_lector: LectorMunicipios | None = None


def configurar(lector: LectorMunicipios | None) -> None:
    global _lector
    _lector = lector


def nombres_de_municipios(cve_ent: str | None = None) -> dict[str, str]:
    """`{cvegeo: nombre}` de los municipios (de una entidad, si se pide), ordenados por clave."""
    if _lector is None:
        raise RuntimeError("El lector de municipios no está configurado (TerritorialConfig.ready)")
    nombres = _lector.nombres_municipios()
    return {
        clave: nombres[clave] for clave in sorted(nombres) if cve_ent is None or clave.startswith(cve_ent)
    }
