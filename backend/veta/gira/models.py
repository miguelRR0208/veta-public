"""Punto de entrada de Django: reexporta los modelos de adaptadores/orm."""

from .adaptadores.orm.cobertura import CoberturaMunicipio
from .adaptadores.orm.demanda import IndicadorDemanda
from .adaptadores.orm.eventos import Evento, EventoActor, EventoCambio

__all__ = ["CoberturaMunicipio", "Evento", "EventoActor", "EventoCambio", "IndicadorDemanda"]
