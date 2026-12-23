"""Unidad: conversación pública del Módulo 3 (E9, sesión 1): menciones, matriz de temas, narrativas, base de
cálculo, comparabilidad y señal de actividad coordinada. Código puro, sin base de datos.

Actores y medios ficticios. Ningún valor esperado se escribe a mano: se cuenta desde los datos de la prueba.
"""

from datetime import date, timedelta

import pytest

from veta.entorno.dominio import conversacion as c

ORDEN = {"idea_general": 1, "propuesta": 2, "compromiso_cifra_fecha": 3}
LUNES = date(2026, 10, 5)


def _m(n: int, actor: str = "ana", **cambios: object) -> c.Mencion:
    base: dict[str, object] = {
        "clave": f"a-{n:03d}",
        "actor": actor,
        "tipo": "vision",
        "tema": "agua",
        "concrecion": "idea_general",
        "fecha": LUNES,
        "documento": f"d-{n:03d}",
        "fuente": "prensa",
        "medio_propio": False,
    }
    base.update(cambios)
    return c.Mencion(**base)  # type: ignore[arg-type]


# --- semana y mes


@pytest.mark.parametrize("dias", range(7))
def test_la_semana_va_de_lunes_a_domingo(dias: int) -> None:
    assert c.semana(LUNES + timedelta(days=dias)) == LUNES


def test_el_mes_es_ano_y_mes() -> None:
    assert c.mes(date(2026, 9, 30)) == "2026-09"


# --- conteos con el medio propio aparte (R8)


def test_contar_separa_el_medio_propio_y_cuenta_documentos_distintos() -> None:
    menciones = [
        _m(1, documento="d-1"),
        _m(2, documento="d-1"),
        _m(3, documento="d-2", medio_propio=True),
        _m(4, actor="beto", documento="d-3"),
    ]
    conteo = c.contar(menciones, lambda m: [m.actor])
    ana = [m for m in menciones if m.actor == "ana"]
    propias = [m for m in ana if m.medio_propio]
    assert conteo["ana"].afirmaciones == len(ana)
    assert conteo["ana"].documentos == len({m.documento for m in ana})
    assert conteo["ana"].afirmaciones_medio_propio == len(propias)
    assert conteo["ana"].documentos_medio_propio == len({m.documento for m in propias})
    assert conteo["ana"].independientes == len(ana) - len(propias)
    assert conteo["ana"].claves == tuple(sorted(m.clave for m in ana))


def test_una_mencion_puede_contar_en_varias_llaves() -> None:
    m = _m(1, municipios=("32010", "32056"))
    assert set(c.contar([m], lambda x: x.municipios)) == set(m.municipios)


def test_lo_que_dice_y_lo_que_dicen_de_un_actor() -> None:
    propia = _m(1, actor="ana", sobre=("beto",))
    de_otro = _m(2, actor="beto", sobre=("ana",))
    sin_ella = _m(3, actor="carla", sobre=("beto",))
    todas = [propia, de_otro, sin_ella]
    assert c.lo_que_dice(todas, "ana") == [propia]
    assert c.lo_que_dicen_de(todas, "ana") == [de_otro]
    # Lo que un actor dice de sí mismo no cuenta como «lo que dicen de él».
    assert c.lo_que_dicen_de([_m(4, actor="ana", sobre=("ana",))], "ana") == []


def test_ataques_y_defensas_por_blanco_cuentan_cada_blanco_aparte() -> None:
    menciones = [
        _m(1, tipo="ataque", blancos=("pri", "pan")),
        _m(2, tipo="ataque", blancos=("pri",)),
        _m(3, tipo="defensa", blancos=("criticos",)),
        _m(4, tipo="vision"),
    ]
    r = c.por_blanco(menciones)
    ataques = [m for m in menciones if m.tipo == "ataque"]
    assert r[("ana", "ataque")].afirmaciones == len(ataques)
    assert r[("ana", "ataque")].blancos == {
        b: sum(b in m.blancos for m in ataques) for b in {b for m in ataques for b in m.blancos}
    }
    assert r[("ana", "defensa")].blancos == {"criticos": 1}
    assert ("ana", "vision") not in r


# --- matriz actor × tema (RF-M3-13)


def test_matriz_con_concrecion_propuestas_y_por_consolidar() -> None:
    menciones = [
        _m(1, tipo="propuesta", concrecion="propuesta"),
        _m(2, tipo="compromiso", concrecion="compromiso_cifra_fecha"),
        _m(3, tipo="diagnostico"),
        _m(4, actor="beto"),
    ]
    propuestas = [c.PropuestaTema("p-1", "ana", "agua", "propuesta")]
    ligadas = {"a-001"}  # la afirmación 1 ya está consolidada en la propuesta p-1
    matriz = c.matriz_temas(menciones, propuestas, ligadas, ORDEN)
    celda = matriz["agua"]["ana"]
    assert celda.afirmaciones == sum(m.actor == "ana" for m in menciones)
    assert celda.propuestas == 1
    assert celda.por_consolidar == (
        "a-002",
    )  # compromiso sin propuesta: cuenta como propuesta por consolidar
    assert celda.concrecion == max(("propuesta", "compromiso_cifra_fecha"), key=ORDEN.__getitem__)
    assert matriz["agua"]["beto"].propuestas == 0 and matriz["agua"]["beto"].concrecion is None


def test_una_propuesta_sin_afirmaciones_en_el_periodo_tambien_aparece() -> None:
    matriz = c.matriz_temas([], [c.PropuestaTema("p-1", "ana", "campo", "idea_general")], set(), ORDEN)
    assert matriz["campo"]["ana"].propuestas == 1 and matriz["campo"]["ana"].afirmaciones == 0


def _clasificar(menciones: list[c.Mencion], propuestas: list[c.PropuestaTema], **kw: object) -> dict:
    opciones: dict[str, object] = {
        "contendientes": ("ana", "beto", "carla"),
        "candidato": "ana",
        "temas_con_ambito": {"agua", "campo", "proceso_electoral"},
        "excluidos_vacio": {"proceso_electoral"},
        "minimo_exclusivo": 2,
    }
    opciones.update(kw)
    return c.clasificar_temas(c.matriz_temas(menciones, propuestas, set(), ORDEN), **opciones)  # type: ignore[arg-type]


def test_tema_exclusivo_con_el_minimo_de_afirmaciones() -> None:
    dos = [_m(1), _m(2)]
    assert "exclusivo" in _clasificar(dos, [])["agua"]
    assert "exclusivo" not in _clasificar(dos[:1], [])["agua"]
    assert "exclusivo" not in _clasificar([*dos, _m(3, actor="beto")], [])["agua"]


def test_tema_disputado_candidato_y_un_rival_con_propuesta_aunque_sea_por_consolidar() -> None:
    menciones = [_m(1, actor="beto", tipo="propuesta", concrecion="propuesta")]
    propuestas = [c.PropuestaTema("p-1", "ana", "agua", "propuesta")]
    assert "disputado" in _clasificar(menciones, propuestas)["agua"]
    assert "disputado" not in _clasificar(menciones, [])["agua"]


def test_tema_vacio_solo_con_ambito_sin_propuesta_y_no_excluido() -> None:
    assert "vacio" in _clasificar([_m(1)], [])["agua"]
    assert "vacio" not in _clasificar([_m(1, tipo="propuesta", concrecion="propuesta")], [])["agua"]
    assert "vacio" not in _clasificar([_m(1, tema="proceso_electoral")], [])["proceso_electoral"]
    assert "vacio" not in _clasificar([_m(1, tema="estilo")], [])["estilo"]


def test_quien_no_es_contendiente_no_cuenta_en_la_clasificacion() -> None:
    assert _clasificar([_m(1, actor="dirigente"), _m(2, actor="dirigente")], [])["agua"] == ()


# --- narrativas (RF-M3-02)


def test_narrativa_mensual_rellena_los_meses_sin_menciones() -> None:
    menciones = [
        _m(1, fecha=date(2026, 8, 3)),
        _m(2, fecha=date(2026, 10, 5)),
        _m(3, fecha=date(2026, 10, 6)),
    ]
    serie = c.narrativa_mensual(menciones, date(2026, 8, 1), date(2026, 10, 31))[("ana", "agua")]
    meses = [p.mes for p in serie]
    assert meses == ["2026-08", "2026-09", "2026-10"]
    assert [p.conteo.afirmaciones for p in serie] == [
        sum(c.mes(m.fecha) == x for m in menciones) for x in meses
    ]
    assert [p.cambio for p in serie] == [None, -1, 2]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("  Fondo   Minero ", "fondo minero"),
        ("Reconciliación.", "reconciliacion"),
        ("ÁGUA–SEGURA", "agua-segura"),
    ],
)
def test_normalizar_subtema(texto: str, esperado: str) -> None:
    assert c.normalizar_subtema(texto) == esperado


def test_encuadres_repetidos_por_actor() -> None:
    menciones = [
        _m(1, subtema="Fondo minero"),
        _m(2, subtema="fondo  minero", tema="mineria"),
        _m(3, subtema="otro asunto"),
        _m(4, actor="beto", subtema="Fondo minero"),
    ]
    encuadres = c.encuadres(menciones, minimo=2)
    assert [(e.actor, e.subtema) for e in encuadres] == [("ana", "fondo minero")]
    e = encuadres[0]
    assert e.conteo.afirmaciones == 2 and e.temas == ("agua", "mineria")
    assert e.variantes == ("Fondo minero", "fondo  minero")


# --- base de cálculo y comparabilidad (RF-G-10)


def test_base_de_calculo_por_actor() -> None:
    menciones = [
        _m(1, documento="d-1", fecha=date(2026, 9, 1)),
        _m(2, documento="d-2", fuente="video", fecha=date(2026, 10, 1), medio_propio=True),
        _m(3, documento="d-2", fuente="video", fecha=date(2026, 10, 1), medio_propio=True),
    ]
    b = c.base_calculo(menciones, "ana")
    assert (b.documentos, b.afirmaciones, b.documentos_medio_propio) == (2, 3, 1)
    assert (b.primera, b.ultima) == (date(2026, 9, 1), date(2026, 10, 1))
    assert b.fuentes == (("prensa", 1), ("video", 1))
    vacia = c.base_calculo(menciones, "beto")
    assert (vacia.documentos, vacia.primera) == (0, None)


def test_comparable_con_las_mismas_fuentes_y_el_minimo_de_documentos() -> None:
    ana = [_m(i, documento=f"d-{i}") for i in range(3)]
    beto = [_m(10 + i, actor="beto", documento=f"e-{i}") for i in range(3)]
    bases = [c.base_calculo(ana + beto, "ana"), c.base_calculo(ana + beto, "beto")]
    r = c.comparabilidad(bases, minimo_documentos=3)
    assert r.comparable and r.motivos == ()


def test_comparacion_desigual_dice_por_que() -> None:
    ana = [_m(i, documento=f"d-{i}", fuente="video") for i in range(3)]
    beto = [_m(10, actor="beto", documento="e-1")]
    bases = [c.base_calculo(ana + beto, "ana"), c.base_calculo(ana + beto, "beto")]
    r = c.comparabilidad(bases, minimo_documentos=3, nombres={"ana": "Ana", "beto": "Beto"})
    assert not r.comparable
    assert r.motivos == ("pocos_documentos", "fuentes_distintas")
    assert "Beto" in r.texto and "desigual" in r.texto


# --- posible actividad coordinada (RF-M3-05): solo para revisión


def _g(n: int, grupo: str, medio: str, dias: int, propio: bool = False) -> c.DocumentoGrupo:
    return c.DocumentoGrupo(f"d-{n}", grupo, medio, propio, LUNES + timedelta(days=dias))


def test_mismo_texto_en_varios_medios_en_pocos_dias_es_senal() -> None:
    docs = [_g(1, "g1", "m1", 0), _g(2, "g1", "m2", 1), _g(3, "g1", "m3", 2), _g(4, "g1", "propio", 1, True)]
    senales = c.senales_coordinadas(docs, minimo_medios=3, dias=2)
    assert len(senales) == 1
    s = senales[0]
    independientes = sorted({d.medio for d in docs if not d.medio_propio})
    assert s.medios == tuple(independientes) and s.medios_propios == ("propio",)
    assert (s.desde, s.hasta) == (LUNES, LUNES + timedelta(days=2))
    assert s.documentos == tuple(sorted(d.documento for d in docs))


def test_el_medio_propio_no_completa_el_minimo_y_fuera_de_la_ventana_no_cuenta() -> None:
    con_propio = [_g(1, "g1", "m1", 0), _g(2, "g1", "m2", 0), _g(3, "g1", "propio", 0, True)]
    assert c.senales_coordinadas(con_propio, minimo_medios=3, dias=2) == []
    espaciados = [_g(1, "g1", "m1", 0), _g(2, "g1", "m2", 1), _g(3, "g1", "m3", 5)]
    assert c.senales_coordinadas(espaciados, minimo_medios=3, dias=2) == []


def test_el_mismo_medio_repetido_cuenta_una_vez() -> None:
    docs = [_g(1, "g1", "m1", 0), _g(2, "g1", "m1", 0), _g(3, "g1", "m2", 0)]
    assert c.senales_coordinadas(docs, minimo_medios=3, dias=2) == []
