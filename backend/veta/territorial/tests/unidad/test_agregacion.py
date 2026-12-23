"""Unidad: agregación de casilla a sección, municipio y estado, y participación."""

from fractions import Fraction

from veta.territorial.dominio.agregacion import (
    CasillaContada,
    estatal,
    participacion,
    por_distrito,
    por_municipio,
    por_seccion,
)
from veta.territorial.dominio.boleta import leer_opcion
from veta.territorial.dominio.reparto import Reparto, repartir


def _reparto(**votos: int) -> Reparto:
    return repartir([(leer_opcion(columna), cantidad) for columna, cantidad in votos.items()])


def _casilla(seccion: int | None, municipio: str | None, pan: int, **extra: object) -> CasillaContada:
    datos: dict[str, object] = {
        "reparto": _reparto(PAN=pan),
        "total_votos": pan,
        "tipo": "basica",
        "seccion": seccion,
        "municipio": municipio,
        **extra,
    }
    return CasillaContada(**datos)  # type: ignore[arg-type]


def test_se_reparte_por_casilla_y_despues_se_suma() -> None:
    a = CasillaContada(_reparto(PAN=9, PRI=1, PAN_PRI=10), 20, "basica", seccion=1, municipio="32010")
    b = CasillaContada(_reparto(PAN=1, PRI=1, PAN_PRI=10), 12, "contigua", seccion=1, municipio="32010")
    assert por_seccion([a, b])[1].por_partido == {"pan": 24, "pri": 8}
    # Sumar primero y repartir después daría otra cosa (PAN 10 y PRI 2 sobre 20 votos de la combinación).
    assert _reparto(PAN=10, PRI=2, PAN_PRI=20).por_partido["pan"] == Fraction(80, 3)


def test_que_cuenta_en_cada_nivel() -> None:
    casillas = [
        _casilla(1, "32010", 10),
        _casilla(1, "32010", 5, tipo="contigua"),
        _casilla(2, "32010", 7),
        # Acta de RP de una especial: fuera de todos los niveles.
        _casilla(2, "32010", 100, tipo="especial", principio="rp"),
        # Anulada por el tribunal: sin votos en ningún nivel.
        _casilla(2, "32010", 50, anulada=True),
        # Voto anticipado y sección fuera del marco: cuentan en el municipio, no en la sección.
        _casilla(None, "32010", 3, tipo="voto_anticipado"),
        _casilla(None, "32056", 4),
        # VOTOMEX: solo cuenta en el estado.
        _casilla(None, None, 2, tipo="extranjero"),
    ]
    assert {s: r.total() for s, r in por_seccion(casillas).items()} == {1: 15, 2: 7}
    assert {m: r.total() for m, r in por_municipio(casillas).items()} == {"32010": 25, "32056": 4}
    assert estatal(casillas).total() == 31


def test_estado_sin_casillas() -> None:
    assert estatal([]) == Reparto()


def test_participacion_sin_especiales() -> None:
    casillas = [
        _casilla(1, "32010", 300, lista_nominal=600),
        _casilla(1, "32010", 150, tipo="contigua", lista_nominal=600),
        # Especial: sus electores no están en su lista nominal.
        _casilla(1, "32010", 400, tipo="especial", lista_nominal=0),
        _casilla(1, "32010", 80, tipo="especial", principio="rp", lista_nominal=0),
        # Anulada y sin lista nominal publicada: fuera.
        _casilla(1, "32010", 0, anulada=True, lista_nominal=500),
        _casilla(1, "32010", 20, tipo="voto_anticipado", lista_nominal=None),
    ]
    assert participacion(casillas) == Fraction(450, 1200)


def test_participacion_sin_lista_nominal() -> None:
    assert participacion([_casilla(1, "32010", 10)]) is None


def test_por_distrito_local() -> None:
    a = _casilla(1, "32010", 3, distrito_local=6)
    b = _casilla(2, "32010", 4, distrito_local=7)
    voto_anticipado = _casilla(None, None, 2, distrito_local=7, tipo="voto_anticipado")
    rp = _casilla(2, "32010", 9, distrito_local=7, principio="rp")
    sin_distrito = _casilla(3, "32010", 5)
    grupos = por_distrito([a, b, voto_anticipado, rp, sin_distrito])
    assert {d: r.por_partido["pan"] for d, r in grupos.items()} == {6: 3, 7: 6}
