"""Punto de entrada de Django: reexporta los modelos de adaptadores/orm."""

from .adaptadores.orm.campana import AmbitoCampana, IndicadorMapa
from .adaptadores.orm.destacados import DatoCitable, Destacado
from .adaptadores.orm.electoral import (
    Candidatura,
    Casilla,
    Eleccion,
    ListaNominalSeccion,
    MarcoElectoral,
    OpcionBoleta,
    OpcionBoletaPartido,
    Partido,
    ResultadoCasilla,
    Seccion,
    SeccionCorrespondencia,
)
from .adaptadores.orm.estado import EstadoLectura, EstadoSerie, EstadoTarjeta, EstadoTema
from .adaptadores.orm.indicadores import Ambito, Indicador, Metodologia, Tema
from .adaptadores.orm.lectura_campana import (
    EscenarioAlianza,
    EscenarioResultado,
    PrioridadMunicipio,
    SegmentoTerritorio,
)
from .adaptadores.orm.lectura_electoral import ResultadoTerritorio
from .adaptadores.orm.territorio import (
    CruceEspacial,
    Entidad,
    EquivalenciaClave,
    Localidad,
    Municipio,
    Territorio,
    UnidadEspacial,
)
from .adaptadores.orm.valores import IndicadorReferencia, IndicadorValor

__all__ = [
    "Ambito",
    "AmbitoCampana",
    "Candidatura",
    "Casilla",
    "CruceEspacial",
    "DatoCitable",
    "Destacado",
    "Eleccion",
    "Entidad",
    "EquivalenciaClave",
    "EscenarioAlianza",
    "EscenarioResultado",
    "EstadoLectura",
    "EstadoSerie",
    "EstadoTarjeta",
    "EstadoTema",
    "Indicador",
    "IndicadorMapa",
    "IndicadorReferencia",
    "IndicadorValor",
    "ListaNominalSeccion",
    "Localidad",
    "MarcoElectoral",
    "Metodologia",
    "Municipio",
    "OpcionBoleta",
    "OpcionBoletaPartido",
    "Partido",
    "PrioridadMunicipio",
    "ResultadoCasilla",
    "ResultadoTerritorio",
    "Seccion",
    "SeccionCorrespondencia",
    "SegmentoTerritorio",
    "Tema",
    "Territorio",
    "UnidadEspacial",
]
