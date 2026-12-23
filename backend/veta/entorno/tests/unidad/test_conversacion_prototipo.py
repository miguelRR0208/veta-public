"""Unidad con los datos reales del prototipo (E9, sesión 1): la matriz de temas, los ataques y defensas por
blanco y el medio propio del candidato reproducen las secciones de control de `validacion.md`.

Necesita `recoleccion/` montada de solo lectura (`docker compose run -v .../recoleccion:/prototipo:ro
-e VETA_PROTOTIPO=/prototipo`). Sin ella, se omite. Los valores esperados se leen de `validacion.md`; los
actores salen de los datos, no del código.
"""

import ast
import csv
import os
import re
from datetime import date
from pathlib import Path

import pytest

from veta.entorno.dominio import conversacion as c

VETA = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe")) / "datos" / "veta"
pytestmark = pytest.mark.skipif(
    not (VETA / "validacion.md").is_file(), reason="VETA_PROTOTIPO no apunta a recoleccion/"
)

ORDEN = {"idea_general": 1, "propuesta": 2, "compromiso_cifra_fecha": 3}


def _csv(nombre: str) -> list[dict[str, str]]:
    with (VETA / nombre).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _lista(valor: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in valor.split(";") if x.strip())


def _menciones() -> list[c.Mencion]:
    docs = {d["doc_id"]: d for d in _csv("documentos.csv")}
    return [
        c.Mencion(
            clave=a["afirmacion_id"],
            actor=a["actor"],
            tipo=a["tipo"],
            tema=a["tema"],
            concrecion=a["concrecion"],
            fecha=date.fromisoformat(docs[a["doc_id"]]["fecha"]),
            documento=a["doc_id"],
            fuente=docs[a["doc_id"]]["tipo"],
            medio_propio=docs[a["doc_id"]]["medio_propio"] == "si",
            subtema=a["subtema"],
            blancos=_lista(a["blanco"]),
            sobre=_lista(a["actores_mencionados"]),
            municipios=_lista(a["municipios_clave"]),
        )
        for a in _csv("afirmaciones.csv")
    ]


def _seccion(titulo: str) -> list[str]:
    """Renglones «- …» de la sección de `validacion.md` cuyo título contiene `titulo`; así el código no
    lleva nombres de actores."""
    texto = (VETA / "validacion.md").read_text(encoding="utf-8")
    partes = texto.split("\n## ")
    (cuerpo,) = [p for p in partes if titulo in p.split("\n", 1)[0]]
    return [linea[2:] for linea in cuerpo.splitlines() if linea.startswith("- ")]


def test_la_matriz_reproduce_temas_por_actor() -> None:
    control = {}
    for linea in _seccion("Temas por actor (afirmaciones)"):
        tema, conteos = linea.split(": ", 1)
        control[tema] = ast.literal_eval(conteos)
    matriz = c.matriz_temas(_menciones(), [], set(), ORDEN)
    assert control
    assert {t: {a: x.afirmaciones for a, x in celdas.items()} for t, celdas in matriz.items()} == control


def test_ataques_y_defensas_por_blanco_reproducen_el_control() -> None:
    patron = re.compile(r"^(\S+) · (\S+): (\d+) → (\{.*\})$")
    lineas = _seccion("Ataques y defensas por actor y blanco")
    control = {(m[1], m[2]): (int(m[3]), ast.literal_eval(m[4])) for x in lineas if (m := patron.match(x))}
    r = c.por_blanco(_menciones())
    assert control
    assert {k: (v.afirmaciones, v.blancos) for k, v in r.items()} == control


def test_el_medio_propio_del_candidato_reproduce_el_control() -> None:
    lineas = _seccion(" en medio propio")
    resumen = next(x for x in lineas if x.startswith("Afirmaciones:"))
    ids = set(next(x for x in lineas if x.startswith("Ids:")).split(": ", 1)[1].split(","))
    m = re.match(r"Afirmaciones: (\d+); ataques: (\d+); temas: (\{.*\})$", resumen)
    assert m is not None
    menciones = _menciones()
    (candidato,) = {x.actor for x in menciones if x.clave in ids}  # el actor de esos ids, sin escribirlo
    propias = [x for x in c.lo_que_dice(menciones, candidato) if x.medio_propio]
    conteo = c.conteo_de(propias)
    assert conteo.afirmaciones == conteo.afirmaciones_medio_propio == int(m[1])
    assert set(conteo.claves) == ids
    assert sum(x.tipo == "ataque" for x in propias) == int(m[2])
    assert {t: v.afirmaciones for t, v in c.contar(propias, lambda x: [x.tema]).items()} == ast.literal_eval(
        m[3]
    )
