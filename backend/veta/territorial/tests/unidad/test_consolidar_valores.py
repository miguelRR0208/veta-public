"""Unidad: consolidar los valores de la EIC 2025 en el registro canónico (IC-14), con falsos.

Se detiene sin escribir nada si falta la fecha de corte, si el universo de municipios no está completo
(RT-03) o si una variable del catálogo no viene en el archivo.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import TerritorioEicLeido
from veta.territorial.aplicacion.consolidar_valores import (
    ConsolidacionImposible,
    FilaValor,
    IndicadorDeConjunto,
    Operacion,
    consolidar_valores_eic,
)

ESTIMADORES = {
    "valor": "75.74",
    "error_estandar": "0.25",
    "limite_inferior": "75.33",
    "limite_superior": "76.16",
    "cv": "31",
}


def _territorio(cvegeo: str, nivel: str, variables: Sequence[str] = ("PCN_VPH_INTER",)) -> TerritorioEicLeido:
    return TerritorioEicLeido(
        cvegeo=cvegeo,
        nivel=nivel,
        censo_completo=cvegeo == "32002",
        muestra_insuficiente=False,
        valores={v: dict(ESTIMADORES) for v in variables},
        marcas={"PCN_VPH_INTER": ["precision_baja"]},
    )


@dataclass
class LectorFalso:
    es_eic: bool = True
    corte: date | None = date(2025, 10, 15)
    territorios: list[TerritorioEicLeido] = field(
        default_factory=lambda: [
            _territorio("32", "entidad"),
            _territorio("32001", "municipio"),
            _territorio("32002", "municipio"),
        ]
    )

    def es_eic2025(self, version_id: int) -> bool:
        return self.es_eic

    def fecha_corte(self, version_id: int) -> date | None:
        return self.corte

    def conjunto_de_version(self, version_id: int) -> int:
        return 3

    def territorios_eic(self, version_id: int) -> list[TerritorioEicLeido]:
        return self.territorios


@dataclass
class RepoFalso:
    municipios: set[str] = field(default_factory=lambda: {"32001", "32002"})
    por_clave: dict[str, IndicadorDeConjunto] = field(default_factory=dict)
    guardadas: list[FilaValor] = field(default_factory=list)

    def indicadores_del_conjunto(self, conjunto_id: int, fecha: date) -> list[IndicadorDeConjunto]:
        return [IndicadorDeConjunto(indicador_id=10, variable="PCN_VPH_INTER", metodologia_id=20)]

    def indicador_por_clave(self, clave_catalogo: str, fecha: date) -> IndicadorDeConjunto | None:
        return self.por_clave.get(clave_catalogo)

    def territorios(self, claves: set[str]) -> dict[str, int]:
        conocidos = {"32": 1, **{m: 100 + int(m[2:]) for m in self.municipios}}
        return {c: conocidos[c] for c in claves if c in conocidos}

    def municipios_de(self, entidades: set[str]) -> set[str]:
        return {m for m in self.municipios if m[:2] in entidades}

    def guardar_valores(self, filas: Sequence[FilaValor]) -> int:
        self.guardadas.extend(filas)
        return len(filas)


class OperacionFalsa(Operacion):
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def _consolidar(lector: LectorFalso, repo: RepoFalso, operacion: OperacionFalsa | None = None) -> int | None:
    return consolidar_valores_eic(7, lector=lector, repo=repo, operacion=operacion or OperacionFalsa())


def test_un_valor_por_indicador_y_territorio_con_sus_marcas() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()

    total = _consolidar(LectorFalso(), repo, operacion)

    assert total == 3
    censado = next(f for f in repo.guardadas if f.territorio_id == 102)
    assert (censado.indicador_id, censado.metodologia_id, censado.periodo_etiqueta) == (10, 20, "2025")
    assert censado.valor.marcas == ("precision_baja", "censo_completo")
    assert censado.version_id == 7
    (evento,) = operacion.eventos
    assert (evento.nombre, evento.carga) == ("oro.indicadores_actualizados", {"version_id": 7, "valores": 3})


def test_una_version_que_no_es_de_la_eic_se_ignora() -> None:
    repo = RepoFalso()
    assert _consolidar(LectorFalso(es_eic=False), repo) is None
    assert repo.guardadas == []


def test_sin_fecha_de_corte_no_se_consolida() -> None:
    with pytest.raises(ConsolidacionImposible, match="corregir_ficha"):
        _consolidar(LectorFalso(corte=None), RepoFalso())


def test_si_falta_un_municipio_del_catalogo_no_se_escribe_nada() -> None:
    repo = RepoFalso(municipios={"32001", "32002", "32003"})
    with pytest.raises(ConsolidacionImposible, match="32003"):
        _consolidar(LectorFalso(), repo)
    assert repo.guardadas == []


def test_un_territorio_que_no_esta_en_el_catalogo_detiene() -> None:
    lector = LectorFalso()
    lector.territorios.append(_territorio("32099", "municipio"))
    with pytest.raises(ConsolidacionImposible, match="32099"):
        _consolidar(lector, RepoFalso())


def test_una_variable_del_catalogo_que_no_viene_detiene() -> None:
    lector = LectorFalso(territorios=[_territorio("32", "entidad", variables=("POBTOT",))])
    with pytest.raises(ConsolidacionImposible, match="PCN_VPH_INTER"):
        _consolidar(lector, RepoFalso(municipios=set()))
