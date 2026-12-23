"""E8, sesión 1: ficha sin calificación, saldo, series por escenario y candidato contra partido
(dominio puro)."""

from datetime import date
from decimal import Decimal

import pytest

from veta.entorno.dominio import encuestas as e

GRUPOS = {
    "intencion_bruta": "candidato",
    "intencion_efectiva": "candidato",
    "preferencia_partido": "partido",
    "conocimiento": "opinion",
    "opinion_buena": "opinion",
    "opinion_mala": "opinion",
    "saldo_publicado": "opinion",
    "principal_problema": "otra",
}


def _ficha(clave: str = "enc_a", **cambios: object) -> e.FichaEncuesta:
    base: dict[str, object] = {
        "clave": clave, "casa": "Casa", "cliente": None, "levantamiento_inicio": date(2026, 9, 1),
        "levantamiento_fin": date(2026, 9, 3), "fecha_publicacion": date(2026, 9, 5), "muestra": 1000,
        "metodo": "vivienda", "margen_error": Decimal("3.1"), "registrada_ante": "ieez",
        "metodologia_publica": True, "coincide_medio": "si", "medio_propio": False,
    }  # fmt: skip
    return e.FichaEncuesta(**{**base, **cambios})  # type: ignore[arg-type]


def _r(encuesta: str, escenario: str, actor: str, metrica: str, valor: str) -> e.Resultado:
    return e.Resultado(encuesta, escenario, actor, metrica, Decimal(valor))


def test_ficha_completa_sin_avisos() -> None:
    assert e.avisos(_ficha()) == ()


def test_avisos_dicen_lo_que_falta_sin_calificar() -> None:
    f = _ficha(
        margen_error=None, levantamiento_inicio=None, levantamiento_fin=None, muestra=None, metodo=None,
        metodologia_publica=False, registrada_ante="por_verificar", coincide_medio="no", medio_propio=True,
    )  # fmt: skip
    assert e.avisos(f) == (
        "sin_margen", "fecha_de_publicacion", "sin_muestra", "sin_metodo", "metodologia_no_publica",
        "registro_por_verificar", "no_coincide_con_fuente", "medio_propio",
    )  # fmt: skip
    assert all(a in e.AVISOS for a in e.avisos(f))
    assert "sin_fecha" in e.avisos(
        _ficha(levantamiento_inicio=None, levantamiento_fin=None, fecha_publicacion=None)
    )


def test_fecha_de_serie_usa_el_levantamiento_y_si_no_la_publicacion() -> None:
    f = _ficha()
    assert e.fecha_de_serie(f) == (f.levantamiento_fin, "levantamiento")
    g = _ficha(levantamiento_inicio=None, levantamiento_fin=None)
    assert e.fecha_de_serie(g) == (g.fecha_publicacion, "publicacion")


def test_saldo_calculado_y_publicado_solo_sin_desglose() -> None:
    rs = [
        _r("enc_a", "evaluacion", "lalo", "opinion_buena", "62"),
        _r("enc_a", "evaluacion", "lalo", "opinion_mala", "14"),
        _r("enc_a", "evaluacion", "lalo", "saldo_publicado", "40"),  # hay desglose: no se usa
        _r("enc_b", "opinion", "lalo", "saldo_publicado", "15"),
        _r("enc_b", "opinion", "villegas", "opinion_buena", "30"),  # sin mala: no hay saldo
    ]
    s = {(x.encuesta, x.actor): x for x in e.saldos(rs)}
    assert set(s) == {("enc_a", "lalo"), ("enc_b", "lalo")}
    assert (s[("enc_a", "lalo")].valor, s[("enc_a", "lalo")].origen) == (
        rs[0].valor - rs[1].valor,
        "calculado",
    )
    assert (s[("enc_b", "lalo")].valor, s[("enc_b", "lalo")].origen) == (rs[3].valor, "publicado")


def test_metrica_repetida_en_un_escenario_es_error() -> None:
    with pytest.raises(ValueError, match="dos veces"):
        e.saldos(
            [_r("enc_a", "x", "lalo", "opinion_buena", "1"), _r("enc_a", "x", "lalo", "opinion_buena", "2")]
        )


def test_series_no_mezclan_escenarios_ni_candidato_con_partido() -> None:
    fichas = {"enc_a": _ficha("enc_a"), "enc_b": _ficha("enc_b", levantamiento_fin=date(2026, 10, 3))}
    rs = [
        _r("enc_a", "sin_renteria", "lalo", "intencion_bruta", "25"),
        _r("enc_a", "con_renteria", "lalo", "intencion_bruta", "20"),
        _r("enc_b", "sin_renteria", "lalo", "intencion_bruta", "27"),
        _r("enc_a", "partidos", "pri", "preferencia_partido", "15"),
        _r("enc_a", "problemas", "seguridad", "principal_problema", "40"),
    ]
    ss = e.series(e.puntos(rs, fichas, GRUPOS))
    assert set(ss) == {
        ("candidato", "con_renteria", "intencion_bruta", "lalo"),
        ("candidato", "sin_renteria", "intencion_bruta", "lalo"),
        ("partido", "partidos", "preferencia_partido", "pri"),
    }
    assert [p.encuesta for p in ss[("candidato", "sin_renteria", "intencion_bruta", "lalo")]] == [
        "enc_a",
        "enc_b",
    ]


def test_banda_con_margen_publicado_y_sin_banda_si_no_hay() -> None:
    con, sin = _ficha("enc_a"), _ficha("enc_b", margen_error=None)
    rs = [
        _r("enc_a", "x", "lalo", "intencion_bruta", "1.5"),
        _r("enc_b", "x", "lalo", "intencion_bruta", "25"),
    ]
    p = {x.encuesta: x for x in e.puntos(rs, {"enc_a": con, "enc_b": sin}, GRUPOS)}
    assert con.margen_error is not None
    assert (p["enc_a"].inferior, p["enc_a"].superior) == (Decimal(0), rs[0].valor + con.margen_error)
    assert (p["enc_b"].margen, p["enc_b"].inferior, p["enc_b"].superior) == (None, None, None)


def test_el_saldo_entra_a_la_tendencia_sin_banda() -> None:
    rs = [_r("enc_a", "ev", "lalo", "opinion_buena", "62"), _r("enc_a", "ev", "lalo", "opinion_mala", "14")]
    saldo = [p for p in e.puntos(rs, {"enc_a": _ficha()}, GRUPOS) if p.metrica == e.SALDO]
    assert len(saldo) == 1 and saldo[0].margen is None and saldo[0].origen == "calculado"


def test_sin_fecha_no_entra_a_la_tendencia() -> None:
    f = _ficha(levantamiento_inicio=None, levantamiento_fin=None, fecha_publicacion=None)
    assert e.series(e.puntos([_r("enc_a", "x", "lalo", "intencion_bruta", "20")], {"enc_a": f}, GRUPOS)) == {}


def _comparar(
    rs: list[e.Resultado],
    fichas: dict[str, e.FichaEncuesta],
    postulaciones: dict[tuple[str, str, str], str] | None = None,
    vinculos: dict[str, list[str]] | None = None,
    contendientes: tuple[str, ...] = (),
) -> e.CandidatoContraPartido:
    v = {"lalo": ["pri"]} if vinculos is None else vinculos
    return e.candidato_contra_partido(
        rs, fichas, GRUPOS, postulaciones or {}, lambda actor, _f: v.get(actor, []), contendientes
    )


def test_candidato_contra_partido_en_la_misma_encuesta() -> None:
    fichas = {"enc_a": _ficha("enc_a"), "enc_b": _ficha("enc_b")}
    rs = [
        _r("enc_a", "sin_renteria", "lalo", "intencion_bruta", "25"),
        _r("enc_a", "con_renteria", "lalo", "intencion_bruta", "20"),
        _r("enc_a", "partidos", "pri", "preferencia_partido", "12"),
        _r("enc_b", "partidos", "pri", "preferencia_partido", "30"),  # otra encuesta: no se cruza
        _r("enc_a", "sin_renteria", "no_sabe", "intencion_bruta", "18"),  # opción sin partido: no se informa
    ]
    c = _comparar(rs, fichas)
    assert [(d.escenario, d.diferencia, d.contra) for d in c.diferencias] == [
        ("con_renteria", rs[1].valor - rs[2].valor, e.CONTRA_PARTIDO),
        ("sin_renteria", rs[0].valor - rs[2].valor, e.CONTRA_PARTIDO),
    ]
    assert {d.encuesta for d in c.diferencias} == {"enc_a"}
    assert c.no_comparables == ()


def test_candidato_contra_partido_solo_con_intencion_bruta() -> None:
    """Caso de una encuesta con bruta 22 y efectiva 28 en el mismo escenario; la preferencia por partido es
    sobre el total. Solo se compara la bruta: una diferencia por escenario y partido, sin claves repetidas."""
    rs = [
        _r("enc_a", "sin_renteria", "lalo", "intencion_bruta", "22"),
        _r("enc_a", "sin_renteria", "lalo", "intencion_efectiva", "28"),
        _r("enc_a", "partidos", "pri", "preferencia_partido", "17"),
    ]
    ds = _comparar(rs, {"enc_a": _ficha("enc_a")}).diferencias
    assert [(d.metrica, d.diferencia) for d in ds] == [("intencion_bruta", Decimal("5"))]


def test_sin_intencion_bruta_no_hay_candidato_contra_partido() -> None:
    rs = [
        _r("enc_a", "sin_renteria", "lalo", "intencion_efectiva", "28"),
        _r("enc_a", "partidos", "pri", "preferencia_partido", "17"),
    ]
    assert _comparar(rs, {"enc_a": _ficha("enc_a")}).diferencias == ()


def test_si_la_encuesta_plantea_una_coalicion_se_compara_contra_ella_y_nada_mas() -> None:
    """Sesión 9: con coalición publicada, contra la coalición; con coalición sin preferencia publicada, no se
    compara (ni contra su partido ni sumando partidos)."""
    rs = [
        _r("enc_a", "con_renteria", "lalo", "intencion_bruta", "25"),  # en coalición pri_pan: no publicada
        _r("enc_a", "sin_renteria", "lalo", "intencion_bruta", "22"),  # la encuesta lo plantea solo
        _r("enc_a", "sin_renteria", "ortega", "intencion_bruta", "17.9"),  # en coalición publicada
        _r("enc_a", "partidos", "pri", "preferencia_partido", "17"),
        _r("enc_a", "partidos", "pan", "preferencia_partido", "10"),
        _r("enc_a", "partidos", "morena_pt", "preferencia_partido", "28.5"),
    ]
    postulaciones = {
        ("enc_a", "con_renteria", "lalo"): "pri_pan",
        ("enc_a", "sin_renteria", "lalo"): "pri",
        ("enc_a", "sin_renteria", "ortega"): "morena_pt",
    }
    c = _comparar(rs, {"enc_a": _ficha("enc_a")}, postulaciones, {"lalo": ["pri"], "ortega": ["morena"]})
    assert [(d.candidato, d.escenario, d.partido, d.diferencia, d.contra) for d in c.diferencias] == [
        ("ortega", "sin_renteria", "morena_pt", Decimal("-10.6"), e.CONTRA_POSTULACION),
        ("lalo", "sin_renteria", "pri", Decimal("5"), e.CONTRA_POSTULACION),
    ]
    assert [(n.candidato, n.escenario, n.partido, n.motivo) for n in c.no_comparables] == [
        ("lalo", "con_renteria", "pri_pan", "sin_preferencia_publicada")
    ]


def test_sin_postulacion_y_sin_la_preferencia_de_su_partido_no_se_compara() -> None:
    """La encuesta no dice quién lo postula y solo publica la coalición: contra su partido, que no está."""
    rs = [
        _r("enc_a", "perfiles", "ortega", "intencion_bruta", "30.8"),
        _r("enc_a", "partidos", "morena_pt", "preferencia_partido", "35.9"),
    ]
    c = _comparar(rs, {"enc_a": _ficha("enc_a")}, vinculos={"ortega": ["morena"]})
    assert c.diferencias == ()
    assert [(n.partido, n.contra, n.motivo) for n in c.no_comparables] == [
        ("morena", e.CONTRA_PARTIDO, "sin_preferencia_publicada")
    ]


def test_cuenta_solo_lo_que_supera_el_margen_publicado() -> None:
    rs = [
        _r("enc_a", "x", "lalo", "intencion_bruta", "20.1"),  # +3.1: igual al margen, no lo supera
        _r("enc_b", "x", "lalo", "intencion_bruta", "21"),  # +4
        _r("enc_c", "x", "lalo", "intencion_bruta", "30"),  # sin margen publicado
    ]
    rs += [_r(k, "partidos", "pri", "preferencia_partido", "17") for k in ("enc_a", "enc_b", "enc_c")]
    fichas = {"enc_a": _ficha("enc_a"), "enc_b": _ficha("enc_b"), "enc_c": _ficha("enc_c", margen_error=None)}
    assert [(d.encuesta, d.supera_margen) for d in _comparar(rs, fichas).diferencias] == [
        ("enc_a", False),
        ("enc_b", True),
        ("enc_c", None),
    ]


def test_lo_que_no_se_compara_dice_por_que() -> None:
    rs = [
        _r("enc_a", "x", "lalo", "intencion_bruta", "20"),  # la encuesta no publica partidos
        _r("enc_b", "x", "lara", "intencion_bruta", "9"),  # contendiente sin postulación ni partido
        _r("enc_b", "partidos", "pri", "preferencia_partido", "17"),
    ]
    c = _comparar(rs, {"enc_a": _ficha("enc_a"), "enc_b": _ficha("enc_b")}, contendientes=("lalo", "lara"))
    assert [(n.encuesta, n.candidato, n.motivo) for n in c.no_comparables] == [
        ("enc_a", "", "sin_preferencias"),
        ("enc_b", "lara", "sin_partido"),
    ]
    assert all(n.motivo in e.MOTIVOS_NO_COMPARABLE for n in c.no_comparables)
