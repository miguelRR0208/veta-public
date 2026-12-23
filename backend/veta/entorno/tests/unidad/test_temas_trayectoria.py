"""Tema de la trayectoria por palabras (E8, sesión 7): reglas sintéticas y la semilla versionada."""

import csv
import os
from pathlib import Path

import pytest

from veta.entorno.adaptadores import semillas
from veta.entorno.dominio import temas_trayectoria as tt
from veta.entorno.dominio.temas_trayectoria import SemillaTemasInvalida, leer_reglas, tema_de

REGLAS = leer_reglas(
    [
        {"orden": "2", "tema": "mineria", "patron": "miner*"},
        {"orden": "1", "tema": "conectividad", "patron": "telecomunicaci*"},
        {"orden": "3", "tema": "finanzas", "patron": "ley federal de derechos"},
        {"orden": "4", "tema": "electoral", "patron": "ine"},
    ]
)


def test_gana_la_primera_regla_por_orden_y_sin_acentos() -> None:
    texto = "Decreto que reforma la Ley Minera en materia de TELECOMUNICACIÓN"
    assert tema_de(texto, REGLAS) == "conectividad"
    assert tema_de("Reforma a la Ley Federal de Derechos (fondo minero)", REGLAS) == "mineria"


def test_prefijo_solo_con_asterisco_y_palabra_completa_sin_el() -> None:
    assert tema_de("Ley Federal de Derechos", REGLAS) == "finanzas"
    assert tema_de("Ley Federal de Derechos Humanos", REGLAS) == "finanzas"  # la frase completa está
    assert tema_de("Consejo General del INE", REGLAS) == "electoral"
    assert tema_de("Programa ineficiente", REGLAS) is None  # «ine» no es prefijo


def test_sin_coincidencia_queda_sin_tema() -> None:
    assert tema_de("Elección de la mesa directiva", REGLAS) is None


def test_semilla_incompleta_se_rechaza_con_todos_los_errores() -> None:
    with pytest.raises(SemillaTemasInvalida) as error:
        leer_reglas([{"orden": "x", "tema": "a", "patron": "b"}, {"orden": "2", "tema": "", "patron": "c"}])
    assert "renglón 2" in str(error.value) and "renglón 3" in str(error.value)


def test_la_semilla_versionada_se_lee_con_ordenes_unicos() -> None:
    reglas = semillas.reglas_temas_trayectoria()
    assert reglas
    assert len({r.orden for r in reglas}) == len(reglas)


@pytest.mark.skipif(not os.environ.get("VETA_PROTOTIPO"), reason="sin la carpeta del prototipo")
def test_los_temas_de_la_semilla_son_del_catalogo_del_prototipo() -> None:
    catalogo = Path(os.environ["VETA_PROTOTIPO"]) / "config" / "temas.csv"
    with catalogo.open(encoding="utf-8-sig", newline="") as archivo:
        claves = {f["tema"] for f in csv.DictReader(archivo)}
    assert {r.tema for r in semillas.reglas_temas_trayectoria()} <= claves


# --- contrato 1.4: el tema de la fuente manda; las palabras, de respaldo

EQUIV = tt.leer_equivalencias(
    [
        {"fuente": "SIL", "etiqueta": "Seguridad Pública", "tema": "seguridad"},
        {"fuente": "SIL", "etiqueta": "Economía", "tema": "economia_empleo"},
        {"fuente": "SIL", "etiqueta": "Derechos Humanos", "tema": ""},
    ]
)
NOMBRES = {
    "conectividad": "Telecomunicaciones",
    "mineria": "Minería",
    "seguridad": "Seguridad",
    "economia_empleo": "Economía",
}


def test_el_tema_de_la_fuente_manda_y_se_traduce_al_catalogo_sin_acentos() -> None:
    a = tt.asignar(["SEGURIDAD PUBLICA", "Economía"], "Ley Minera", REGLAS, EQUIV, NOMBRES)
    assert (a.nombre, a.origen, a.catalogo) == (
        "SEGURIDAD PUBLICA",
        "fuente",
        ("seguridad", "economia_empleo"),
    )


def test_una_etiqueta_sin_equivalente_agrupa_igual_pero_no_cruza_con_el_catalogo() -> None:
    a = tt.asignar(["Derechos Humanos"], "Ley Minera", REGLAS, EQUIV, NOMBRES)
    assert (a.nombre, a.origen, a.catalogo) == ("Derechos Humanos", "fuente", ())


def test_sin_tema_de_la_fuente_se_usan_las_palabras_y_si_no_sin_tema() -> None:
    a = tt.asignar([], "Reforma a la Ley Minera", REGLAS, EQUIV, NOMBRES)
    assert (a.nombre, a.origen, a.catalogo) == ("Minería", "palabras", ("mineria",))
    assert tt.asignar([], "Mesa directiva", REGLAS, EQUIV, NOMBRES) == tt.TemaAsignado(
        "Sin tema", tt.SIN_TEMA, ()
    )


def test_una_equivalencia_a_un_tema_que_ya_no_esta_en_el_catalogo_no_cruza() -> None:
    a = tt.asignar(["Seguridad Pública"], "", REGLAS, EQUIV, {"mineria": "Minería"})
    assert (a.nombre, a.origen, a.catalogo) == ("Seguridad Pública", "fuente", ())


def test_la_semilla_de_equivalencias_se_lee_y_sus_temas_son_claves() -> None:
    equivalencias = semillas.equivalencias_temas_fuente()
    assert equivalencias["seguridad publica"] == "seguridad"
    assert all(t == "" or (t.replace("_", "").isalpha() and t.islower()) for t in equivalencias.values())


def test_una_equivalencia_sin_etiqueta_se_rechaza() -> None:
    with pytest.raises(SemillaTemasInvalida):
        tt.leer_equivalencias([{"fuente": "SIL", "etiqueta": " ", "tema": "salud"}])
