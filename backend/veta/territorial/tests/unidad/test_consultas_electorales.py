"""Unidad: consultas electorales para la API (E3, commit 10): mapa con leyenda por cuantiles, resultado de un
territorio en todas las elecciones, fuerza territorial por partido (con promedio simple) y por actor."""

from datetime import date
from decimal import Decimal

import pytest

from veta.territorial.aplicacion.consultas_electorales import (
    CandidaturaLeida,
    EleccionResumen,
    GeometriaClave,
    NoEncontrado,
    PartidoLeido,
    ResultadoLeido,
    fuerza_por_actor,
    fuerza_por_partido,
    mapa_electoral,
    porcentaje_de,
    resultado_territorial,
)


def _eleccion(id_: int, cargo: str, anio: int) -> EleccionResumen:
    return EleccionResumen(
        id=id_,
        cargo=cargo,
        cargo_nombre=cargo.capitalize(),
        anio=anio,
        proceso="2020-2021" if anio == 2021 else "2023-2024",
        fecha_jornada=date(anio, 6, 6),
        estimado_por_seccion=anio == 2021,
        partidos=(PartidoLeido("pan", "PAN"), PartidoLeido("pri", "PRI")),
        independientes=(),
        fuente="IEEZ",
        version_id=id_,
    )


def _resultado(eleccion: int, nivel: str, clave: str, **porcentajes: str) -> ResultadoLeido:
    return ResultadoLeido(
        eleccion_id=eleccion,
        nivel=nivel,
        clave=clave,
        municipio="32010" if nivel == "seccion" else None,
        estimado=False,
        total_votos=100,
        participacion=Decimal("0.5"),
        casillas=1,
        anuladas=0,
        actas_rp=0,
        marcadas=0,
        porcentajes={k: Decimal(v) for k, v in porcentajes.items()},
        votos={},
        primero=None,
        segundo=None,
        margen=None,
    )


class LectorFalso:
    def __init__(self) -> None:
        self.resultados_ = [
            _resultado(1, "municipio", "32010", pan="0.4", pri="0.3"),
            _resultado(1, "municipio", "32056", pan="0.1", pri="0.6"),
            _resultado(2, "municipio", "32010", pan="0.2"),
            _resultado(1, "seccion", "100", pan="0.5"),
            _resultado(1, "estado", "32", pan="0.3", pri="0.4"),
        ]

    def elecciones(self) -> list[EleccionResumen]:
        return [_eleccion(1, "gubernatura", 2021), _eleccion(2, "ayuntamiento", 2024)]

    def resultados(
        self,
        nivel: str,
        *,
        eleccion_id: int | None = None,
        clave: str | None = None,
        municipio: str | None = None,
    ) -> list[ResultadoLeido]:
        return [
            r
            for r in self.resultados_
            if r.nivel == nivel
            and (eleccion_id is None or r.eleccion_id == eleccion_id)
            and (clave is None or r.clave == clave)
            and (municipio is None or r.municipio == municipio)
        ]

    def geometria_municipios(self, detalle: int) -> list[GeometriaClave]:
        return [GeometriaClave("32010", "Fresnillo", "{}"), GeometriaClave("32056", "Zacatecas", "{}")]

    def geometria_secciones(self, municipio: str, detalle: int) -> list[GeometriaClave]:
        return [GeometriaClave("100", "Sección 100", "{}"), GeometriaClave("101", "Sección 101", "{}")]

    def nombre_territorio(self, nivel: str, clave: str) -> str | None:
        return {"32010": "Fresnillo", "32": "Zacatecas"}.get(clave)

    def nombres_municipios(self) -> dict[str, str]:
        return {"32010": "Fresnillo", "32056": "Zacatecas"}

    def actores_con_candidatura(self) -> list[tuple[str, str]]:
        return [("lalo", "Lalo")]

    def candidaturas_de_actor(self, actor: str) -> list[CandidaturaLeida]:
        return (
            [CandidaturaLeida(2, "municipio", "32010", ("pan",), None, "Candidatura")]
            if actor == "lalo"
            else []
        )


def test_porcentaje_de_varias_columnas() -> None:
    r = _resultado(1, "municipio", "x", pan="0.4", pri="0.3")
    assert porcentaje_de(r, ["pan", "pri"]) == Decimal("0.7")
    assert porcentaje_de(r, ["mc"]) is None  # no compitió


def test_mapa_por_municipio_y_por_seccion() -> None:
    mapa = mapa_electoral(1, ["pan"], None, 1, LectorFalso())
    assert [(z.clave, z.valor, z.clase) for z in mapa.zonas] == [
        ("32010", Decimal("0.4"), 1),
        ("32056", Decimal("0.1"), 0),
    ]
    assert mapa.eleccion.anio == 2021
    secciones = mapa_electoral(1, ["pan"], "32010", 1, LectorFalso())
    assert [(z.clave, z.valor) for z in secciones.zonas] == [("100", Decimal("0.5")), ("101", None)]
    with pytest.raises(NoEncontrado):
        mapa_electoral(9, ["pan"], None, 1, LectorFalso())


def test_resultado_de_un_territorio_en_cada_eleccion() -> None:
    resultado = resultado_territorial("municipio", "32010", LectorFalso())
    assert resultado.nombre == "Fresnillo"
    assert [(e.id, r.porcentajes["pan"] if r else None) for e, r in resultado.por_eleccion] == [
        (1, Decimal("0.4")),
        (2, Decimal("0.2")),
    ]
    with pytest.raises(NoEncontrado):
        resultado_territorial("municipio", "32999", LectorFalso())


def test_fuerza_por_partido_con_promedio_simple() -> None:
    fuerza = fuerza_por_partido(["pan"], LectorFalso())
    filas = {f.cvegeo: f for f in fuerza.filas}
    assert filas["32010"].valores == {1: Decimal("0.4"), 2: Decimal("0.2")}
    assert filas["32010"].promedio == Decimal("0.3")
    assert filas["32056"].valores == {1: Decimal("0.1"), 2: None}
    assert filas["32056"].promedio == Decimal("0.1")


def test_fuerza_por_actor() -> None:
    (fila,) = fuerza_por_actor("lalo", LectorFalso())
    assert (fila.eleccion.id, fila.demarcacion_nombre, fila.porcentaje) == (2, "Fresnillo", Decimal("0.2"))
    assert fuerza_por_actor("nadie", LectorFalso()) == []
