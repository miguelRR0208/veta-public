"""Unidad: siembra y validación de los indicadores de la demanda (E11, sesión 2) con un repositorio falso."""

from collections.abc import Iterable
from typing import Any

import pytest

from veta.gira.aplicacion import indicadores_demanda as casos
from veta.plataforma.aplicacion import operacion


class RepoFalso:
    def __init__(self, existentes: set[tuple[str, str]] | None = None) -> None:
        self.guardados: set[tuple[str, str]] = set(existentes or ())

    def temas(self) -> set[str]:
        return {"agua", "seguridad"}

    def sentidos(self) -> dict[str, str]:
        return {"I-050.A": "mas_es_mejor", "I-047.S": "mas_es_peor", "I-001.N": "neutro"}

    def pares(self, campana_id: int) -> set[tuple[str, str]]:
        return set(self.guardados)

    def crear(self, campana_id: int, pares: Iterable[tuple[str, str]], usuario_id: int | None) -> int:
        nuevos = set(pares)
        self.guardados |= nuevos
        return len(nuevos)


@pytest.fixture(autouse=True)
def sin_bitacora(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    entradas: list[dict[str, Any]] = []
    monkeypatch.setattr(operacion, "registrar_en_bitacora", lambda accion, **k: entradas.append({accion: k}))
    return entradas


def test_siembra_lo_valido_y_avisa_lo_demas(sin_bitacora: list[dict[str, Any]]) -> None:
    repo = RepoFalso()
    pares = [("agua", "I-050.A"), ("seguridad", "I-047.S"), ("campo", "I-050.A"), ("agua", "I-999"),
             ("agua", "I-001.N")]  # fmt: skip
    creados, avisos = casos.sembrar(1, pares, repo)
    assert creados == 2 and repo.guardados == {("agua", "I-050.A"), ("seguridad", "I-047.S")}
    assert len(avisos) == 3 and any("neutro" in a for a in avisos)
    assert len(sin_bitacora) == 1


def test_no_siembra_si_la_campana_ya_tiene_indicadores() -> None:
    repo = RepoFalso({("agua", "I-050.A")})
    assert casos.sembrar(1, [("seguridad", "I-047.S")], repo)[0] == 0
    assert repo.guardados == {("agua", "I-050.A")}


@pytest.mark.parametrize(
    ("tema", "indicador", "mensaje"),
    [("campo", "I-050.A", "tema"), ("agua", "I-999", "catálogo"), ("agua", "I-001.N", "neutro")],
)
def test_validar(tema: str, indicador: str, mensaje: str) -> None:
    with pytest.raises(casos.DemandaInvalida, match=mensaje):
        casos.validar(tema, indicador, RepoFalso())
