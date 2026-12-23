"""Unidad: reglas del contrato de datos 1.1 aplicadas a las tablas del discurso (RT-18), con datos sintéticos.

Cada regla tiene un caso que pasa y uno que se detiene o pasa con aviso. Un registro detenido no frena
a los demás, pero los que dependen de él se detienen también (una propuesta sin su afirmación, por
ejemplo). Nada de personas ni medios reales: «actor_a», «Medio A», «tema_a».
"""

from copy import deepcopy
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from veta.entorno.dominio.discurso import ActorConocido, Contenido, validar

ACTORES = {
    "actor_a": ActorConocido("contendiente", True, "Actor A"),
    "actor_b": ActorConocido(
        "contendiente", False, "Actor B"
    ),  # retirado: sus hechos pasados siguen valiendo
    "partido_x": ActorConocido("partido_coalicion", True, "Partido X"),
}

TEXTO = (
    "[titular] Un titular\n[§1] El agua es un derecho y hay que cuidarla.\n[§2] Segundo párrafo distinto.\n"
)

BASE: dict[str, list[dict[str, str]]] = {
    "actores": [
        {
            "actor": "actor_a",
            "nombre": "Actor A",
            "rol": "aspirante",
            "partido": "X",
            "patrones": "a",
            "tipo": "contendiente",
        }
    ],
    "temas": [{"tema": "tema_a", "descripcion": "Un tema"}, {"tema": "tema_b", "descripcion": "Otro"}],
    "temas_ambitos": [
        {"tema": "tema_a", "ambito_num": "5", "ambito": "Agua y medio ambiente"},
        {"tema": "tema_b", "ambito_num": "", "ambito": "Sin ámbito: discurso y perfil (solo Módulo 3)"},
    ],
    "blancos": [
        {"blanco": "actor_b", "tipo": "actor", "descripcion": "B"},
        {"blanco": "gobierno_estatal", "tipo": "gobierno", "descripcion": "Gobierno"},
    ],
    "medios": [
        {"medio": "Medio A", "dominio": "a.mx", "medio_propio": "no", "metodo": "wp_api", "notas": ""},
    ],
    "documentos": [
        {
            "doc_id": "d-1",
            "tipo": "prensa",
            "medio": "Medio A",
            "medio_propio": "no",
            "formato": "nota",
            "fecha": "2026-10-01",
            "titulo": "Un titular",
            "url": "https://a.mx/1",
            "actor_principal": "actor_a",
            "notas": "",
        }
    ],
    "afirmaciones": [
        {
            "afirmacion_id": "lote_001-001",
            "lote_id": "lote_001",
            "doc_id": "d-1",
            "actor": "actor_a",
            "localizador": "§1",
            "forma": "parafrasis",
            "hablante_confianza": "na",
            "tema": "tema_a",
            "subtema": "agua",
            "afirmacion": "Dice que el agua es un derecho",
            "tipo": "vision",
            "concrecion": "idea_general",
            "municipios": "",
            "municipios_clave": "",
            "actores_mencionados": "",
            "blanco": "",
            "datos_citados": "",
            "notas": "",
            "revisado": "por_verificar_fuente",
        }
    ],
    "propuestas": [],
    "cifras_citadas": [],
    "trayectoria": [],
}


def _contenido(**cambios: Any) -> Contenido:
    tablas = deepcopy(BASE)
    textos = {"d-1": TEXTO}
    for nombre, valor in cambios.items():
        if nombre == "textos":
            textos = valor
        else:
            tablas[nombre] = valor
    return Contenido(tablas=tablas, textos=textos)


def _afirmacion(**cambios: str) -> dict[str, str]:
    return {**BASE["afirmaciones"][0], **cambios}


def _validar(**cambios: Any):  # type: ignore[no-untyped-def]
    return validar(_contenido(**cambios), ACTORES, entidades=("32",))


def _reglas(r) -> list[tuple[str, str, int | None, str]]:  # type: ignore[no-untyped-def]
    return [(p.miembro, p.regla, p.fila, p.accion) for p in r.problemas]


# --- lo que pasa


def test_un_paquete_valido_pasa_completo_y_sin_problemas() -> None:
    r = _validar()
    assert r.problemas == []
    assert (len(r.documentos), len(r.afirmaciones)) == (1, 1)
    assert (r.filas_leidas, r.filas_cargadas) == (2, 2)
    assert (
        r.afirmaciones[0]["tema"] == "tema_a"
        and r.afirmaciones[0]["estado_verificacion"] == "por_verificar_fuente"
    )


def test_los_fragmentos_salen_numerados_por_documento() -> None:
    r = _validar()
    assert [f.localizador for f in r.fragmentos["d-1"]] == ["titular", "§1", "§2"]


def test_un_documento_sin_texto_tiene_solo_su_titular() -> None:
    r = _validar(textos={})
    assert [f.localizador for f in r.fragmentos["d-1"]] == ["titular"]
    assert _reglas(r) == [("tablas/afirmaciones.csv", "localizador_inexistente", 2, "detener")]


# --- catálogos (temas, ámbitos, blancos, medios)


def test_el_tema_trae_su_ambito_por_nombre_y_los_sin_ambito_quedan_vacios() -> None:
    r = _validar()
    por_clave = {t["clave"]: t for t in r.temas}
    assert por_clave["tema_a"]["ambito"] == "Agua y medio ambiente"
    assert por_clave["tema_b"]["ambito"] is None


def test_el_blanco_de_un_actor_apunta_a_ese_actor_del_catalogo() -> None:
    r = _validar()
    por_clave = {b["clave"]: b for b in r.blancos}
    assert por_clave["actor_b"]["actor"] == "actor_b"
    assert por_clave["gobierno_estatal"]["actor"] is None


def test_un_medio_propio_es_del_unico_aspirante_del_catalogo() -> None:
    docs = deepcopy(BASE["documentos"])
    docs[0]["medio_propio"] = "si"
    medios = [{"medio": "Medio A", "dominio": "a.mx", "medio_propio": "si", "metodo": "wp_api", "notas": ""}]
    r = _validar(documentos=docs, medios=medios)
    (m,) = r.medios
    assert (m["es_propio"], m["propio_de"], m["metodo"]) == (True, "actor_a", "wp_api")


def test_un_medio_propio_sin_aspirante_unico_queda_sin_dueno_pero_marcado_propio() -> None:
    docs = deepcopy(BASE["documentos"])
    docs[0]["medio_propio"] = "si"
    r = _validar(documentos=docs, actores=[])
    (m,) = r.medios
    assert (m["es_propio"], m["propio_de"]) == (True, None)
    assert any(p.accion == "avisar" and "aspirante" in p.detalle for p in r.problemas)


def test_los_medios_salen_de_los_documentos_aunque_no_esten_en_el_catalogo_de_medios() -> None:
    docs = deepcopy(BASE["documentos"])
    docs.append({**docs[0], "doc_id": "d-2", "medio": "Otro Medio", "url": "https://b.mx/2"})
    r = _validar(documentos=docs)
    por_clave = {m["clave"]: m for m in r.medios}
    assert set(por_clave) == {"medio_a", "otro_medio"}
    assert por_clave["otro_medio"]["metodo"] is None and por_clave["medio_a"]["metodo"] == "wp_api"


def test_un_medio_con_valores_de_propio_distintos_se_marca_propio_y_avisa() -> None:
    docs = deepcopy(BASE["documentos"])
    docs.append({**docs[0], "doc_id": "d-2", "medio_propio": "si", "url": "https://a.mx/2"})
    r = _validar(documentos=docs)
    assert r.medios[0]["es_propio"] is True
    assert any(p.accion == "avisar" and "propio" in p.detalle for p in r.problemas)


# --- documentos


def test_un_id_repetido_detiene_el_segundo() -> None:
    docs = deepcopy(BASE["documentos"])
    docs.append(deepcopy(docs[0]))
    r = _validar(documentos=docs)
    assert ("tablas/documentos.csv", "territorio_faltante_o_duplicado", 3, "detener") in _reglas(r)
    assert len(r.documentos) == 1


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("tipo", "radio"), ("formato", "tuit"), ("fecha", "01/10/2026"), ("titulo", " "), ("medio", "")],
)
def test_un_documento_con_un_valor_invalido_se_detiene_con_su_registro(campo: str, valor: str) -> None:
    docs = deepcopy(BASE["documentos"])
    docs[0][campo] = valor
    r = _validar(documentos=docs)
    assert r.documentos == []
    (p,) = [p for p in r.problemas if p.miembro == "tablas/documentos.csv"]
    assert (p.fila, p.accion, p.columna) == (2, "detener", campo)
    assert p.registro is not None and p.registro["doc_id"] == "d-1"


def test_un_documento_detenido_arrastra_a_sus_afirmaciones() -> None:
    docs = deepcopy(BASE["documentos"])
    docs[0]["tipo"] = "radio"
    r = _validar(documentos=docs)
    assert r.afirmaciones == []
    assert ("tablas/afirmaciones.csv", "clave_inexistente", 2, "detener") in _reglas(r)


def test_un_actor_principal_desconocido_pasa_vacio_con_aviso() -> None:
    docs = deepcopy(BASE["documentos"])
    docs[0]["actor_principal"] = "nadie"
    r = _validar(documentos=docs)
    assert r.documentos[0]["actor_principal"] is None
    assert ("tablas/documentos.csv", "valor_fuera_catalogo", 2, "avisar") in _reglas(r)


def test_la_fecha_se_guarda_como_fecha() -> None:
    assert _validar().documentos[0]["fecha"] == date(2026, 10, 1)


# --- afirmaciones


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("forma", "resumen"),
        ("tipo", "chisme"),
        ("concrecion", "mucha"),
        ("hablante_confianza", "seguro"),
        ("revisado", "quizá"),
    ],
)
def test_un_valor_cerrado_fuera_de_catalogo_detiene_la_afirmacion(campo: str, valor: str) -> None:
    r = _validar(afirmaciones=[_afirmacion(**{campo: valor})])
    assert r.afirmaciones == []
    assert ("tablas/afirmaciones.csv", "valor_fuera_catalogo", 2, "detener") in _reglas(r)


def test_un_actor_fuera_del_catalogo_detiene_la_afirmacion_y_no_se_guarda_como_actor() -> None:
    r = _validar(afirmaciones=[_afirmacion(actor="persona_desconocida")])
    assert r.afirmaciones == []
    assert ("tablas/afirmaciones.csv", "clave_inexistente", 2, "detener") in _reglas(r)


def test_un_actor_retirado_sigue_valiendo_para_hechos_pasados() -> None:
    assert len(_validar(afirmaciones=[_afirmacion(actor="actor_b")]).afirmaciones) == 1


def test_un_tema_fuera_de_catalogo_pasa_como_por_clasificar_con_aviso() -> None:
    r = _validar(afirmaciones=[_afirmacion(tema="tema_nuevo")])
    assert r.afirmaciones[0]["tema"] == "por_clasificar"
    assert ("tablas/afirmaciones.csv", "valor_fuera_catalogo", 2, "avisar") in _reglas(r)
    assert "por_clasificar" in {t["clave"] for t in r.temas}


def test_un_localizador_que_no_existe_detiene_la_afirmacion() -> None:
    r = _validar(afirmaciones=[_afirmacion(localizador="§99")])
    assert r.afirmaciones == []
    assert ("tablas/afirmaciones.csv", "localizador_inexistente", 2, "detener") in _reglas(r)


def test_el_localizador_titular_vale() -> None:
    assert len(_validar(afirmaciones=[_afirmacion(localizador="titular")]).afirmaciones) == 1


def test_una_cita_directa_textual_pasa() -> None:
    a = _afirmacion(forma="cita_directa", afirmacion="El agua es un derecho y hay que cuidarla")
    assert len(_validar(afirmaciones=[a]).afirmaciones) == 1


def test_una_cita_directa_que_no_esta_en_el_fragmento_entra_por_verificar() -> None:
    # Contrato 1.2 (2 dic 2026): no se pierde; conserva su nota y su párrafo, queda por verificar y con aviso.
    a = _afirmacion(forma="cita_directa", afirmacion="Prometo construir diez presas nuevas en el estado")
    r = _validar(afirmaciones=[a])
    assert len(r.afirmaciones) == 1
    assert r.afirmaciones[0]["estado_verificacion"] == "por_verificar_fuente"
    assert ("tablas/afirmaciones.csv", "cita_no_coincide", 2, "avisar") in _reglas(r)


def test_la_cita_se_compara_con_su_fragmento_y_no_con_los_vecinos() -> None:
    a = _afirmacion(
        forma="cita_directa", afirmacion="Segundo párrafo distinto", localizador="§1", revisado="verificado"
    )
    r = _validar(afirmaciones=[a])
    assert r.afirmaciones[0]["estado_verificacion"] == "por_verificar_fuente"
    assert any(p.regla == "cita_no_coincide" for p in r.problemas)


def test_una_cita_que_si_coincide_conserva_su_estado() -> None:
    a = _afirmacion(
        forma="cita_directa", afirmacion="El agua es un derecho y hay que cuidarla", revisado="verificado"
    )
    assert _validar(afirmaciones=[a]).afirmaciones[0]["estado_verificacion"] == "verificado"


# --- demanda (contrato 1.2)

SENAL = {
    "senal_id": "prensa-2026-0001-d001",
    "doc_id": "d-1",
    "localizador": "§1",
    "municipio": "32010",
    "tema": "tema_a",
    "asunto": "falta de agua en la colonia",
    "tipo": "queja",
    "formulada_por": "ciudadania",
    "fragmento": "El agua es un derecho",
    "notas": "",
}


def _senal(**cambios: str) -> dict[str, str]:
    return {**SENAL, **cambios}


def test_sin_tabla_de_demanda_no_se_toca_la_demanda() -> None:
    r = _validar()
    assert r.demanda == [] and "demanda" not in r.ids_en_paquete


def test_una_senal_valida_entra_con_su_asunto_y_su_lote() -> None:
    r = _validar(demanda=[_senal()])
    (s,) = r.demanda
    assert (s["municipio"], s["asunto"], s["tipo"], s["lote_id"]) == (
        "32010",
        "falta de agua en la colonia",
        "queja",
        "prensa-2026-0001",
    )
    assert s["notas"] == "" and r.ids_en_paquete["demanda"] == {"prensa-2026-0001-d001"}


@pytest.mark.parametrize(
    ("cambio", "columna"),
    [
        ({"municipio": "Fresnillo"}, "municipio"),
        ({"municipio": "14025"}, "municipio"),  # fuera del estado
        ({"tipo": "opinion"}, "tipo"),
        ({"formulada_por": "vecina"}, "formulada_por"),
        ({"asunto": "  "}, "asunto"),
        ({"doc_id": "d-9"}, "doc_id"),
        ({"localizador": "§9"}, "localizador"),
    ],
)
def test_una_senal_invalida_se_detiene(cambio: dict[str, str], columna: str) -> None:
    r = _validar(demanda=[_senal(**cambio)])
    assert r.demanda == []
    assert any(p.miembro == "tablas/demanda.csv" and p.accion == "detener" for p in r.problemas)
    assert any(p.columna == columna for p in r.problemas)


def test_un_fragmento_que_no_coincide_entra_como_cita_por_verificar() -> None:
    r = _validar(demanda=[_senal(fragmento="Algo que la nota no dice en absoluto")])
    (s,) = r.demanda
    assert "cita por verificar" in s["notas"]
    assert ("tablas/demanda.csv", "cita_no_coincide", 2, "avisar") in _reglas(r)


def test_una_queja_sin_tema_del_catalogo_entra_igual_al_dolor() -> None:
    r = _validar(demanda=[_senal(tema="algo_nuevo")])
    assert r.demanda[0]["tema"] == "por_clasificar"
    assert any(t["clave"] == "por_clasificar" for t in r.temas)


def test_un_senal_id_repetido_se_detiene() -> None:
    r = _validar(demanda=[_senal(), _senal()])
    assert len(r.demanda) == 1


def test_una_parafrasis_no_se_compara_palabra_por_palabra() -> None:
    a = _afirmacion(forma="parafrasis", afirmacion="Resumen con otras palabras totalmente distintas")
    assert len(_validar(afirmaciones=[a]).afirmaciones) == 1


def test_un_ataque_sin_blanco_se_detiene() -> None:
    r = _validar(afirmaciones=[_afirmacion(tipo="ataque", blanco="")])
    assert r.afirmaciones == []
    assert ("tablas/afirmaciones.csv", "valor_fuera_catalogo", 2, "detener") in _reglas(r)
    assert any("blanco" in p.detalle for p in r.problemas)


def test_un_ataque_con_blanco_desconocido_se_detiene() -> None:
    assert _validar(afirmaciones=[_afirmacion(tipo="ataque", blanco="nadie")]).afirmaciones == []


def test_un_ataque_con_varios_blancos_los_guarda_todos() -> None:
    r = _validar(afirmaciones=[_afirmacion(tipo="ataque", blanco="gobierno_estatal;actor_b")])
    assert r.afirmaciones[0]["blancos"] == ["gobierno_estatal", "actor_b"]


def test_un_blanco_en_una_afirmacion_que_no_ataca_ni_defiende_se_ignora_con_aviso() -> None:
    r = _validar(afirmaciones=[_afirmacion(tipo="vision", blanco="gobierno_estatal")])
    assert r.afirmaciones[0]["blancos"] == []
    assert ("tablas/afirmaciones.csv", "valor_fuera_catalogo", 2, "avisar") in _reglas(r)


def test_municipios_validos_se_guardan_y_los_mal_escritos_se_ignoran_con_aviso() -> None:
    r = _validar(afirmaciones=[_afirmacion(municipios_clave="32010;3205;32056")])
    assert r.afirmaciones[0]["municipios"] == ["32010", "32056"]
    assert ("tablas/afirmaciones.csv", "clave_inexistente", 2, "avisar") in _reglas(r)


def test_un_municipio_de_otro_estado_se_conserva_con_aviso() -> None:
    r = _validar(afirmaciones=[_afirmacion(municipios_clave="14025")])
    assert r.afirmaciones[0]["municipios"] == ["14025"]
    assert ("tablas/afirmaciones.csv", "clave_inexistente", 2, "avisar") in _reglas(r)


def test_solo_se_guardan_las_menciones_que_coinciden_con_el_catalogo_y_el_resto_es_un_aviso_del_paquete() -> (
    None
):
    a = _afirmacion(actores_mencionados="Actor B;Una Persona Que No Esta;Partido X")
    r = _validar(afirmaciones=[a])
    assert r.afirmaciones[0]["mencionados"] == ["actor_b", "partido_x"]
    resumen = [p for p in r.problemas if p.miembro == "tablas/afirmaciones.csv" and p.fila is None]
    assert len(resumen) == 1 and resumen[0].accion == "avisar" and resumen[0].alcance == "archivo"
    assert "1" in resumen[0].detalle


def test_el_nombre_de_una_persona_no_mencionada_en_el_catalogo_no_queda_en_ninguna_fila() -> None:
    r = _validar(afirmaciones=[_afirmacion(actores_mencionados="Una Persona Que No Esta")])
    assert "Persona" not in str(r.afirmaciones)


def test_la_afirmacion_queda_marcada_como_importada() -> None:
    assert _validar().afirmaciones[0]["origen_registro"] == "importado"


# --- propuestas


def _propuesta(**cambios: str) -> dict[str, str]:
    base = {
        "propuesta_id": "prop-a-01",
        "actor_id": "actor_a",
        "tema": "tema_a",
        "ambito": "x",
        "descripcion_corta": "Una idea",
        "concrecion": "propuesta",
        "primera_mencion": "2026-10-01",
        "ultima_mencion": "2026-10-01",
        "num_menciones": "1",
        "afirmaciones": "lote_001-001",
        "municipios_clave": "32010",
        "notas": "",
    }
    return {**base, **cambios}


def test_una_propuesta_valida_pasa_con_sus_afirmaciones_y_municipios() -> None:
    r = _validar(propuestas=[_propuesta()])
    assert r.problemas == []
    assert r.propuestas[0]["afirmaciones"] == ["lote_001-001"] and r.propuestas[0]["municipios"] == ["32010"]


@pytest.mark.parametrize(
    "cambios",
    [
        {"afirmaciones": ""},
        {"afirmaciones": "no-existe"},
        {"actor_id": "actor_b"},
        {"concrecion": "enorme"},
        {"actor_id": "nadie"},
    ],
)
def test_una_propuesta_sin_afirmacion_valida_de_su_actor_se_detiene(cambios: dict[str, str]) -> None:
    r = _validar(propuestas=[_propuesta(**cambios)])
    assert r.propuestas == []
    assert any(
        p.miembro == "tablas/propuestas.csv" and p.accion == "detener" and p.fila == 2 for p in r.problemas
    )


def test_una_propuesta_cuya_afirmacion_se_detuvo_tambien_se_detiene() -> None:
    r = _validar(afirmaciones=[_afirmacion(tipo="chisme")], propuestas=[_propuesta()])
    assert r.afirmaciones == [] and r.propuestas == []


# --- cifras citadas


def _cifra(**cambios: str) -> dict[str, str]:
    base = {
        "cifra_id": "cif-001",
        "afirmacion_id": "lote_001-001",
        "actor_id": "actor_a",
        "fecha": "2026-10-01",
        "indicador": "empleos",
        "valor": "4000",
        "unidad": "empleos",
        "periodo_referido": "2026",
        "fuente_que_cita": "",
        "fuente_oficial_comparable": "IMSS",
        "valor_oficial": "",
        "estado": "por_verificar",
        "notas": "",
    }
    return {**base, **cambios}


def test_una_cifra_valida_guarda_valor_exacto() -> None:
    r = _validar(cifras_citadas=[_cifra(valor="4000.50")])
    assert r.cifras[0]["valor"] == Decimal("4000.50") and r.cifras[0]["valor_maximo"] is None


def test_un_rango_se_guarda_como_valor_y_valor_maximo() -> None:
    r = _validar(cifras_citadas=[_cifra(valor="4000-5000")])
    assert (r.cifras[0]["valor"], r.cifras[0]["valor_maximo"]) == (Decimal(4000), Decimal(5000))


def test_el_valor_oficial_es_opcional_y_numerico() -> None:
    assert _validar(cifras_citadas=[_cifra(valor_oficial="3900")]).cifras[0]["valor_oficial"] == Decimal(3900)
    assert _validar(cifras_citadas=[_cifra(valor_oficial="")]).cifras[0]["valor_oficial"] is None


@pytest.mark.parametrize(
    "cambios",
    [
        {"valor": "muchos"},
        {"valor": ""},
        {"valor": "5000-4000"},
        {"valor_oficial": "abc"},
        {"estado": "dudosa"},
        {"unidad": ""},
        {"afirmacion_id": "no-existe"},
        {"actor_id": "actor_b"},
    ],
)
def test_una_cifra_invalida_se_detiene(cambios: dict[str, str]) -> None:
    r = _validar(cifras_citadas=[_cifra(**cambios)])
    assert r.cifras == []
    assert any(p.miembro == "tablas/cifras_citadas.csv" and p.accion == "detener" for p in r.problemas)


TEXTO_CIFRAS = (
    "[titular] Un titular\n[§1] El agua es un derecho y hay que cuidarla.\n"
    "[§2] Se perdieron 4 mil empleos este año.\n[§3] Otro párrafo.\n[§4] Nada.\n"
    "[§5] En la región se reportaron 4000 empleos menos que en 2025.\n"
)


def test_la_cifra_se_cita_con_el_parrafo_que_la_contiene() -> None:
    r = _validar(cifras_citadas=[_cifra()], textos={"d-1": TEXTO_CIFRAS})
    c = r.cifras[0]
    # la afirmación cita §1, pero la cifra está escrita en §2 (el más cercano de los dos que la contienen)
    assert (c["ubicacion"], c["localizador"]) == ("vecino", "§2")
    assert not any(p.regla == "cifra_no_aparece" for p in r.problemas)


def test_la_cifra_en_el_parrafo_de_su_afirmacion_se_queda_ahi() -> None:
    afirmacion = _afirmacion(localizador="§5")
    r = _validar(afirmaciones=[afirmacion], cifras_citadas=[_cifra()], textos={"d-1": TEXTO_CIFRAS})
    assert (r.cifras[0]["ubicacion"], r.cifras[0]["localizador"]) == ("afirmacion", "§5")


def test_una_cifra_que_no_aparece_en_el_documento_entra_con_aviso() -> None:
    r = _validar(cifras_citadas=[_cifra(valor="7300")])
    assert (r.cifras[0]["ubicacion"], r.cifras[0]["localizador"]) == ("no_aparece", None)
    assert ("tablas/cifras_citadas.csv", "cifra_no_aparece", 2, "avisar") in _reglas(r)


def test_una_cifra_de_un_documento_sin_texto_no_avisa() -> None:
    afirmacion = _afirmacion(localizador="titular")
    r = _validar(afirmaciones=[afirmacion], cifras_citadas=[_cifra()], textos={})
    assert r.cifras[0]["ubicacion"] == "sin_texto"
    assert not any(p.regla == "cifra_no_aparece" for p in r.problemas)


# --- trayectoria


def _registro(**cambios: str) -> dict[str, str]:
    base = {
        "registro_id": "t-1",
        "actor_id": "actor_a",
        "fecha": "2013-03-12",
        "tipo": "iniciativa",
        "descripcion": "Una iniciativa",
        "autoria": "propia",
        "resultado": "Aprobada (2013-04-29)",
        "fuente_oficial_url": "https://gaceta.example/1",
        "notas": "",
    }
    return {**base, **cambios}


def test_una_iniciativa_valida_pasa() -> None:
    r = _validar(trayectoria=[_registro()])
    assert (
        r.problemas == []
        and r.trayectoria[0]["autoria"] == "propia"
        and r.trayectoria[0]["sentido_voto"] is None
    )


def test_la_autoria_vacia_queda_sin_dato_y_adhesion_se_conserva() -> None:
    assert _validar(trayectoria=[_registro(autoria="")]).trayectoria[0]["autoria"] is None
    assert _validar(trayectoria=[_registro(autoria="adhesion")]).trayectoria[0]["autoria"] == "adhesion"


@pytest.mark.parametrize(
    ("resultado", "sentido"),
    [
        ("A favor", "a_favor"),
        ("En contra", "en_contra"),
        ("Abstención", "abstencion"),
        ("Ausente", "ausente"),
    ],
)
def test_el_sentido_del_voto_se_deriva_del_resultado_de_una_votacion(resultado: str, sentido: str) -> None:
    r = _validar(trayectoria=[_registro(tipo="votacion", autoria="", resultado=resultado)])
    assert r.trayectoria[0]["sentido_voto"] == sentido


def test_una_votacion_con_resultado_desconocido_pasa_sin_sentido_y_con_aviso() -> None:
    r = _validar(trayectoria=[_registro(tipo="votacion", autoria="", resultado="Otra cosa")])
    assert r.trayectoria[0]["sentido_voto"] is None
    assert ("tablas/trayectoria.csv", "valor_fuera_catalogo", 2, "avisar") in _reglas(r)


@pytest.mark.parametrize(
    "cambios",
    [
        {"fuente_oficial_url": ""},
        {"tipo": "rumor"},
        {"fecha": "ayer"},
        {"actor_id": "nadie"},
        {"autoria": "sospecha"},
    ],
)
def test_un_registro_de_trayectoria_invalido_se_detiene(cambios: dict[str, str]) -> None:
    r = _validar(trayectoria=[_registro(**cambios)])
    assert r.trayectoria == []
    assert any(p.miembro == "tablas/trayectoria.csv" and p.accion == "detener" for p in r.problemas)


def test_una_candidatura_pasa_y_la_fecha_de_solo_anio_se_marca() -> None:
    r = _validar(
        trayectoria=[_registro(tipo="candidatura", autoria="", fecha="2016-01-01", fecha_precision="año")]
    )
    assert (r.trayectoria[0]["tipo"], r.trayectoria[0]["fecha_precision"]) == ("candidatura", "anio")


@pytest.mark.parametrize(
    ("crudo", "precision"), [("", "dia"), ("dia", "dia"), ("mes", "mes"), ("ANIO", "anio")]
)
def test_la_precision_de_la_fecha_acepta_sus_valores_y_vacio_es_dia(crudo: str, precision: str) -> None:
    assert (
        _validar(trayectoria=[_registro(fecha_precision=crudo)]).trayectoria[0]["fecha_precision"]
        == precision
    )


def test_una_precision_desconocida_pasa_como_dia_con_aviso() -> None:
    r = _validar(trayectoria=[_registro(fecha_precision="trimestre")])
    assert r.trayectoria[0]["fecha_precision"] == "dia"
    assert ("tablas/trayectoria.csv", "valor_fuera_catalogo", 2, "avisar") in _reglas(r)


def test_el_tema_de_la_fuente_se_limpia_y_no_repite_etiquetas() -> None:
    r = _validar(trayectoria=[_registro(tema_fuente=" Salud ;Economía;; Salud")])
    assert r.trayectoria[0]["tema_fuente"] == "Salud;Economía"
    assert _validar(trayectoria=[_registro()]).trayectoria[0]["tema_fuente"] == ""


def test_las_afirmaciones_ligadas_salen_de_las_notas_y_las_que_no_existen_se_ignoran_con_aviso() -> None:
    notas = "rol en el SITL: proponente; comisión: Salud; afirmaciones: lote_001-001,no-existe"
    r = _validar(trayectoria=[_registro(notas=notas)])
    assert r.trayectoria[0]["afirmaciones"] == ["lote_001-001"]
    assert ("tablas/trayectoria.csv", "clave_inexistente", 2, "avisar") in _reglas(r)


# --- conteos y fila


def test_la_fila_de_un_problema_cuenta_el_encabezado() -> None:
    docs = deepcopy(BASE["documentos"])
    docs.append({**docs[0], "doc_id": "d-2", "fecha": "mala", "url": "https://a.mx/2"})
    r = _validar(documentos=docs)
    assert [
        p.fila for p in r.problemas if p.accion == "detener" and p.miembro == "tablas/documentos.csv"
    ] == [3]


def test_filas_leidas_cuenta_todas_las_tablas_de_hechos_y_cargadas_solo_las_que_pasaron() -> None:
    docs = deepcopy(BASE["documentos"])
    docs.append({**docs[0], "doc_id": "d-2", "tipo": "radio", "url": "https://a.mx/2"})
    r = _validar(documentos=docs)
    assert (r.filas_leidas, r.filas_cargadas) == (3, 2)


# --- encuestas y sus resultados


def _encuesta(**cambios: str) -> dict[str, str]:
    base = {
        "encuesta_id": "enc_a_oct26",
        "casa": "Casa A",
        "cliente": "Medio A",
        "levantamiento_inicio": "2026-10-01",
        "levantamiento_fin": "2026-10-03",
        "muestra": "1000",
        "metodo": "vivienda",
        "margen_error": "3.1",
        "registrada_ieez": "por_verificar",
        "metodologia_publica": "si",
        "fuente_primaria_url": "",
        "fuente_medio_url": "https://a.mx/1",
        "notas": "",
    }
    return {**base, **cambios}


def _resultado(**cambios: str) -> dict[str, str]:
    base = {
        "resultado_id": "res_001",
        "encuesta_id": "enc_a_oct26",
        "escenario": "base",
        "actor_o_partido": "actor_a",
        "metrica": "intencion_bruta",
        "valor": "33.1",
        "nota": "",
    }
    return {**base, **cambios}


def test_una_encuesta_valida_se_normaliza_y_su_nota_del_medio_se_liga_al_documento_por_la_url() -> None:
    r = _validar(encuestas=[_encuesta()], encuestas_resultados=[_resultado()])
    assert r.problemas == []
    e = r.encuestas[0]
    assert (e["casa"], e["cliente"], e["muestra"], e["metodo"], e["margen_error"]) == (
        "Casa A",
        "Medio A",
        1000,
        "vivienda",
        Decimal("3.1"),
    )
    assert (e["levantamiento_inicio"], e["levantamiento_fin"]) == (date(2026, 10, 1), date(2026, 10, 3))
    assert (e["registrada_ante"], e["metodologia_publica"], e["documento"]) == ("por_verificar", True, "d-1")


def test_los_datos_que_la_casa_no_publica_quedan_vacios() -> None:
    e = _encuesta(
        levantamiento_inicio="", levantamiento_fin="", muestra="", metodo="", margen_error="", cliente=""
    )
    (fila,) = _validar(encuestas=[e]).encuestas
    assert [
        fila[c]
        for c in ("levantamiento_inicio", "levantamiento_fin", "muestra", "metodo", "margen_error", "cliente")
    ] == [None] * 6


@pytest.mark.parametrize(
    ("dicho", "guardado"), [("si", "ieez"), ("no", "no"), ("por_verificar", "por_verificar")]
)
def test_registrada_ieez_se_guarda_como_registrada_ante(dicho: str, guardado: str) -> None:
    assert _validar(encuestas=[_encuesta(registrada_ieez=dicho)]).encuestas[0]["registrada_ante"] == guardado


def test_si_la_nota_del_medio_no_esta_se_usa_la_fuente_primaria_y_si_ninguna_queda_sin_documento() -> None:
    docs = deepcopy(BASE["documentos"])
    docs[0]["url"] = "https://primaria.mx/x"
    e = _encuesta(fuente_medio_url="", fuente_primaria_url="https://primaria.mx/x")
    assert _validar(documentos=docs, encuestas=[e]).encuestas[0]["documento"] == "d-1"
    r = _validar(encuestas=[_encuesta(fuente_medio_url="https://otra.mx/9")])
    assert r.encuestas[0]["documento"] is None
    assert ("tablas/encuestas.csv", "clave_inexistente", 2, "avisar") in _reglas(r)
    assert _validar(encuestas=[_encuesta(fuente_medio_url="")]).encuestas[0]["documento"] is None


@pytest.mark.parametrize(
    "cambios",
    [
        {"casa": " "},
        {"levantamiento_inicio": "01/10/2026"},
        {"levantamiento_fin": "2026-09-30"},
        {"muestra": "mil"},
        {"muestra": "0"},
        {"muestra": "10.5"},
        {"margen_error": "-1"},
        {"margen_error": "poco"},
        {"metodo": "oraculo"},
        {"registrada_ieez": "quizá"},
        {"metodologia_publica": "tal vez"},
    ],
)
def test_una_encuesta_invalida_se_detiene(cambios: dict[str, str]) -> None:
    r = _validar(encuestas=[_encuesta(**cambios)], encuestas_resultados=[_resultado()])
    assert r.encuestas == [] and r.resultados == []  # y sus resultados se detienen con ella
    assert any(
        p.miembro == "tablas/encuestas.csv" and p.accion == "detener" and p.fila == 2 for p in r.problemas
    )
    assert any(
        p.miembro == "tablas/encuestas_resultados.csv" and p.regla == "clave_inexistente" for p in r.problemas
    )


def test_el_id_de_una_encuesta_repetido_detiene_la_segunda() -> None:
    r = _validar(encuestas=[_encuesta(), _encuesta(casa="Otra")])
    assert len(r.encuestas) == 1 and (
        "tablas/encuestas.csv",
        "territorio_faltante_o_duplicado",
        3,
        "detener",
    ) in _reglas(r)


def test_un_resultado_valido_guarda_su_valor_exacto() -> None:
    r = _validar(encuestas=[_encuesta()], encuestas_resultados=[_resultado()])
    assert r.problemas == [] and r.resultados[0]["valor"] == Decimal("33.1")
    assert (r.resultados[0]["actor"], r.resultados[0]["metrica"], r.resultados[0]["escenario"]) == (
        "actor_a",
        "intencion_bruta",
        "base",
    )


@pytest.mark.parametrize(
    "cambios",
    [
        {"metrica": "popularidad"},
        {"valor": "alto"},
        {"valor": "101"},
        {"valor": "-1"},
        {"escenario": ""},
        {"actor_o_partido": "nadie"},
        {"encuesta_id": "no-existe"},
    ],
)
def test_un_resultado_invalido_se_detiene(cambios: dict[str, str]) -> None:
    r = _validar(encuestas=[_encuesta()], encuestas_resultados=[_resultado(**cambios)])
    assert r.resultados == []
    assert any(
        p.miembro == "tablas/encuestas_resultados.csv" and p.accion == "detener" and p.fila == 2
        for p in r.problemas
    )


def test_el_saldo_publicado_puede_ser_negativo_pero_no_pasar_de_100() -> None:
    ok = _resultado(metrica="saldo_publicado", valor="-20")
    assert len(_validar(encuestas=[_encuesta()], encuestas_resultados=[ok]).resultados) == 1
    mal = _resultado(metrica="saldo_publicado", valor="-101")
    assert _validar(encuestas=[_encuesta()], encuestas_resultados=[mal]).resultados == []


def test_un_resultado_de_cualquier_tipo_de_actor_vale() -> None:
    r = _validar(
        encuestas=[_encuesta()],
        encuestas_resultados=[_resultado(actor_o_partido="partido_x", resultado_id="res_002")],
    )
    assert r.resultados[0]["actor"] == "partido_x"


def test_el_id_de_un_resultado_repetido_detiene_el_segundo() -> None:
    r = _validar(encuestas=[_encuesta()], encuestas_resultados=[_resultado(), _resultado(valor="10")])
    assert len(r.resultados) == 1
    assert ("tablas/encuestas_resultados.csv", "territorio_faltante_o_duplicado", 3, "detener") in _reglas(r)


def test_los_conteos_incluyen_encuestas_y_resultados() -> None:
    r = _validar(
        encuestas=[_encuesta()],
        encuestas_resultados=[_resultado(), _resultado(resultado_id="res_002", metrica="x")],
    )
    assert (r.filas_leidas, r.filas_cargadas) == (2 + 1 + 2, 2 + 1 + 1)
    assert r.ids_en_paquete["encuestas"] == {"enc_a_oct26"} and r.ids_en_paquete["encuestas_resultados"] == {
        "res_001",
        "res_002",
    }


def test_los_actores_de_resultados_que_no_estan_en_el_catalogo_se_listan_para_clasificarlos() -> None:
    from veta.entorno.dominio.discurso import actores_sin_catalogo

    filas = [
        _resultado(actor_o_partido="actor_a"),
        _resultado(actor_o_partido="otro_x"),
        _resultado(actor_o_partido="otro_x"),
        _resultado(actor_o_partido="otro_y"),
    ]
    assert actores_sin_catalogo(filas, ACTORES) == ["otro_x", "otro_y"]


# --- redes sociales y percepción (contrato 1.3)

DOC_REDES = {
    "doc_id": "fb-1",
    "tipo": "redes",
    "medio": "Facebook",
    "medio_propio": "no",
    "formato": "publicacion",
    "fecha": "2026-11-20",
    "titulo": "Publicación en el grupo «Vecinos de A» (1200 miembros)",
    "url": "",  # las ligas de redes quedan fuera de VETA (R5)
    "actor_principal": "",
    "notas": "",
}
TEXTO_REDES = "[titular] Publicación en el grupo\n[§1] Ya estamos hartos de los baches en la colonia.\n"


def _con_redes(**cambios: Any):  # type: ignore[no-untyped-def]
    docs = [*BASE["documentos"], DOC_REDES, *cambios.pop("mas_documentos", [])]
    textos = {"d-1": TEXTO, "fb-1": TEXTO_REDES, **cambios.pop("mas_textos", {})}
    return _validar(documentos=docs, textos=textos, **cambios)


def test_un_documento_de_redes_entra_sin_url_y_con_su_medio() -> None:
    r = _con_redes()
    d = next(x for x in r.documentos if x["doc_id"] == "fb-1")
    assert (d["tipo"], d["formato"], d["url"], d["medio"]) == ("redes", "publicacion", "", "facebook")
    assert not any(p.miembro == "tablas/documentos.csv" for p in r.problemas)


def test_dos_publicaciones_sin_url_no_chocan_entre_si() -> None:
    otra = {**DOC_REDES, "doc_id": "fb-2", "titulo": "Publicación en el grupo «Vecinos de B» (80 miembros)"}
    r = _con_redes(mas_documentos=[otra], mas_textos={"fb-2": TEXTO_REDES})
    assert {d["doc_id"] for d in r.documentos} == {"d-1", "fb-1", "fb-2"}


def test_una_encuesta_sin_url_no_se_liga_a_una_publicacion_sin_url() -> None:
    r = _con_redes(encuestas=[_encuesta(fuente_medio_url="", fuente_primaria_url="")])
    assert r.encuestas[0]["documento"] is None


PERCEPCION = {
    "percepcion_id": "inv-2026-0001-p001",
    "lote_id": "inv-2026-0001",
    "doc_id": "d-1",
    "localizador": "§1",
    "municipio": "32010",
    "sobre": "gobierno_estatal",
    "tono": "desfavorable",
    "quien": "ciudadania",
    "tema": "tema_a",
    "asunto": "hartazgo con el gobierno",
    "fragmento": "El agua es un derecho",
    "notas": "",
}


def _percepcion(**cambios: str) -> dict[str, str]:
    return {**PERCEPCION, **cambios}


def test_sin_tabla_de_percepcion_no_se_toca_la_percepcion() -> None:
    r = _validar()
    assert r.percepcion == [] and "percepcion" not in r.ids_en_paquete


def test_una_percepcion_valida_entra_con_su_cita_y_su_lote() -> None:
    r = _validar(percepcion=[_percepcion()])
    (p,) = r.percepcion
    assert (p["municipio"], p["sobre"], p["tono"], p["quien"], p["tema"], p["asunto"]) == (
        "32010",
        "gobierno_estatal",
        "desfavorable",
        "ciudadania",
        "tema_a",
        "hartazgo con el gobierno",
    )
    assert (p["cita"], p["cita_coincide"], p["lote_id"]) == ("El agua es un derecho", True, "inv-2026-0001")
    assert r.ids_en_paquete["percepcion"] == {"inv-2026-0001-p001"}
    assert not [x for x in r.problemas if x.miembro == "tablas/percepcion.csv"]
    assert (r.filas_leidas, r.filas_cargadas) == (3, 3)


def test_una_percepcion_estatal_entra_sin_municipio() -> None:
    (p,) = _validar(percepcion=[_percepcion(municipio="")]).percepcion
    assert p["municipio"] is None


@pytest.mark.parametrize("sobre", ["actor_a", "partido_x", "gobierno_estatal"])
def test_la_percepcion_es_sobre_un_actor_o_un_blanco_del_catalogo(sobre: str) -> None:
    assert _validar(percepcion=[_percepcion(sobre=sobre)]).percepcion[0]["sobre"] == sobre


@pytest.mark.parametrize(
    "quien", ["ciudadania", "organizacion", "politico", "columnista", "medio", "partido_propio"]
)
def test_quien_admite_los_valores_del_prototipo(quien: str) -> None:
    assert _validar(percepcion=[_percepcion(quien=quien)]).percepcion[0]["quien"] == quien


@pytest.mark.parametrize(
    ("cambio", "columna"),
    [
        ({"percepcion_id": ""}, "percepcion_id"),
        ({"municipio": "Jerez"}, "municipio"),
        ({"municipio": "14025"}, "municipio"),  # fuera del estado
        ({"sobre": "fulano_de_tal"}, "sobre"),  # nadie fuera del catálogo (R4, R5)
        ({"sobre": ""}, "sobre"),
        ({"tono": "neutral"}, "tono"),
        ({"quien": "vecina"}, "quien"),
        ({"asunto": "  "}, "asunto"),
        ({"doc_id": "d-9"}, "doc_id"),
        ({"localizador": "§9"}, "localizador"),
    ],
)
def test_una_percepcion_invalida_se_detiene(cambio: dict[str, str], columna: str) -> None:
    r = _validar(percepcion=[_percepcion(**cambio)])
    assert r.percepcion == []
    assert any(
        p.miembro == "tablas/percepcion.csv" and p.accion == "detener" and p.columna == columna
        for p in r.problemas
    )


def test_una_percepcion_con_cita_que_no_coincide_entra_por_verificar() -> None:
    r = _validar(percepcion=[_percepcion(fragmento="Algo que la nota no dice en absoluto")])
    (p,) = r.percepcion
    assert p["cita_coincide"] is False and "cita por verificar" in p["notas"]
    assert ("tablas/percepcion.csv", "cita_no_coincide", 2, "avisar") in _reglas(r)


def test_una_percepcion_sin_tema_del_catalogo_pasa_por_clasificar() -> None:
    r = _validar(percepcion=[_percepcion(tema="algo_nuevo")])
    assert r.percepcion[0]["tema"] == "por_clasificar"
    assert any(t["clave"] == "por_clasificar" for t in r.temas)


def test_un_percepcion_id_repetido_detiene_el_segundo() -> None:
    r = _validar(percepcion=[_percepcion(), _percepcion()])
    assert len(r.percepcion) == 1
    assert ("tablas/percepcion.csv", "territorio_faltante_o_duplicado", 3, "detener") in _reglas(r)


def test_sin_lote_id_el_lote_sale_del_id() -> None:
    (p,) = _validar(percepcion=[_percepcion(lote_id="")]).percepcion
    assert p["lote_id"] == "inv-2026-0001"


def test_la_percepcion_de_una_publicacion_de_redes_entra() -> None:
    p = _percepcion(doc_id="fb-1", fragmento="Ya estamos hartos de los baches en la colonia", municipio="")
    r = _con_redes(percepcion=[p])
    assert r.percepcion[0]["doc_id"] == "fb-1"


def test_la_senal_de_demanda_guarda_su_cita_y_si_coincide() -> None:
    (s,) = _validar(demanda=[_senal()]).demanda
    assert (s["cita"], s["cita_coincide"]) == ("El agua es un derecho", True)
    (s,) = _validar(demanda=[_senal(fragmento="Nada que ver con la nota")]).demanda
    assert s["cita_coincide"] is False
