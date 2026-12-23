"""Unidad: totales de una elección por municipio, distrito o estado desde las casillas de oro, con el
reparto de ADR-017 (para comprobar la carga contra los cómputos oficiales del IEEZ)."""

from fractions import Fraction

import pytest

from veta.territorial.aplicacion.totales_electorales import CasillaConVotos, totales
from veta.territorial.dominio.boleta import leer_opcion


def _casilla(municipio: str | None, distrito: int | None, **votos: int) -> CasillaConVotos:
    return CasillaConVotos(
        seccion=1,
        cvegeo_mun=municipio,
        distrito_local=distrito,
        tipo="basica",
        principio="mr",
        anulada=False,
        lista_nominal=100,
        total_votos=sum(votos.values()),
        votos=[(leer_opcion(c), v) for c, v in votos.items()],
    )


class LectorFalso:
    def __init__(self, casillas: list[CasillaConVotos]) -> None:
        self.casillas = casillas
        self.pedido: tuple[str, int] | None = None

    def casillas_con_votos(self, cargo: str, anio: int) -> list[CasillaConVotos]:
        self.pedido = (cargo, anio)
        return self.casillas


def test_por_municipio_con_reparto_en_partes_iguales() -> None:
    # Guadalupe 2021: PAN 6,380 = 6,006 + 892/3 + 134/2 + 20/2 (partes iguales, como el cómputo oficial).
    casillas = [
        _casilla("32017", 3, PAN=6006, PRI=10, PRD=10, **{"PAN-PRI-PRD": 892, "PAN-PRI": 134, "PAN-PRD": 20})
    ]
    lector = LectorFalso(casillas)
    resultado = totales("ayuntamiento", 2021, "municipio", "iguales", lector)
    assert lector.pedido == ("ayuntamiento", 2021)
    assert resultado["32017"].por_partido["pan"] == Fraction(6006) + Fraction(892, 3) + 67 + 10


def test_por_distrito_y_estado() -> None:
    casillas = [
        _casilla("32010", 6, PAN=3, NULOS=1),
        _casilla("32010", 7, PAN=4),
        _casilla(None, 7, PAN=2),  # voto anticipado de diputaciones: sin municipio
    ]
    por_distrito = totales("diputacion_local", 2024, "distrito", "proporcional", LectorFalso(casillas))
    assert {d: r.total() for d, r in por_distrito.items()} == {"6": 4, "7": 6}
    estado = totales("diputacion_local", 2024, "estado", "proporcional", LectorFalso(casillas))
    assert estado["32"].total() == 10
    assert estado["32"].otros == {"NULOS": 1}


def test_nivel_desconocido() -> None:
    with pytest.raises(ValueError, match="seccion"):
        totales("ayuntamiento", 2021, "seccion", "iguales", LectorFalso([]))
