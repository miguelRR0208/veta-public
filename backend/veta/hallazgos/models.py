"""Punto de entrada de Django: reexporta los modelos de adaptadores/orm."""

from .adaptadores.orm.hallazgo import (
    ContrasteRevision,
    Hallazgo,
    HallazgoActor,
    HallazgoEvidencia,
    HallazgoMunicipio,
    HallazgoTema,
    Nota,
)

__all__ = [
    "ContrasteRevision",
    "Hallazgo",
    "HallazgoActor",
    "HallazgoEvidencia",
    "HallazgoMunicipio",
    "HallazgoTema",
    "Nota",
]
