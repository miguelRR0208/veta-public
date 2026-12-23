"""Punto de entrada de Django: reexporta los modelos de adaptadores/orm."""

from .adaptadores.orm.bronce import Conjunto, DominioBloqueado, Fuente, Revision, Version
from .adaptadores.orm.linaje import Linaje
from .adaptadores.orm.plata import Carga, Cuarentena, MarcaCalidad, Validacion
from .adaptadores.orm.plata_derfe import ListaNominalSeccionIne
from .adaptadores.orm.plata_eic2025 import TerritorioEic2025
from .adaptadores.orm.plata_ieez import ComputoCasillaIeez
from .adaptadores.orm.plata_ine import SeccionIne
from .adaptadores.orm.plata_iter2020 import LocalidadIter2020
from .adaptadores.orm.plata_mg2025 import EntidadMg2025, MunicipioMg2025
from .adaptadores.orm.plata_tabular import DatoTabular
from .adaptadores.orm.seguimiento import (
    DescargaAsistida,
    DiaInhabil,
    PlazoTransparencia,
    SolicitudTransparencia,
    TablaPdf,
)

__all__ = [
    "Carga",
    "ComputoCasillaIeez",
    "Conjunto",
    "Cuarentena",
    "DatoTabular",
    "DescargaAsistida",
    "DiaInhabil",
    "DominioBloqueado",
    "EntidadMg2025",
    "Fuente",
    "Linaje",
    "ListaNominalSeccionIne",
    "LocalidadIter2020",
    "MarcaCalidad",
    "MunicipioMg2025",
    "PlazoTransparencia",
    "Revision",
    "SeccionIne",
    "SolicitudTransparencia",
    "TablaPdf",
    "TerritorioEic2025",
    "Validacion",
    "Version",
]
