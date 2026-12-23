"""Las reglas portadas dan lo mismo que el prototipo con las mismas entradas (criterio de E10).

Los valores esperados salen de `tests/datos/prototipo_sintetico.json`, que se generó corriendo el código real
de `recoleccion/` (p2.limpiar, p3_depurar, l1_armar_lotes, v4_compactar y x1_validar_integrar) sobre textos
sintéticos, en dos corridas. Ninguno se escribe a mano.
"""

import csv
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from veta.entorno.dominio import citas, texto
from veta.entorno.dominio.depuracion import (
    Candidato,
    DocumentoDepurado,
    TextoComparable,
    depurar,
    grupos_de_boletin,
)
from veta.entorno.dominio.fragmentos import cobertura_de_cita, normalizar
from veta.entorno.dominio.lotes import DocumentoParaLote, empaquetar, numerar, seleccionar, siguiente_lote_id
from veta.entorno.dominio.parametros import ParametrosRecoleccion, leer_parametros
from veta.entorno.dominio.video import Segmento, fragmentos_de_video

BACKEND = Path(__file__).resolve().parents[4]
REF: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parents[1] / "datos" / "prototipo_sintetico.json").read_text(encoding="utf-8")
)


def _csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def p() -> ParametrosRecoleccion:
    return leer_parametros(_csv(BACKEND / "catalogos" / "discurso" / "parametros.csv"))


def test_la_semilla_de_parametros_trae_las_constantes_del_prototipo(p: ParametrosRecoleccion) -> None:
    c = REF["constantes"]
    assert (p.tejas_k, p.umbral_misma_pieza, p.umbral_derivada) == (
        c["K"],
        c["UMBRAL_MISMA"],
        c["UMBRAL_DERIVADA"],
    )
    assert (p.min_palabras_comparar, p.min_repeticiones_plantilla) == (
        c["MIN_PALABRAS_COMPARAR"],
        c["MIN_REPETICIONES"],
    )
    assert (p.pausa_bloque_seg, p.max_bloque_seg, p.umbral_dudoso) == (
        c["PAUSA"],
        c["MAX_BLOQUE"],
        c["DUDOSO"],
    )
    assert (p.palabras_lote, p.min_palabras_texto, p.umbral_cita) == (
        c["PALABRAS_LOTE"],
        c["MIN_PALABRAS_TEXTO"],
        c["UMBRAL_CITA"],
    )


def _medios_por_dominio() -> dict[str, dict[str, str]]:
    return {m["dominio"]: m for m in REF["medios"]}


@pytest.mark.parametrize("caso", REF["utilidades"], ids=lambda c: c["titulo"] or "vacio")
def test_ids_url_canonica_dominio_y_medio_como_el_prototipo(caso: dict[str, str]) -> None:
    assert texto.huella(caso["titulo"], caso["medio"]) == caso["huella"]
    assert normalizar(caso["titulo"]) == caso["normalizar"]
    assert texto.url_canonica(caso["url"]) == caso["url_canonica"]
    assert texto.dominio_de(caso["url"]) == caso["dominio"]
    m = texto.medio_de(caso["url"], _medios_por_dominio())
    assert (m or {}).get("medio", "") == caso["medio_de"]


def test_la_limpieza_quita_las_mismas_lineas() -> None:
    reglas = texto.reglas_de_limpieza(REF["limpieza"]["reglas"])
    assert texto.limpiar(REF["limpieza"]["entrada"], reglas) == REF["limpieza"]["salida"]


# ---------------------------------------------------------------- depuración


def _patrones() -> dict[str, re.Pattern[str] | None]:
    """El aspirante y los rivales, con sus patrones partidos por `|` como en el paquete de E2."""
    return {
        a["actor"]: texto.patron_de_actor(a["patrones"].split("|"))
        for a in REF["actores"]
        if a["rol"] in ("aspirante", "rival")
    }


def _rivales() -> list[str]:
    return [a["actor"] for a in REF["actores"] if a["rol"] == "rival"]


def _candidatos(filas: list[dict[str, str]]) -> list[Candidato]:
    return [
        Candidato(
            id=f["id"],
            actores=tuple(x for x in f["actor"].split(";") if x),
            origen=f["origen"],
            medio=f["medio"],
            dominio=f["dominio"],
            medio_propio=f["medio_propio"] == "si",
            fecha_publicacion=f["fecha_publicacion"],
            titulo=f["titulo"],
            url=f["url"],
            estado_texto=f["estado_texto"],
            palabras=int(f["n_palabras"]) if f["n_palabras"] else None,
        )
        for f in filas
    ]


def _depurar(corrida: dict[str, Any], p: ParametrosRecoleccion) -> list[DocumentoDepurado]:
    medios = _medios_por_dominio()
    return depurar(
        _candidatos(corrida["candidatos"]),
        corrida["textos"],
        patrones=_patrones(),
        columnas=[normalizar(c) for c in REF["columnas"]],
        nombre_de_medio=lambda url: (texto.medio_de(url, medios) or {}).get("medio"),
        origen_preferido="wp_api",
        parametros=p,
    )


def _como_prototipo(d: DocumentoDepurado) -> dict[str, str]:
    principal = d.relevancia["lalo"]
    rivales = [
        f"{x}:{d.relevancia[x].nivel}"
        for x in _rivales()
        if d.relevancia[x].nivel not in ("ruido", "por_revisar")
    ]
    return {
        "doc_id": d.doc_id,
        "actor": ";".join(d.actores),
        "tipo_pieza": d.tipo_pieza,
        "medio": d.medio,
        "fecha_publicacion": d.fecha_publicacion,
        "origenes": "+".join(d.origenes),
        "estado_texto": d.estado_texto,
        "n_palabras": "" if d.palabras is None else str(d.palabras),
        "menciones": "" if principal.menciones is None else str(principal.menciones),
        "relevancia": principal.nivel,
        "relevancia_rivales": ";".join(rivales),
        "grupo_boletin": d.grupo_boletin or "",
        "n_copias": str(d.copias),
        "medios_copia": " ; ".join(d.medios_copia),
        "representante": "si" if d.representante else "no",
        "derivada_de": f"{d.derivada_de[0]} ({d.derivada_de[1]:.2f})" if d.derivada_de else "",
    }


@pytest.mark.parametrize("n", [0, 1], ids=["corrida1", "corrida2"])
def test_depuracion_da_los_mismos_documentos_relevancia_y_boletines(n: int, p: ParametrosRecoleccion) -> None:
    corrida = REF["corridas"][n]
    esperados = corrida["depuracion"]["documentos"]
    obtenidos = [_como_prototipo(d) for d in _depurar(corrida, p)]
    columnas = list(obtenidos[0])
    assert [{k: e[k] for k in columnas} for e in esperados] == obtenidos


@pytest.mark.parametrize("n", [0, 1], ids=["corrida1", "corrida2"])
def test_el_texto_limpio_sin_plantilla_es_el_mismo(n: int, p: ParametrosRecoleccion) -> None:
    corrida = REF["corridas"][n]
    obtenidos = {d.doc_id: d.texto for d in _depurar(corrida, p) if d.texto}
    assert obtenidos == corrida["depuracion"]["limpios"]


def test_la_referencia_cubre_los_casos_que_importan(p: ParametrosRecoleccion) -> None:
    """Que la referencia sintética ejercite cada regla (si no, las comparaciones no prueban nada)."""
    docs = [d for c in REF["corridas"] for d in c["depuracion"]["documentos"]]
    niveles = {d["relevancia"] for d in docs} | {
        x.split(":")[1] for d in docs for x in d["relevancia_rivales"].split(";") if x
    }
    assert {"protagonista", "mencionado", "ruido", "protagonista_sin_texto", "por_revisar"} <= niveles
    assert any(d["grupo_boletin"] for d in docs) and any(d["derivada_de"] for d in docs)
    assert {"columna", "entrevista", "encuesta", "nota"} <= {d["tipo_pieza"] for d in docs}
    assert any("+" in d["origenes"] for d in docs)
    assert any(d["representante"] == "no" for d in docs)


# ---------------------------------------------------------------- lotes


def _lotes_de_registro(registro: list[dict[str, str]]) -> list[tuple[str, list[tuple[str, int]], list[str]]]:
    """(fuente, documentos con texto, titulares) por lote, en el orden del registro."""
    orden: dict[str, tuple[str, list[tuple[str, int]], list[str]]] = {}
    for r in registro:
        _fuente, docs, tits = orden.setdefault(r["lote_id"], (r["fuente"], [], []))
        if r["palabras"] == "0":
            tits.append(r["doc_id"])
        else:
            docs.append((r["doc_id"], int(r["palabras"])))
    return list(orden.values())


def _para_lote(docs: list[DocumentoDepurado]) -> list[DocumentoParaLote]:
    return [
        DocumentoParaLote(
            doc_id=d.doc_id,
            niveles={a: r.nivel for a, r in d.relevancia.items()},
            representante=d.representante,
            tiene_texto=bool(d.texto),
            palabras=len(d.texto.split()),
        )
        for d in docs
    ]


def _correr_lotes(
    docs: list[DocumentoParaLote], registro: list[dict[str, str]], palabras: int
) -> list[tuple[str, list[tuple[str, int]], list[str]]]:
    """Reproduce una corrida del prototipo (prensa y luego rivales) con la selección genérica."""
    salida: list[tuple[str, list[tuple[str, int]], list[str]]] = []
    ya = {r["doc_id"] for r in registro}
    leidos = {r["doc_id"] for r in registro if r["fuente"] == "prensa" and r["palabras"] != "0"}
    sel, tits = seleccionar(
        docs,
        actores=["lalo"],
        niveles=["protagonista", "mencionado"],
        ya_leidos_con_texto=leidos,
        ya_en_lote=ya,
    )
    for lote in empaquetar([(d.doc_id, d.palabras) for d in sel], [d.doc_id for d in tits], palabras):
        salida.append(("prensa", lote.documentos, lote.titulares))
    riv = [r for r in registro if r["fuente"] == "rivales"]
    leidos_r = {r["doc_id"] for r in riv if r["palabras"] != "0"}
    sel, tits = seleccionar(
        docs,
        actores=_rivales(),
        niveles=["protagonista"],
        ya_leidos_con_texto=leidos_r,
        ya_en_lote={r["doc_id"] for r in riv},
    )
    for lote in empaquetar([(d.doc_id, d.palabras) for d in sel], [d.doc_id for d in tits], palabras):
        salida.append(("rivales", lote.documentos, lote.titulares))
    return salida


def test_los_lotes_de_cada_corrida_son_los_del_prototipo(p: ParametrosRecoleccion) -> None:
    previo: list[dict[str, str]] = []
    for corrida in REF["corridas"]:
        registro = corrida["lotes"]["registro"]
        nuevos = registro[len(previo) :]
        docs = _para_lote(_depurar(corrida, p))
        # La referencia se generó con lotes de 300 palabras para forzar varios lotes por corrida.
        assert _correr_lotes(docs, previo, 300) == _lotes_de_registro(nuevos)
        previo = registro


def _partir_lote(texto_lote: str) -> dict[str, dict[str, str]]:
    """Lee el texto de un lote del prototipo: por doc_id, sus partes en orden (como `x1.partir_lote`)."""
    docs: dict[str, dict[str, str]] = {}
    actual: dict[str, str] | None = None
    for linea in texto_lote.splitlines():
        m = re.match(r"=== DOC (\S+) \|", linea)
        if m:
            actual = docs.setdefault(m.group(1), {})
            continue
        m = re.match(r"(\S+) \| \d{4}-\d{2}-\d{2} \| .* \| propio: \w+ \| (.*)$", linea)
        if m and m.group(1) not in docs and linea.startswith("p-"):
            docs[m.group(1)] = {"titular": m.group(2)}
            continue
        if actual is None:
            continue
        if linea.startswith(("TITULAR: ", "TITULO: ")):
            actual["titular"] = linea.split(": ", 1)[1]
        m = re.match(r"\[(§\d+|\d{2}:\d{2}:\d{2})\] (.*)", linea)
        if m:
            actual[m.group(1)] = m.group(2)
    return docs


def test_los_parrafos_numerados_son_los_del_lote_del_prototipo(p: ParametrosRecoleccion) -> None:
    corrida = REF["corridas"][1]
    docs = {d.doc_id: d for d in _depurar(corrida, p)}
    revisados = 0
    for texto_lote in corrida["lotes"]["lotes"].values():
        for doc_id, partes in _partir_lote(texto_lote).items():
            if len(partes) == 1:  # titular sin texto
                continue
            d = docs[doc_id]
            assert {f.localizador: f.texto for f in numerar(d.titulo, d.texto)} == partes
            revisados += 1
    assert revisados > 0


def test_los_ids_de_lote_de_veta_no_chocan_con_los_del_prototipo() -> None:
    existentes = [r["lote_id"] for r in REF["corridas"][1]["lotes"]["registro"]]
    nuevo = siguiente_lote_id("prensa", 2026, existentes)
    assert nuevo not in existentes
    assert siguiente_lote_id("prensa", 2026, [*existentes, nuevo]) != nuevo


# ---------------------------------------------------------------- video


def test_los_bloques_de_video_son_los_del_prototipo(p: ParametrosRecoleccion) -> None:
    segmentos = [Segmento(**s) for s in REF["video"]["segmentos"]]
    obtenidos = [f"[{f.localizador}] {f.texto}" for f in fragmentos_de_video(segmentos, p)]
    assert obtenidos == REF["video"]["bloques"]
    assert any("⟨?⟩" in b for b in obtenidos)


# ---------------------------------------------------------------- validador de citas

_REGLAS_DEL_PROTOTIPO = [
    ("en lotes de rivales la columna actor es obligatoria", citas.ACTOR_OBLIGATORIO),
    ("no está en config/actores.csv", citas.ACTOR_DESCONOCIDO),
    ("no está en config/temas.csv", citas.TEMA_FUERA),
    ("no es válido", citas.VALOR_FUERA),
    ("doc_id no está en el lote", citas.DOCUMENTO_FUERA),
    ("no existe en el documento", citas.LOCALIZADOR_INEXISTENTE),
    ("minuto fuera del video", citas.MINUTO_FUERA),
    ("la cita directa no aparece casi textual", citas.CITA_NO_COINCIDE),
    ("no está en el catálogo", citas.MUNICIPIO_DESCONOCIDO),
    ("hablante dudoso", citas.HABLANTE_DUDOSO),
]


def _salida_del_prototipo(salida: str) -> set[tuple[int, str, str]]:
    marcas = set()
    for linea in salida.splitlines():
        m = re.match(r"\s+\[(error|aviso)\] fila (\d+)", linea)
        if not m:
            continue
        regla = next(r for frase, r in _REGLAS_DEL_PROTOTIPO if frase in linea)
        marcas.add((int(m.group(2)), m.group(1), regla))
    return marcas


def _catalogos_cerrados() -> Mapping[str, set[str]]:
    dominios = _csv(BACKEND / "catalogos" / "dominios.csv")
    por_catalogo = {
        "forma": "dom_forma_afirmacion",
        "hablante_confianza": "dom_confianza_hablante",
        "tipo": "dom_tipo_afirmacion",
        "concrecion": "dom_concrecion",
    }
    return {
        campo: {d["clave"] for d in dominios if d["catalogo"] == cat} for campo, cat in por_catalogo.items()
    }


@pytest.mark.parametrize("caso", REF["citas"], ids=lambda c: c["lote_id"])
def test_el_validador_marca_los_mismos_errores_y_avisos(
    caso: dict[str, Any], p: ParametrosRecoleccion
) -> None:
    obtenidas = citas.validar_como_prototipo(
        caso["filas"],
        _partir_lote(caso["lote"]),
        actores={a["actor"] for a in REF["actores"]},
        actor_por_omision="lalo",
        lote_de_rivales=caso["lote_id"].startswith("rivales"),
        temas=set(REF["temas"]),
        catalogos=_catalogos_cerrados(),
        municipios={normalizar(m) for m in REF["municipios"]},
        umbral_cita=p.umbral_cita,
    )
    esperadas = _salida_del_prototipo(caso["salida"])
    assert esperadas, "la referencia debe traer errores o avisos"
    assert {(i.fila, i.tipo, i.regla) for i in obtenidas} == esperadas


def test_la_cita_que_solo_esta_en_el_parrafo_vecino_pasa_en_el_prototipo_y_no_en_veta(
    p: ParametrosRecoleccion,
) -> None:
    """Fila 2 de la referencia: el prototipo acepta los vecinos; la captura de VETA compara con el fragmento
    exacto (como el importador de E2) y la deja «por verificar»."""
    caso = REF["citas"][0]
    fila = caso["filas"][1]
    partes = _partir_lote(caso["lote"])[fila["doc_id"]]
    assert citas.cobertura_con_vecinos(fila["afirmacion"], fila["localizador"], partes) >= p.umbral_cita
    assert cobertura_de_cita(fila["afirmacion"], partes[fila["localizador"]]) < p.umbral_cita


@pytest.mark.parametrize("n", [0, 1], ids=["corrida1", "corrida2"])
def test_los_grupos_de_boletin_en_el_momento_son_los_del_prototipo(n: int, p: ParametrosRecoleccion) -> None:
    """E9: los grupos se recalculan sobre los textos ya limpios (como están en plata) y salen los mismos."""
    corrida = REF["corridas"][n]
    docs = corrida["depuracion"]["documentos"]
    limpios = corrida["depuracion"]["limpios"]
    textos = [
        TextoComparable(d["doc_id"], d["fecha_publicacion"], limpios[d["doc_id"]])
        for d in docs
        if d["doc_id"] in limpios
    ]
    esperados = {d["doc_id"]: d["grupo_boletin"] for d in docs if d["grupo_boletin"]}
    assert esperados and grupos_de_boletin(textos, p) == esperados
