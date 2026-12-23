"""Comparación con las salidas guardadas del prototipo (criterio de E10). Usa los datos reales de
`recoleccion/`, que nunca entran al repositorio: se conecta la carpeta de solo lectura al correr la prueba
(`docker compose run -v .../recoleccion:/prototipo:ro -e VETA_PROTOTIPO=/prototipo`). Sin ella, se omite.

Si algo no coincide, el mensaje dice qué documentos y por qué, sin volcar sus textos.
"""

import csv
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest

from veta.entorno.dominio import citas, texto
from veta.entorno.dominio.depuracion import Candidato, depurar
from veta.entorno.dominio.fragmentos import normalizar
from veta.entorno.dominio.lotes import empaquetar, numerar
from veta.entorno.dominio.parametros import ParametrosRecoleccion, leer_parametros
from veta.entorno.dominio.video import Segmento, fragmentos_de_video

RAIZ = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe"))
CONFIG, DATOS = RAIZ / "config", RAIZ / "datos"
BACKEND = Path(__file__).resolve().parents[4]

pytestmark = pytest.mark.skipif(
    not (DATOS / "prensa" / "documentos.csv").is_file(), reason="VETA_PROTOTIPO no apunta a recoleccion/"
)


def _csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def p() -> ParametrosRecoleccion:
    return leer_parametros(_csv(BACKEND / "catalogos" / "discurso" / "parametros.csv"))


def _resumen(diferencias: dict[str, list[str]], limite: int = 15) -> str:
    return "; ".join(
        f"{k}: {v[:limite]}{'…' if len(v) > limite else ''} ({len(v)})" for k, v in diferencias.items()
    )


@pytest.fixture(scope="module")
def depuracion(p: ParametrosRecoleccion) -> tuple[list[Any], dict[str, dict[str, str]]]:
    actores = _csv(CONFIG / "actores.csv")
    medios = {m["dominio"]: m for m in _csv(CONFIG / "medios.csv")}
    candidatos = _csv(DATOS / "prensa" / "candidatos.csv")
    textos = {
        c["id"]: (DATOS / "prensa" / "textos" / f"{c['id']}.txt").read_text(encoding="utf-8")
        for c in candidatos
        if (DATOS / "prensa" / "textos" / f"{c['id']}.txt").exists()
    }
    docs = depurar(
        [
            Candidato(
                c["id"],
                tuple(x for x in c["actor"].split(";") if x),
                c["origen"],
                c["medio"],
                c["dominio"],
                c["medio_propio"] == "si",
                c["fecha_publicacion"],
                c["titulo"],
                c["url"],
                c["estado_texto"],
                int(c["n_palabras"]) if c["n_palabras"] else None,
            )
            for c in candidatos
        ],
        textos,
        patrones={
            a["actor"]: texto.patron_de_actor(a["patrones"].split("|"))
            for a in actores
            if a["rol"] in ("aspirante", "rival")
        },
        columnas=[normalizar(c["nombre"]) for c in _csv(CONFIG / "columnas.csv")],
        nombre_de_medio=lambda url: (texto.medio_de(url, medios) or {}).get("medio"),
        origen_preferido="wp_api",
        parametros=p,
    )
    return docs, {d["doc_id"]: d for d in _csv(DATOS / "prensa" / "documentos.csv")}


def test_depuracion_contra_documentos_csv(depuracion: tuple[list[Any], dict[str, dict[str, str]]]) -> None:
    docs, esperados = depuracion
    actores = _csv(CONFIG / "actores.csv")
    rivales = [a["actor"] for a in actores if a["rol"] == "rival"]
    aspirante = next(a["actor"] for a in actores if a["rol"] == "aspirante")
    diferencias: dict[str, list[str]] = defaultdict(list)
    assert {d.doc_id for d in docs} == set(esperados)
    for d in docs:
        e = esperados[d.doc_id]
        propia = d.relevancia[aspirante]
        obtenido = {
            "tipo_pieza": d.tipo_pieza,
            "relevancia": propia.nivel,
            "menciones": "" if propia.menciones is None else str(propia.menciones),
            "relevancia_rivales": ";".join(
                f"{x}:{d.relevancia[x].nivel}"
                for x in rivales
                if d.relevancia[x].nivel not in ("ruido", "por_revisar")
            ),
            "grupo_boletin": d.grupo_boletin or "",
            "n_copias": str(d.copias),
            "representante": "si" if d.representante else "no",
            "derivada_de": f"{d.derivada_de[0]} ({d.derivada_de[1]:.2f})" if d.derivada_de else "",
            "n_palabras": "" if d.palabras is None else str(d.palabras),
        }
        for campo, valor in obtenido.items():
            if valor != e[campo]:
                diferencias[campo].append(d.doc_id)
    assert not diferencias, _resumen(diferencias)


def test_texto_limpio_contra_limpios(depuracion: tuple[list[Any], dict[str, dict[str, str]]]) -> None:
    docs, esperados = depuracion
    distintos = []
    for d in docs:
        ruta = esperados[d.doc_id]["texto_ruta"]
        if not ruta:
            continue
        if (RAIZ / ruta.replace("\\", "/")).read_text(encoding="utf-8") != d.texto:
            distintos.append(d.doc_id)
    assert not distintos, f"{len(distintos)} textos distintos: {distintos[:15]}"


def _corridas(registro: list[dict[str, str]]) -> list[list[dict[str, str]]]:
    """Filas del registro agrupadas por corrida (misma fecha de generación) y fuente."""
    grupos: dict[tuple[str, str], list[dict[str, str]]] = {}
    for r in registro:
        grupos.setdefault((r["fecha"], r["fuente"]), []).append(r)
    return list(grupos.values())


def test_empaquetado_contra_el_registro_de_lotes(p: ParametrosRecoleccion) -> None:
    registro = _csv(DATOS / "lotes" / "registro.csv")
    distintas = []
    for filas in _corridas(registro):
        if filas[0]["fuente"] not in ("prensa", "rivales"):
            continue
        con_texto = [(r["doc_id"], int(r["palabras"])) for r in filas if r["palabras"] != "0"]
        titulares = [r["doc_id"] for r in filas if r["palabras"] == "0"]
        obtenido = [
            [i for i, _ in lote.documentos] + lote.titulares
            for lote in empaquetar(con_texto, titulares, p.palabras_lote)
        ]
        esperado: dict[str, list[str]] = {}
        for r in filas:
            esperado.setdefault(r["lote_id"], []).append(r["doc_id"])
        if obtenido != list(esperado.values()):
            distintas.append(f"{filas[0]['fuente']} {filas[0]['fecha'][:16]} ({', '.join(esperado)})")
    assert not distintas, f"{len(distintas)} corridas con otro corte: {distintas}"


def _partir_lote(t: str) -> dict[str, dict[str, str]]:
    docs: dict[str, dict[str, str]] = {}
    actual: dict[str, str] | None = None
    for linea in t.splitlines():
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


def test_parrafos_numerados_contra_los_lotes_de_prensa(
    depuracion: tuple[list[Any], dict[str, dict[str, str]]],
) -> None:
    docs = {d.doc_id: d for d in depuracion[0]}
    distintos: list[str] = []
    cambiados: list[str] = []
    pegados: list[str] = []
    revisados = 0
    for ruta in sorted((DATOS / "lotes").glob("*.txt")):
        if not ruta.name.startswith(("prensa_", "rivales_")):
            continue
        for doc_id, partes in _partir_lote(ruta.read_text(encoding="utf-8")).items():
            if len(partes) == 1 or doc_id not in docs:
                continue
            revisados += 1
            d = docs[doc_id]
            ahora = {f.localizador: f.texto for f in numerar(d.titulo, d.texto)}
            if ahora == partes:
                continue
            if _solo_quito_lineas(partes, ahora):
                cambiados.append(f"{ruta.stem}:{doc_id}")
            elif d.estado_texto == "manual":
                # Entró con un texto corto y después se pegó completo a mano: el prototipo no lo vuelve a
                # meter a un lote (solo lo hace con los titulares sin texto). Hueco anotado para la sesión 3.
                pegados.append(f"{ruta.stem}:{doc_id}")
            else:
                distintos.append(f"{ruta.stem}:{doc_id}")
    assert revisados
    # Explicado: la plantilla de un medio crece al llegar más notas de su dominio, así que el texto limpio de
    # hoy puede tener menos líneas que el que se leyó en un lote anterior. Eso no es una diferencia del port.
    print(f"{len(cambiados)} de {revisados} con líneas de plantilla quitadas después del lote: {cambiados}")
    print(f"{len(pegados)} con el texto pegado a mano después del lote: {pegados}")
    assert not distintos, f"{len(distintos)} de {revisados} documentos con otro texto: {distintos[:20]}"


def _solo_quito_lineas(antes: dict[str, str], ahora: dict[str, str]) -> bool:
    """El texto de hoy es el del lote con algunas líneas menos (mismo titular, mismo orden)."""
    if antes.get("titular") != ahora.get("titular"):
        return False
    previas = iter([v for k, v in antes.items() if k != "titular"])
    return all(any(x == linea for x in previas) for linea in (v for k, v in ahora.items() if k != "titular"))


def test_bloques_contra_las_transcripciones_compactas(p: ParametrosRecoleccion) -> None:
    distintos: list[str] = []
    repetidos: list[str] = []
    revisados = 0
    for ruta in sorted((DATOS / "videos" / "transcripciones").glob("*.json")):
        compacto = DATOS / "videos" / "compactos" / f"{ruta.stem}.txt"
        if not compacto.exists():
            continue
        doc = json.loads(ruta.read_text(encoding="utf-8"))
        segmentos = [Segmento(s["inicio"], s["fin"], s["texto"], s["avg_logprob"]) for s in doc["segmentos"]]
        esperadas = [x for x in compacto.read_text(encoding="utf-8").splitlines() if x.startswith("[")]
        marcas = [x.split("]", 1)[0] for x in esperadas]
        if len(marcas) != len(set(marcas)):
            repetidos.append(ruta.stem)
            continue
        revisados += 1
        if [f"[{f.localizador}] {f.texto}" for f in fragmentos_de_video(segmentos, p)] != esperadas:
            distintos.append(ruta.stem)
    assert revisados and not repetidos, f"videos con marcas repetidas en el prototipo: {repetidos}"
    assert not distintos, f"videos con otros bloques: {distintos}"


def test_los_lotes_integrados_no_tienen_errores_en_el_validador_portado(p: ParametrosRecoleccion) -> None:
    """El prototipo solo integra lotes sin errores: el validador portado tampoco debe encontrarles ninguno."""
    from veta.entorno.tests.unidad.test_recoleccion_prototipo import _catalogos_cerrados

    actores = {a["actor"] for a in _csv(CONFIG / "actores.csv")}
    temas = {t["tema"] for t in _csv(CONFIG / "temas.csv")}
    municipios = {normalizar(m["municipio"]) for m in _csv(CONFIG / "municipios.csv")}
    integrados = {r["lote_id"] for r in _csv(DATOS / "lotes" / "registro.csv") if r["estado"] == "extraido"}
    con_error: dict[str, list[str]] = {}
    for lote in sorted(integrados):
        resultado = DATOS / "extraccion" / "resultados" / f"{lote}.csv"
        if not resultado.exists():
            continue
        errores = [
            i
            for i in citas.validar_como_prototipo(
                _csv(resultado),
                _partir_lote((DATOS / "lotes" / f"{lote}.txt").read_text(encoding="utf-8")),
                actores=actores,
                actor_por_omision="lalo",
                lote_de_rivales=lote.startswith("rivales"),
                temas=temas,
                catalogos=_catalogos_cerrados(),
                municipios=municipios,
                umbral_cita=p.umbral_cita,
            )
            if i.tipo == citas.ERROR
        ]
        if errores:
            con_error[lote] = sorted({f"fila {i.fila}: {i.regla}" for i in errores})
    assert not con_error, con_error
