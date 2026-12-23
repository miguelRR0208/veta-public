"""Unidad: las estimaciones de encuesta llegan a oro con su precisión y la cifra nacional va aparte (E13,
sesión 5).

Con lector y repositorio falsos (los de la prueba de E7). Cifras inventadas.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

import pytest

from veta.ingesta.aplicacion.consultas import FilaTabularLeida
from veta.territorial.aplicacion.consolidar_tabular import consolidar_tabular
from veta.territorial.aplicacion.consolidar_valores import (
    ConsolidacionImposible,
    FilaReferencia,
    IndicadorDeConjunto,
)
from veta.territorial.tests.unidad.test_e7_consolidar_tabular import LectorFalso, OperacionFalsa, RepoFalso

ANUAL = {"inicio": "2025-01-01", "fecha": "2025-12-31"}


@dataclass
class ReferenciasFalsas:
    guardadas: list[FilaReferencia] = field(default_factory=list)

    def guardar_referencias(self, filas: Sequence[FilaReferencia]) -> int:
        self.guardadas.extend(filas)
        return len(filas)


def _encuesta(fila: int, cvegeo: str, valor: str, cv: str) -> FilaTabularLeida:
    estimadores = {
        "cv": Decimal(cv),
        "error_estandar": Decimal("1.5"),
        "limite_inferior": Decimal(valor) - 3,
        "limite_superior": Decimal(valor) + 3,
    }
    return FilaTabularLeida(fila, cvegeo, "dato", Decimal(valor), None, dict(ANUAL), (), estimadores)


def _repo() -> RepoFalso:
    return RepoFalso(indicadores=[IndicadorDeConjunto(160, "dato", 7, frecuencia="bienal")])


def test_la_estimacion_llega_con_su_precision_y_sin_marca_de_censo() -> None:
    repo, referencias = _repo(), ReferenciasFalsas()
    filas = [_encuesta(1, "32", "22.4", "7.4"), _encuesta(2, "00", "40.4", "0.97")]
    total = consolidar_tabular(
        1, repo=repo, referencias=referencias, lector=LectorFalso(filas=filas), operacion=OperacionFalsa()
    )
    assert total == 1
    (estatal,) = repo.guardadas
    assert (estatal.territorio_id, estatal.periodo_etiqueta) == (32, "2025")
    assert estatal.valor.cv == Decimal("7.4") and estatal.valor.limite_superior == Decimal("25.4")
    assert "censo_completo" not in estatal.valor.marcas  # una encuesta tiene error de muestra
    (nacional,) = referencias.guardadas
    assert (nacional.indicador_id, nacional.periodo_etiqueta, nacional.valor.valor) == (
        160,
        "2025",
        Decimal("40.4"),
    )
    assert nacional.valor.error_estandar == Decimal("1.5")


@pytest.mark.parametrize(("cv", "baja"), [("29.99", False), ("30", True), ("41.2", True)])
def test_un_cv_de_30_o_mas_marca_precision_baja(cv: str, baja: bool) -> None:
    repo = _repo()
    lector = LectorFalso(filas=[_encuesta(1, "32", "10", cv)])
    consolidar_tabular(1, repo=repo, lector=lector, operacion=OperacionFalsa())
    assert ("precision_baja" in repo.guardadas[0].valor.marcas) is baja


def test_sin_donde_guardar_la_cifra_nacional_se_detiene_en_vez_de_perderla() -> None:
    filas = [_encuesta(1, "32", "22.4", "7.4"), _encuesta(2, "00", "40.4", "0.97")]
    with pytest.raises(ConsolidacionImposible, match="cifras nacionales"):
        consolidar_tabular(1, repo=_repo(), lector=LectorFalso(filas=filas))


def test_la_clave_nacional_no_cuenta_como_territorio() -> None:
    """«00» no existe en el catálogo: si contara como territorio, la versión se detendría."""
    repo, referencias = _repo(), ReferenciasFalsas()
    lector = LectorFalso(filas=[_encuesta(1, "00", "40", "1")])
    consolidar_tabular(1, repo=repo, referencias=referencias, lector=lector, operacion=OperacionFalsa())
    assert repo.guardadas == [] and len(referencias.guardadas) == 1


def test_un_trimestre_completo_lleva_su_etiqueta_y_nunca_se_suman() -> None:
    def trimestre(n: int, inicio: str, fin: str, valor: str) -> FilaTabularLeida:
        return FilaTabularLeida(n, "32", "dato", Decimal(valor), None, {"inicio": inicio, "fecha": fin})

    filas = [trimestre(1, "2026-01-01", "2026-03-31", "2.7"), trimestre(2, "2026-04-01", "2026-06-30", "2.5")]
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(166, "dato", 7, frecuencia="trimestral")])
    consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=filas), operacion=OperacionFalsa())
    assert {(f.periodo_etiqueta, f.valor.valor) for f in repo.guardadas} == {
        ("2026-T1", Decimal("2.7")),
        ("2026-T2", Decimal("2.5")),
    }


def test_un_periodo_que_no_es_un_trimestre_completo_se_detiene() -> None:
    fila = FilaTabularLeida(
        1, "32", "dato", Decimal(5), None, {"inicio": "2026-01-01", "fecha": "2026-06-30"}
    )
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(166, "dato", 7, frecuencia="trimestral")])
    with pytest.raises(ConsolidacionImposible, match="trimestre completo"):
        consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=[fila]))
