"""Unidad: resultado agregado de un territorio (votos repartidos, porcentajes, primero y segundo lugar,
participación y conteo de casillas) para las vistas de lectura de E3."""

from fractions import Fraction

from veta.territorial.dominio.agregacion import CasillaContada
from veta.territorial.dominio.boleta import leer_opcion
from veta.territorial.dominio.reparto import repartir
from veta.territorial.dominio.resultados import agregar


def _casilla(total: int | None = None, **votos: int) -> CasillaContada:
    reparto = repartir([(leer_opcion(c.replace("__", "-")), v) for c, v in votos.items()])
    return CasillaContada(
        reparto=reparto,
        total_votos=sum(votos.values()) if total is None else total,
        tipo="basica",
        lista_nominal=100,
    )


def test_porcentajes_ganador_y_participacion() -> None:
    casillas = [
        _casilla(PAN=30, PRI=10, PAN__PRI=8, MORENA=40, NULOS=2),
        _casilla(MORENA=20, PAN=5, NULOS=1, CAND_IND_1=4),
    ]
    resultado = agregar(casillas)
    assert resultado.total_votos == 120
    assert resultado.casillas == 2
    assert resultado.participacion == Fraction(120, 200)
    assert resultado.lista_nominal == 200  # C-23: la de las casillas que cuentan
    # PAN 30 + 6 (8 × 30/40) + 5 = 41; PRI 10 + 2 = 12; MORENA 60; nulos 3; independiente 4.
    assert resultado.reparto.por_partido == {"pan": 41, "pri": 12, "morena": 60}
    porcentajes = resultado.porcentajes()
    assert porcentajes["morena"] == Fraction(60, 120)
    assert porcentajes["CAND_IND_1"] == Fraction(4, 120)
    assert porcentajes["NULOS"] == Fraction(3, 120)
    assert resultado.primero_y_segundo() == ("morena", "pan", Fraction(60 - 41, 120))


def test_anuladas_rp_y_marcadas_se_cuentan_aparte() -> None:
    anulada = CasillaContada(repartir([]), 0, "contigua", anulada=True, lista_nominal=500)
    rp = CasillaContada(repartir([(leer_opcion("PAN"), 9)]), 9, "especial", principio="rp")
    marcada = CasillaContada(repartir([(leer_opcion("PAN"), 3)]), 4, "basica", lista_nominal=10, marcada=True)
    resultado = agregar([anulada, rp, marcada])
    assert (resultado.casillas, resultado.anuladas, resultado.actas_rp, resultado.marcadas) == (1, 1, 1, 1)
    assert resultado.total_votos == 4  # solo la que cuenta, con el total publicado
    assert resultado.participacion == Fraction(4, 10)
    assert resultado.lista_nominal == 10  # ni la anulada ni la especial de RP


def test_sin_votos() -> None:
    resultado = agregar([])
    assert resultado.porcentajes() == {}
    assert resultado.primero_y_segundo() == (None, None, None)
    assert resultado.participacion is None
    assert resultado.lista_nominal is None
