"""Unidad: consultas del tablero de Panorama con un lector falso (sin base de datos)."""

from dataclasses import replace
from decimal import Decimal

import pytest

from veta.territorial.aplicacion import tablero as t
from veta.territorial.aplicacion.consultas_lectura import NoEncontrado
from veta.territorial.puertos.lectura import CifraLeida, TerritorioResumen
from veta.territorial.tests.unidad.test_consultas_lectura import LectorFalso, _cifra

D = Decimal
IND = "I-050.B"


def _en(
    cifra: CifraLeida, periodo: str, valor: str, metodologia: str = "EIC-2025", **otros: object
) -> CifraLeida:
    return replace(cifra, periodo=periodo, valor=D(valor), metodologia_version=metodologia, **otros)  # type: ignore[arg-type]


class LectorTablero(LectorFalso):
    def buscar_territorios(
        self, nombre: str | None, clave: str | None, limite: int
    ) -> list[TerritorioResumen]:
        return [
            TerritorioResumen("32", "Zacatecas", "entidad", None),
            TerritorioResumen("32001", "Uno", "municipio", "32"),
            TerritorioResumen("32002", "Dos", "municipio", "32"),
        ]


def _lector() -> LectorTablero:
    base1, base2 = _cifra(IND, "32001", "10"), _cifra(IND, "32002", "20", valor_id=2)
    estatal = replace(_cifra(IND, "32", "15", valor_id=3), nivel="entidad")
    historicas = [
        _en(base1, "2015", "5", "Censo"),  # otra metodología: no se une a la serie
        _en(base1, "2020", "8"),
        _en(base1, "2025", "10"),
        _en(base2, "2025", "20"),
        _en(estatal, "2020", "12"),
        _en(estatal, "2025", "15"),
    ]
    lector = LectorTablero(cifras=historicas)
    return lector


def test_indicador_en_todos_los_municipios_con_nombre_y_sin_la_entidad() -> None:
    lector = _lector()
    lector.cifras_de_indicador = lambda indicador, nivel: [  # type: ignore[method-assign]
        c for c in lector.cifras if c.periodo == "2025" and c.nivel == nivel
    ]
    r = t.indicador_por_municipios(IND, lector)
    assert [(m.cvegeo, m.nombre) for m in r.municipios] == [("32001", "Uno"), ("32002", "Dos")]
    assert [m.cifra.valor if m.cifra else None for m in r.municipios] == [D(10), D(20)]
    assert r.periodo == "2025" and r.fuente == "INEGI"
    assert all(m.serie is None for m in r.municipios)


def test_con_series_solo_une_periodos_de_la_metodologia_vigente() -> None:
    lector = _lector()
    lector.cifras_de_indicador = lambda indicador, nivel: [  # type: ignore[method-assign]
        c for c in lector.cifras if c.periodo == "2025" and c.nivel == nivel
    ]
    r = t.indicador_por_municipios(IND, lector, con_series=True)
    uno = r.municipios[0].serie
    assert uno is not None
    assert [(p.periodo, p.valor) for p in uno.puntos] == [("2020", D(8)), ("2025", D(10))]
    assert uno.periodos_omitidos == 1
    assert r.serie_estatal is not None
    assert [(p.periodo, p.valor) for p in r.serie_estatal.puntos] == [("2020", D(12)), ("2025", D(15))]


def test_los_municipios_sin_la_entidad() -> None:
    assert [m.cvegeo for m in t.municipios(_lector())] == ["32001", "32002"]


def test_solo_los_indicadores_con_cifra_municipal() -> None:
    assert t.indicadores_municipales(_lector()) == [IND]


def test_indicador_inexistente() -> None:
    with pytest.raises(NoEncontrado):
        t.indicador_por_municipios("I-999.X", _lector())


def test_series_de_un_territorio_en_orden_cronologico_con_el_estatal() -> None:
    lector = _lector()
    # El puerto entrega del más reciente al más antiguo dentro de cada indicador.
    lector.cifras_historicas_de_territorio = lambda cvegeo: [  # type: ignore[method-assign]
        c for c in reversed(lector.cifras) if c.cvegeo == cvegeo
    ]
    series = t.series_de_territorio("32001", [IND, IND, "I-047.C"], lector)
    assert len(series) == 1  # repetido una vez; I-047.C sin cifras en el territorio se omite
    serie = series[0].serie
    assert [(p.periodo, p.valor, p.valor_estatal) for p in serie.puntos] == [
        ("2020", D(8), D(50)),
        ("2025", D(10), D(50)),
    ]
    assert serie.periodos_omitidos == 1


@pytest.mark.parametrize(
    ("claves", "error"),
    [([], ValueError), (["I-050.B"] * 13, ValueError), (["I-999.X"], NoEncontrado)],
)
def test_series_con_pedido_invalido(claves: list[str], error: type[Exception]) -> None:
    with pytest.raises(error):
        t.series_de_territorio("32001", claves, _lector())


def test_series_de_territorio_inexistente() -> None:
    with pytest.raises(NoEncontrado):
        t.series_de_territorio("99999", [IND], _lector())
