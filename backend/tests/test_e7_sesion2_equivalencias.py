"""Unidad: la semilla de equivalencias Banxico (E7, Sesión 2, RT-14, IC-15).

La regla es: la serie n-ésima (SE43616+n) es el n-ésimo municipio por nombre, en orden de diccionario
español (sin distinción de mayúsculas ni acentos). La regla se verifica contra los títulos de las
19 series de la respuesta grabada real (`m02_banxico_historico.json`): si el orden fuera otro, el
test falla. La lista de municipios es la del Catálogo Único del INEGI, Censo 2020, entidad 32.
"""

import json
import unicodedata
from pathlib import Path

from veta.territorial.adaptadores.orm.semillas_equivalencias import leer as leer_equivalencias

CATALOGOS = Path(__file__).resolve().parents[1] / "catalogos"
GRABADAS = Path(__file__).resolve().parents[1] / "veta" / "ingesta" / "tests" / "grabadas"

# (clave INEGI de 5 dígitos, nombre) — Catálogo Único del INEGI, Censo 2020, entidad 32.
MUNICIPIOS = [
    ("32001", "Apozol"),
    ("32002", "Apulco"),
    ("32003", "Atolinga"),
    ("32004", "Benito Juárez"),
    ("32005", "Calera"),
    ("32006", "Cañitas de Felipe Pescador"),
    ("32007", "Concepción del Oro"),
    ("32008", "Cuauhtémoc"),
    ("32009", "Chalchihuites"),
    ("32010", "Fresnillo"),
    ("32011", "Trinidad García de la Cadena"),
    ("32012", "Genaro Codina"),
    ("32013", "General Enrique Estrada"),
    ("32014", "General Francisco R. Murguía"),
    ("32015", "El Plateado de Joaquín Amaro"),
    ("32016", "General Pánfilo Natera"),
    ("32017", "Guadalupe"),
    ("32018", "Huanusco"),
    ("32019", "Jalpa"),
    ("32020", "Jerez"),
    ("32021", "Jiménez del Teul"),
    ("32022", "Juan Aldama"),
    ("32023", "Juchipila"),
    ("32024", "Loreto"),
    ("32025", "Luis Moya"),
    ("32026", "Mazapil"),
    ("32027", "Melchor Ocampo"),
    ("32028", "Mezquital del Oro"),
    ("32029", "Miguel Auza"),
    ("32030", "Momax"),
    ("32031", "Monte Escobedo"),
    ("32032", "Morelos"),
    ("32033", "Moyahua de Estrada"),
    ("32034", "Nochistlán de Mejía"),
    ("32035", "Noria de Ángeles"),
    ("32036", "Ojocaliente"),
    ("32037", "Pánuco"),
    ("32038", "Pinos"),
    ("32039", "Río Grande"),
    ("32040", "Saín Alto"),
    ("32041", "El Salvador"),
    ("32042", "Sombrerete"),
    ("32043", "Susticacán"),
    ("32044", "Tabasco"),
    ("32045", "Tepechitlán"),
    ("32046", "Tepetongo"),
    ("32047", "Teúl de González Ortega"),
    ("32048", "Tlaltenango de Sánchez Román"),
    ("32049", "Valparaíso"),
    ("32050", "Vetagrande"),
    ("32051", "Villa de Cos"),
    ("32052", "Villa García"),
    ("32053", "Villa González Ortega"),
    ("32054", "Villa Hidalgo"),
    ("32055", "Villanueva"),
    ("32056", "Zacatecas"),
    ("32057", "Trancoso"),
    ("32058", "Santa María de la Paz"),
]


def _orden_espanol(nombre: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", nombre)
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).casefold()


def test_las_58_series_municipales_mas_el_total_estatal() -> None:
    filas = leer_equivalencias("equivalencias_banxico.csv")
    assert len(filas) == 59
    assert {(f.clave_externa, f.territorio_clave) for f in filas if f.clave_externa == "SE29701"} == {
        ("SE29701", "32")
    }
    municipales = [f for f in filas if f.clave_externa != "SE29701"]
    assert len(municipales) == 58
    assert {f.territorio_clave for f in municipales} == {f"320{n:02d}" for n in range(1, 59)}
    assert {f.clave_externa for f in municipales} == {f"SE{43616 + n}" for n in range(58)}
    assert "SE43674" not in {f.clave_externa for f in filas}  # «No identificado»: no es un municipio
    assert all(f.vigente_desde.isoformat() == "2013-01-01" for f in filas)  # inicio de las series
    assert all(f.metodo == "por_nombre_revisado" for f in municipales)
    assert next(f for f in filas if f.clave_externa == "SE29701").metodo == "oficial"


def test_el_orden_espanol_reproduce_los_titulos_grabados() -> None:
    filas = {f.clave_externa: f for f in leer_equivalencias("equivalencias_banxico.csv")}
    ordenados = sorted(MUNICIPIOS, key=lambda m: _orden_espanol(m[1]))
    for n, (clave, nombre) in enumerate(ordenados):
        serie = f"SE{43616 + n}"
        assert filas[serie].territorio_clave == clave, serie
        assert filas[serie].territorio_nombre == nombre, serie
    respuesta = json.loads((GRABADAS / "m02_banxico_historico.json").read_text(encoding="utf-8"))
    titulos = {
        s["idSerie"]: s["titulo"].removeprefix("Ingresos por Remesas Distribución por Municipio Zacatecas ")
        for s in respuesta["bmx"]["series"]
        if s["idSerie"] != "SE29701"
    }
    assert len(titulos) == 19
    for serie, nombre in titulos.items():
        assert filas[serie].territorio_nombre == nombre, serie


def test_ran_sin_filas_todavia() -> None:
    assert leer_equivalencias("equivalencias_ran.csv") == []
