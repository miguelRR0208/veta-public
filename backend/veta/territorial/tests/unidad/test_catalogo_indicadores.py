"""Unidad: los CSV semilla de ámbitos, temas, indicadores y metodologías (backend/catalogos) son
coherentes entre sí, con los catálogos cerrados y con el archivo real de la EIC 2025.

Las columnas permitidas están fijas: el repositorio no lleva información de negocio (ON, prioridad, notas).
"""

import csv
from pathlib import Path

import pytest

from veta.territorial.adaptadores.orm.semillas_indicadores import (
    COLUMNAS,
    RUTAS,
    leer,
)
from veta.territorial.dominio.indicadores import validar_indicador

CATALOGOS = Path(__file__).resolve().parents[4] / "catalogos"
ENCABEZADOS_EIC = (
    Path(__file__).resolve().parents[3] / "ingesta" / "tests" / "datos" / "encabezados_eic2025.txt"
)


def _dominio(nombre: str) -> set[str]:
    with (CATALOGOS / "dominios.csv").open(encoding="utf-8-sig", newline="") as archivo:
        return {f["clave"] for f in csv.DictReader(archivo) if f["catalogo"] == nombre}


def test_columnas_fijas_y_tecnicas() -> None:
    assert COLUMNAS["indicadores"] == (
        "clave",
        "clave_catalogo",
        "ambito",
        "tema",
        "nombre",
        "definicion",
        "unidad",
        "formula",
        "denominador",
        "sentido",
        "nivel_minimo",
        "solo_estatal",
        "fuente",
        "conjunto",
        "variables_origen",
        "frecuencia",
        "es_derivado",
        "etiquetas",
    )
    for nombre, ruta in RUTAS.items():
        with ruta.open(encoding="utf-8", newline="") as archivo:
            assert tuple(next(csv.reader(archivo))) == COLUMNAS[nombre], nombre


def test_ambitos_con_empleo_propio_y_un_solo_contexto() -> None:
    ambitos = leer("ambitos")
    claves = [a["clave"] for a in ambitos]
    assert len(claves) == len(set(claves))
    assert "empleo" in claves
    assert [a["clave"] for a in ambitos if a["es_contexto"] == "true"] == ["poblacion"]
    assert sorted(int(a["orden"]) for a in ambitos) == list(range(1, len(ambitos) + 1))


def test_cada_tema_cuelga_de_un_ambito_y_no_se_repite() -> None:
    ambitos = {a["clave"] for a in leer("ambitos")}
    temas = [(t["ambito"], t["clave"]) for t in leer("temas")]
    assert all(ambito in ambitos for ambito, _ in temas)
    assert len(temas) == len(set(temas))


def test_cada_indicador_es_valido_y_apunta_a_catalogos_existentes() -> None:
    temas = {(t["ambito"], t["clave"]) for t in leer("temas")}
    with (CATALOGOS / "conjuntos.csv").open(encoding="utf-8", newline="") as archivo:
        conjuntos = {(f["fuente"], f["nombre"]) for f in csv.DictReader(archivo)}
    indicadores = leer("indicadores")
    assert len({i["clave"] for i in indicadores}) == len(indicadores)
    for i in indicadores:
        validar_indicador(
            clave=i["clave"],
            clave_catalogo=i["clave_catalogo"],
            nombre=i["nombre"],
            definicion=i["definicion"],
            unidad=i["unidad"],
            denominador=i["denominador"] or None,
        )
        assert (i["ambito"], i["tema"]) in temas, i["clave"]
        assert i["unidad"] in _dominio("dom_unidad_indicador"), i["clave"]
        assert i["sentido"] in _dominio("dom_sentido_indicador"), i["clave"]
        assert i["nivel_minimo"] in _dominio("dom_nivel_territorial"), i["clave"]
        assert i["frecuencia"] in _dominio("dom_ritmo"), i["clave"]
        assert (i["fuente"], i["conjunto"]) in conjuntos, i["clave"]


def test_las_variables_existen_en_el_archivo_real_de_la_eic() -> None:
    columnas = {
        linea
        for linea in ENCABEZADOS_EIC.read_text(encoding="utf-8").splitlines()
        if linea and not linea.startswith("#")
    }
    for i in leer("indicadores"):
        if i["conjunto"].startswith("Encuesta Intercensal 2025"):
            assert set(i["variables_origen"].split(";")) <= columnas, i["clave"]


def test_cada_indicador_tiene_su_metodologia() -> None:
    claves = {i["clave"] for i in leer("indicadores")}
    metodologias = leer("metodologias")
    assert {m["indicador"] for m in metodologias} == claves
    assert len({(m["indicador"], m["version"]) for m in metodologias}) == len(metodologias)


@pytest.mark.parametrize("nombre", ["ambitos", "temas", "indicadores", "metodologias"])
def test_un_encabezado_distinto_se_rechaza(nombre: str, tmp_path: Path) -> None:
    ruta = tmp_path / f"{nombre}.csv"
    ruta.write_text(",".join(COLUMNAS[nombre]) + ",prioridad\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columnas"):
        leer(nombre, ruta)
