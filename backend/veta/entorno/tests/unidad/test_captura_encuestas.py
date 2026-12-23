"""Captura de encuestas y detección de posibles encuestas (E8, sesión 4): reglas puras."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from veta.entorno.dominio import captura_encuestas as c
from veta.entorno.dominio.semillas import SemillaInvalida

HOY = date(2026, 11, 10)
CASAS = [
    c.Casa("casaa", "Casa A Investigación", ("Casa A",)),
    c.Casa("src", "Statistical Research", ("SRC",)),
]
CATALOGOS = c.CatalogosEncuesta(
    casas={x.clave: x for x in CASAS},
    escenarios=frozenset({"base", "con_x"}),
    actores=frozenset({"actor_a", "actor_b", "partido_x"}),
    grupos={
        "intencion_bruta": "candidato",
        "preferencia_partido": "partido",
        "conocimiento": "opinion",
        "opinion_buena": "opinion",
        "opinion_mala": "opinion",
        "saldo_publicado": "opinion",
        "principal_problema": "otra",
    },
    metodos=frozenset({"vivienda", "telefonica"}),
    registros=frozenset({"ieez", "ine", "no", "por_verificar"}),
    coincidencias=frozenset({"si", "no", "por_verificar", "sin_medio"}),
)
FICHA = c.EntradaFicha(
    casa="casaa",
    cliente=None,
    levantamiento_inicio=date(2026, 10, 1),
    levantamiento_fin=date(2026, 10, 3),
    muestra=1000,
    metodo="vivienda",
    margen_error=Decimal("3.1"),
    registrada_ante="por_verificar",
    registro_evidencia="",
    metodologia_publica=True,
    fuente_primaria_url="",
    documento="p-1",
    coincide_medio="por_verificar",
)


def _r(actor: str, metrica: str, valor: str, escenario: str = "base", **otros: object) -> c.EntradaResultado:
    return c.EntradaResultado(escenario, actor, metrica, Decimal(valor), **otros)  # type: ignore[arg-type]


RESULTADOS = [_r("actor_a", "intencion_bruta", "33.1"), _r("actor_b", "intencion_bruta", "30")]


def test_una_captura_completa_pasa_sin_errores_ni_avisos() -> None:
    assert c.evaluar(FICHA, RESULTADOS, CATALOGOS, hoy=HOY) == c.Evaluacion((), ())


def test_todos_los_errores_salen_juntos() -> None:
    ficha = replace(
        FICHA,
        casa="otra",
        metodo="paloma",
        levantamiento_inicio=date(2026, 10, 5),
        muestra=0,
        margen_error=Decimal(0),
        documento=None,
    )
    malos = [_r("nadie", "intencion_bruta", "120", escenario="raro", pagina=0), _r("actor_a", "nada", "1")]
    with pytest.raises(c.CapturaInvalida) as e:
        c.validar(ficha, malos, CATALOGOS, hoy=HOY)
    texto = " | ".join(e.value.errores)
    for parte in (
        "casa:", "metodo:", "fuente:", "levantamiento: el inicio", "muestra:", "margen_error:",
        "escenario «raro»", "«nadie»", "fuera de rango", "página", "métrica «nada»",
    ):  # fmt: skip
        assert parte in texto, parte


def test_registrada_ante_la_autoridad_exige_evidencia() -> None:
    sin = replace(FICHA, registrada_ante="ieez")
    assert any("registro_evidencia" in x for x in c.evaluar(sin, RESULTADOS, CATALOGOS, hoy=HOY).errores)
    con = replace(sin, registro_evidencia="https://ieez.org.mx/registro/123")
    assert c.evaluar(con, RESULTADOS, CATALOGOS, hoy=HOY).errores == ()


def test_fechas_futuras_y_sin_medio_con_nota_no_pasan() -> None:
    futura = replace(FICHA, levantamiento_fin=date(2026, 12, 1))
    assert any("posterior a hoy" in x for x in c.evaluar(futura, RESULTADOS, CATALOGOS, hoy=HOY).errores)
    sin_medio = replace(FICHA, coincide_medio="sin_medio")
    assert any("sin medio" in x for x in c.evaluar(sin_medio, RESULTADOS, CATALOGOS, hoy=HOY).errores)
    primaria = replace(sin_medio, documento=None, fuente_primaria_url="https://casa.mx/estudio.pdf")
    assert c.evaluar(primaria, RESULTADOS, CATALOGOS, hoy=HOY).errores == ()


def test_repetidos_y_saldo_publicado_con_desglose_se_detienen() -> None:
    repetido = [*RESULTADOS, RESULTADOS[0]]
    assert any("repite" in x for x in c.evaluar(FICHA, repetido, CATALOGOS, hoy=HOY).errores)
    opinion = [
        _r("actor_a", "opinion_buena", "40"),
        _r("actor_a", "opinion_mala", "20"),
        _r("actor_a", "saldo_publicado", "20"),
    ]
    assert any("se calcula" in x for x in c.evaluar(FICHA, opinion, CATALOGOS, hoy=HOY).errores)
    solo_saldo = [_r("actor_a", "saldo_publicado", "-15")]  # sin desglose: se acepta, negativo incluido
    assert c.evaluar(FICHA, solo_saldo, CATALOGOS, hoy=HOY).errores == ()


def test_lo_dudoso_pasa_con_aviso() -> None:
    sumas = [
        _r("actor_a", "intencion_bruta", "60"),
        _r("actor_b", "intencion_bruta", "45"),
        _r("actor_a", "opinion_buena", "70"),
        _r("actor_a", "opinion_mala", "40"),
        _r("actor_a", "principal_problema", "90"),  # «otra»: no suma
        _r("actor_b", "principal_problema", "90"),
    ]
    e = c.evaluar(FICHA, sumas, CATALOGOS, hoy=HOY)
    assert e.errores == ()
    assert len(e.avisos) == 2
    assert any("suman 105" in x for x in e.avisos) and any("suma 110" in x for x in e.avisos)
    redondeo = [_r("actor_a", "intencion_bruta", "50.2"), _r("actor_b", "intencion_bruta", "50.2")]
    assert c.evaluar(FICHA, redondeo, CATALOGOS, hoy=HOY).avisos == ()


def test_un_escenario_nuevo_se_acepta_si_viene_con_la_captura() -> None:
    nuevo = [_r("actor_a", "intencion_bruta", "30", escenario="sin_y")]
    assert c.evaluar(FICHA, nuevo, CATALOGOS, hoy=HOY).errores != ()
    assert c.evaluar(FICHA, nuevo, CATALOGOS, hoy=HOY, escenarios_nuevos=["sin_y"]).errores == ()


def test_clave_con_el_formato_del_prototipo_y_sin_chocar() -> None:
    fecha = c.fecha_de_referencia(FICHA, date(2026, 11, 2), HOY)
    assert fecha == FICHA.levantamiento_fin
    assert c.clave_encuesta("enkoll", fecha, []) == "enc_enkoll_oct26"
    assert (
        c.clave_encuesta("enkoll", fecha, ["enc_enkoll_oct26", "enc_enkoll_oct26_2"]) == "enc_enkoll_oct26_3"
    )
    sin_fechas = replace(FICHA, levantamiento_inicio=None, levantamiento_fin=None)
    assert c.fecha_de_referencia(sin_fechas, date(2026, 9, 30), HOY) == date(2026, 9, 30)
    assert c.fecha_de_referencia(sin_fechas, None, HOY) == HOY


def test_los_ids_de_resultados_se_conservan_al_corregir() -> None:
    clave = "enc_casaa_oct26"
    primeros = c.ids_resultados(clave, RESULTADOS, {})
    assert primeros == [f"{clave}-001", f"{clave}-002"]
    previos = {r.clave(): i for r, i in zip(RESULTADOS, primeros, strict=True)}
    corregidos = [RESULTADOS[1], _r("partido_x", "preferencia_partido", "20")]
    assert c.ids_resultados(clave, corregidos, previos) == [f"{clave}-002", f"{clave}-003"]


# --- semillas


def test_casas_y_reglas_se_leen_y_se_validan() -> None:
    casas = c.leer_casas([{"clave": "enkoll", "nombre": "Enkoll", "alias": "Enkoll MX; ENKOLL"}])
    assert casas[0].alias == ("Enkoll MX", "ENKOLL")
    with pytest.raises(SemillaInvalida):
        c.leer_casas([{"clave": "En-koll", "nombre": "x"}])
    with pytest.raises(SemillaInvalida):  # un alias no puede nombrar a dos casas
        c.leer_casas([{"clave": "a", "nombre": "Uno"}, {"clave": "b", "nombre": "Dos", "alias": "uno"}])
    filas = [
        {"parametro": "terminos", "valor": "encuesta; sondeo"},
        {"parametro": "min_porcentajes", "valor": "3"},
        {"parametro": "ventana_dias", "valor": "21"},
        {"parametro": "max_mb_estudio", "valor": "30"},
    ]
    assert c.leer_reglas(filas) == c.ReglasDeteccion(("encuesta", "sondeo"), 3, 21, 30)
    with pytest.raises(SemillaInvalida):
        c.leer_reglas(filas[:3])


def test_la_casa_se_reconoce_por_nombre_o_alias_sin_acentos() -> None:
    assert c.casa_de("statistical research", CASAS) == "src"
    assert c.casa_de("  CASA a ", CASAS) == "casaa"
    assert c.casa_de("Otra", CASAS) is None


# --- detección

REGLAS = c.ReglasDeteccion(("encuesta", "intención de voto"), 3, 21, 30)


def test_detecta_una_nota_con_termino_y_casa_o_porcentajes() -> None:
    con_casa = "Según la encuesta de SRC, el candidato lidera."
    d = c.detectar(con_casa, CASAS, REGLAS)
    assert d is not None and d.casas == ("src",) and d.terminos == ("encuesta",)
    con_porcentajes = "Intención de voto: A 31.5%, B 28 por ciento y C 12 %."
    d = c.detectar(con_porcentajes, CASAS, REGLAS)
    assert d is not None and d.casas == () and d.porcentajes == 3
    assert "3 porcentajes" in d.motivo()


def test_no_detecta_sin_termino_ni_con_pocos_porcentajes() -> None:
    assert c.detectar("SRC publicó 40% y 30% y 20%.", CASAS, REGLAS) is None  # sin término
    assert c.detectar("La encuesta dice 40% y 30%.", CASAS, REGLAS) is None  # pocos y sin casa
    assert c.detectar("encuestador de srcx", CASAS, REGLAS) is None  # palabras completas


def test_sugiere_la_misma_encuesta_por_casa_y_fecha_cercana() -> None:
    conocidas = [
        c.EncuestaConocida("enc_src_oct26", "src", date(2026, 10, 10)),
        c.EncuestaConocida("enc_src_jul26", "src", date(2026, 7, 1)),
        c.EncuestaConocida("enc_casaa_oct26", "casaa", date(2026, 10, 10)),
        c.EncuestaConocida("enc_sin_fecha", "src", None),
    ]
    assert c.misma_encuesta(["src"], date(2026, 10, 20), conocidas, 21) == ["enc_src_oct26"]
    assert c.misma_encuesta([], date(2026, 10, 20), conocidas, 21) == []
    assert c.misma_encuesta(["src"], None, conocidas, 21) == []
