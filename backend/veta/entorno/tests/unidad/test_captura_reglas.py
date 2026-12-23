"""Reglas de la captura por fragmento (E10, sesión 2): RT-18 del discurso, RF-G-05 y ADR-033.

Los valores esperados se calculan con las funciones ya probadas (`cobertura_de_cita`, `MARCA`) sobre textos
sintéticos: nada sale de notas reales.
"""

from decimal import Decimal

import pytest

from veta.entorno.dominio.anonimizacion import MARCA
from veta.entorno.dominio.captura import (
    TEMA_POR_CLASIFICAR,
    CapturaInvalida,
    CatalogosCaptura,
    EntradaAfirmacion,
    EntradaCifra,
    EntradaPercepcion,
    EntradaSenal,
    Marca,
    estado_por_omision,
    evaluar_afirmacion,
    evaluar_percepcion,
    evaluar_senal,
    limpiar_asunto,
    resolver_marca,
    siguiente_afirmacion_id,
)
from veta.entorno.dominio.fragmentos import cobertura_de_cita

FRAGMENTOS = {
    "titular": "Actor A promete agua para Municipio Uno",
    "§1": "El aspirante dijo que construirá una presa en el municipio.",
    "§2": "Vecinos se quejaron de la falta de agua desde hace meses.",
}
CAT = CatalogosCaptura(
    actores=frozenset({"actor_a", "actor_b"}),
    temas=frozenset({"agua", "seguridad"}),
    blancos=frozenset({"gobierno_estatal", "actor_b"}),
    formas=frozenset({"cita_directa", "parafrasis"}),
    tipos=frozenset({"propuesta", "ataque", "defensa", "otro"}),
    concreciones=frozenset({"idea_general", "propuesta"}),
    confianzas=frozenset({"alta", "media", "baja", "na"}),
    municipios=frozenset({"32010", "32056"}),
    tipos_senal=frozenset({"queja", "peticion", "problema_reportado"}),
    formulada_por=frozenset({"ciudadania", "no_se_sabe"}),
)
UMBRAL = Decimal("0.9")


def _af(**cambios: object) -> EntradaAfirmacion:
    base: dict[str, object] = {
        "actor": "actor_a",
        "localizador": "§1",
        "forma": "parafrasis",
        "texto": "Propone construir una presa",
        "tema": "agua",
        "subtema": "",
        "tipo": "propuesta",
        "concrecion": "propuesta",
        "hablante_confianza": None,
        "municipios": ("32010",),
        "actores_mencionados": (),
        "blancos": (),
        "datos_citados": "",
        "notas": "",
    }
    base.update(cambios)
    return EntradaAfirmacion(**base)  # type: ignore[arg-type]


def _errores(entrada: EntradaAfirmacion, tipo_documento: str = "prensa") -> tuple[str, ...]:
    with pytest.raises(CapturaInvalida) as e:
        evaluar_afirmacion(entrada, FRAGMENTOS, tipo_documento, CAT, UMBRAL)
    return e.value.errores


# --- estado por omisión (prototipo: video → audio, prensa → fuente, registro oficial → verificado)


@pytest.mark.parametrize(
    ("tipo", "esperado"),
    [
        ("prensa", "por_verificar_fuente"),
        ("video", "por_verificar_audio"),
        ("legislativo", "verificado"),
        ("otro", "por_verificar_fuente"),
    ],
)
def test_estado_por_omision_segun_el_tipo_de_documento(tipo: str, esperado: str) -> None:
    assert estado_por_omision(tipo) == esperado


# --- afirmación válida


def test_una_parafrasis_valida_no_lleva_coincidencia() -> None:
    r = evaluar_afirmacion(_af(), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.coincidencia is None
    assert r.estado_verificacion == "por_verificar_fuente"
    assert r.tema == "agua" and r.propuestos == () and r.hablante_confianza == "na"


def test_la_cita_directa_lleva_su_coincidencia_con_el_fragmento_exacto() -> None:
    cita = "construirá una presa en el municipio"
    r = evaluar_afirmacion(_af(forma="cita_directa", texto=cita), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.coincidencia == Decimal(str(round(cobertura_de_cita(cita, FRAGMENTOS["§1"]), 3)))
    assert r.avisos == ()


def test_una_cita_por_debajo_del_umbral_se_guarda_por_verificar_con_aviso() -> None:
    cita = "construirá dos presas y un acueducto nuevo"
    esperado = Decimal(str(round(cobertura_de_cita(cita, FRAGMENTOS["§1"]), 3)))
    assert esperado < UMBRAL
    r = evaluar_afirmacion(_af(forma="cita_directa", texto=cita), FRAGMENTOS, "legislativo", CAT, UMBRAL)
    assert r.coincidencia == esperado
    # Aunque un registro oficial nace verificado, una cita que no coincide queda por verificar (RT-18).
    assert r.estado_verificacion == "por_verificar_fuente"
    assert any("por verificar" in a for a in r.avisos)


def test_en_video_la_confianza_del_hablante_es_obligatoria() -> None:
    assert "hablante_confianza" in " ".join(_errores(_af(), "video"))
    assert "hablante_confianza" in " ".join(_errores(_af(hablante_confianza="na"), "video"))
    r = evaluar_afirmacion(_af(hablante_confianza="media"), FRAGMENTOS, "video", CAT, UMBRAL)
    assert r.hablante_confianza == "media" and r.estado_verificacion == "por_verificar_audio"


def test_fuera_de_video_la_confianza_es_no_aplica() -> None:
    r = evaluar_afirmacion(_af(hablante_confianza="alta"), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.hablante_confianza == "na"


# --- lo que no se acepta (catálogos cerrados elegidos de una lista)


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"localizador": "§9"}, "localizador"),
        ({"actor": "otro_actor"}, "actor"),
        ({"forma": "rumor"}, "forma"),
        ({"tipo": "chisme"}, "tipo"),
        ({"concrecion": "total"}, "concrecion"),
        ({"texto": "   "}, "texto"),
        ({"tema": ""}, "tema"),
        ({"municipios": ("14025",)}, "municipios"),
    ],
)
def test_lo_que_no_se_acepta(cambio: dict[str, object], campo: str) -> None:
    assert any(e.startswith(campo) for e in _errores(_af(**cambio)))


def test_un_ataque_o_una_defensa_sin_blanco_no_se_acepta() -> None:
    assert any(e.startswith("blancos") for e in _errores(_af(tipo="ataque")))
    r = evaluar_afirmacion(_af(tipo="defensa", blancos=("actor_b",)), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.blancos == ("actor_b",)


def test_se_juntan_todos_los_errores() -> None:
    errores = _errores(_af(localizador="§9", actor="x", forma="y"))
    assert len(errores) == 3


# --- RF-G-05: valores fuera de catálogo propuestos sin perder la afirmación


def test_un_tema_nuevo_queda_por_clasificar_y_propuesto() -> None:
    r = evaluar_afirmacion(_af(tema="  Minería  "), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.tema == TEMA_POR_CLASIFICAR
    assert r.propuestos == (("tema", "Minería"),)
    assert r.por_clasificar


def test_blancos_y_mencionados_fuera_de_catalogo_se_proponen() -> None:
    r = evaluar_afirmacion(
        _af(
            tipo="ataque",
            blancos=("gobierno_estatal", "sindicato"),
            actores_mencionados=("actor_b", "Dirigente X"),
        ),
        FRAGMENTOS,
        "prensa",
        CAT,
        UMBRAL,
    )
    assert r.blancos == ("gobierno_estatal",) and r.mencionados == ("actor_b",)
    assert r.propuestos == (("blanco", "sindicato"), ("actor_mencionado", "Dirigente X"))


def test_un_ataque_con_solo_un_blanco_propuesto_se_acepta() -> None:
    r = evaluar_afirmacion(_af(tipo="ataque", blancos=("sindicato",)), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.blancos == () and r.propuestos == (("blanco", "sindicato"),)


def test_los_repetidos_y_vacios_se_quitan() -> None:
    r = evaluar_afirmacion(
        _af(municipios=("32010", "32010"), actores_mencionados=("actor_b", "", "actor_b")),
        FRAGMENTOS,
        "prensa",
        CAT,
        UMBRAL,
    )
    assert r.municipios == ("32010",) and r.mencionados == ("actor_b",)


# --- ids


def test_ids_de_afirmacion_por_lote() -> None:
    assert siguiente_afirmacion_id("prensa-2026-0001", []) == "prensa-2026-0001-001"
    existentes = ["prensa-2026-0001-001", "prensa-2026-0001-007", "prensa-2026-0002-020"]
    assert siguiente_afirmacion_id("prensa-2026-0001", existentes) == "prensa-2026-0001-008"


# --- señal ciudadana


def _senal(**cambios: object) -> EntradaSenal:
    base: dict[str, object] = {
        "tipo": "queja",
        "tema": "agua",
        "municipios": ("32010",),
        "formulada_por": "ciudadania",
        "localizador": "§2",
        "asunto": "Falta de agua en las colonias",
    }
    base.update(cambios)
    return EntradaSenal(**base)  # type: ignore[arg-type]


def test_una_senal_valida_devuelve_sus_municipios_sin_repetir() -> None:
    assert evaluar_senal(_senal(municipios=("32010", "32056", "32010")), FRAGMENTOS, CAT) == (
        "32010",
        "32056",
    )


def test_una_senal_puede_ser_del_documento_completo() -> None:
    assert evaluar_senal(_senal(localizador=None), FRAGMENTOS, CAT) == ("32010",)


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"tipo": "opinion"}, "tipo"),
        ({"tema": "minería"}, "tema"),
        ({"municipios": ()}, "municipios"),
        ({"municipios": ("99999",)}, "municipios"),
        ({"formulada_por": "juan"}, "formulada_por"),
        ({"localizador": "§7"}, "localizador"),
        ({"asunto": "   "}, "asunto"),
        ({"asunto": "x" * 121}, "asunto"),
    ],
)
def test_lo_que_no_se_acepta_en_una_senal(cambio: dict[str, object], campo: str) -> None:
    with pytest.raises(CapturaInvalida) as e:
        evaluar_senal(_senal(**cambio), FRAGMENTOS, CAT)
    assert any(x.startswith(campo) for x in e.value.errores)


def test_el_asunto_se_limpia_de_espacios() -> None:
    assert limpiar_asunto("  Falta   de agua \n en colonias ") == "Falta de agua en colonias"


# --- percepción (contrato 1.3)


def _percepcion(**cambios: object) -> EntradaPercepcion:
    base: dict[str, object] = {
        "localizador": "§2",
        "municipio": "32010",
        "sobre": "gobierno_estatal",
        "tono": "desfavorable",
        "quien": "ciudadania",
        "tema": "agua",
        "asunto": "Falta de agua",
        "cita": "se quejaron de la falta de agua",
    }
    base.update(cambios)
    return EntradaPercepcion(**base)  # type: ignore[arg-type]


def test_una_percepcion_valida_compara_su_cita_con_el_fragmento() -> None:
    e = evaluar_percepcion(_percepcion(asunto="  Falta  de agua "), FRAGMENTOS, CAT, UMBRAL)
    assert e.cita_coincide is True and e.avisos == () and e.asunto == "Falta de agua"
    esperada = Decimal(str(cobertura_de_cita("se quejaron de la falta de agua", FRAGMENTOS["§2"])))
    assert e.coincidencia == esperada.quantize(Decimal("0.001"))
    assert e.municipio == "32010"


def test_una_percepcion_sin_municipio_es_estatal_y_puede_ser_sobre_un_actor() -> None:
    e = evaluar_percepcion(_percepcion(municipio="", sobre="actor_a"), FRAGMENTOS, CAT, UMBRAL)
    assert e.municipio is None


def test_una_cita_que_no_coincide_entra_por_verificar() -> None:
    e = evaluar_percepcion(_percepcion(cita="algo que nadie dijo aquí jamás"), FRAGMENTOS, CAT, UMBRAL)
    assert e.cita_coincide is False and "por verificar" in e.avisos[0]


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"localizador": "§7"}, "localizador"),
        ({"municipio": "99999"}, "municipio"),
        ({"sobre": "juan_perez"}, "sobre"),
        ({"tono": "enojado"}, "tono"),
        ({"quien": "vecino"}, "quien"),
        ({"tema": "minería"}, "tema"),
        ({"asunto": ""}, "asunto"),
        ({"cita": ""}, "cita"),
        ({"cita": "palabra " * 80}, "cita"),
    ],
)
def test_lo_que_no_se_acepta_en_una_percepcion(cambio: dict[str, object], campo: str) -> None:
    with pytest.raises(CapturaInvalida) as e:
        evaluar_percepcion(_percepcion(**cambio), FRAGMENTOS, CAT, UMBRAL)
    assert any(x.startswith(campo) for x in e.value.errores)


# --- marcas del detector de nombres (ADR-033)


def test_confirmar_persona_reemplaza_el_tramo_y_corre_las_demas_marcas() -> None:
    texto = "Lo dijo Ana Pérez Luna y luego Beto Ruiz Soto en la plaza."
    a = Marca("§2", texto.index("Ana"), texto.index("Ana") + len("Ana Pérez Luna"))
    b = Marca("§2", texto.index("Beto"), texto.index("Beto") + len("Beto Ruiz Soto"))
    otra = Marca("§1", 0, 3)
    nuevo, marcas = resolver_marca(texto, [a, b, otra], a, "persona")
    assert nuevo == texto.replace("Ana Pérez Luna", MARCA)
    corrida = len(MARCA) - len("Ana Pérez Luna")
    assert marcas == [Marca("§2", b.inicio + corrida, b.fin + corrida), otra]
    assert nuevo[marcas[0].inicio : marcas[0].fin] == "Beto Ruiz Soto"


@pytest.mark.parametrize("decision", ["publico", "no_nombre"])
def test_descartar_una_marca_no_cambia_el_texto(decision: str) -> None:
    texto = "Habló Ana Pérez Luna."
    a = Marca("§1", 6, 20)
    nuevo, marcas = resolver_marca(texto, [a], a, decision)
    assert nuevo == texto and marcas == []


def test_una_marca_que_no_existe_o_una_decision_desconocida_no_se_acepta() -> None:
    a = Marca("§1", 6, 20)
    with pytest.raises(CapturaInvalida):
        resolver_marca("Habló Ana Pérez Luna.", [a], Marca("§1", 0, 2), "persona")
    with pytest.raises(CapturaInvalida):
        resolver_marca("Habló Ana Pérez Luna.", [a], a, "quizas")


# --- cifras citadas (opcionales; entran por verificar)


def test_una_cifra_necesita_indicador_y_unidad_y_un_rango_ordenado() -> None:
    buena = EntradaCifra("Empleos formales", Decimal("1200"), None, "empleos", "2026")
    r = evaluar_afirmacion(_af(cifras=(buena,)), FRAGMENTOS, "prensa", CAT, UMBRAL)
    assert r.propuestos == ()
    sin_unidad = EntradaCifra("Empleos", Decimal("1"), None, " ", "")
    al_reves = EntradaCifra("Empleos", Decimal("10"), Decimal("5"), "empleos", "")
    errores = _errores(_af(cifras=(buena, sin_unidad, al_reves)))
    assert errores == (
        "cifras: la cifra 2 necesita indicador y unidad",
        "cifras: en la cifra 3, el máximo es menor que el valor",
    )


def test_los_sectores_son_opcionales_y_de_catalogo_cerrado() -> None:
    """E9 (RF-M3-10): sin sector la afirmación vale; uno fuera del catálogo no se acepta ni se propone."""
    from dataclasses import replace

    cat = replace(CAT, sectores=frozenset({"jovenes", "mujeres"}))
    sin = evaluar_afirmacion(_af(), FRAGMENTOS, "prensa", cat, UMBRAL)
    assert sin.sectores == ()
    con = evaluar_afirmacion(
        _af(sectores=("mujeres", "jovenes", "mujeres")), FRAGMENTOS, "prensa", cat, UMBRAL
    )
    assert con.sectores == ("mujeres", "jovenes") and not con.propuestos
    with pytest.raises(CapturaInvalida) as e:
        evaluar_afirmacion(_af(sectores=("inventado",)), FRAGMENTOS, "prensa", cat, UMBRAL)
    assert any(x.startswith("sectores:") for x in e.value.errores)
