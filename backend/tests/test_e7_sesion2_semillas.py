"""Unidad: las semillas de la Sesión 2 de E7 son coherentes entre sí (indicadores V1, metodologías,
temas y «sin dato»).

- `indicadores.csv` trae las 72 filas de la EIC más las 23 nuevas del corte MVP confirmado.
- Cada indicador nuevo apunta a un conjunto que existe en `conjuntos.csv` y a un tema que existe.
- Cada indicador nuevo tiene al menos una metodología; la SESNSP trae la fila de la ruptura 2026.
- Solo I-061 tiene `variables_origen` (la variable `dato` del procesador Banxico): el resto espera
  a que se confirmen las columnas de su primer archivo real.
- `sin_dato_municipal.csv` trae nombre y ámbito por fila, y sus ámbitos existen.
"""

import csv
from datetime import date
from pathlib import Path

CATALOGOS = Path(__file__).resolve().parents[1] / "catalogos"
PREVIOS_INDICADORES = 72
PREVIAS_METODOLOGIAS = 72

NUEVOS = (
    "I-015",
    "I-016",
    "I-020",
    "I-040",
    "I-041",
    "I-044",
    "I-045",
    "I-052",
    "I-053",
    "I-057",
    "I-060",
    "I-061",
    "I-070",
    "I-071",
    "I-072",
    "I-074",
    "I-075",
    "I-076",
    "I-092",
    "I-093",
    "I-094",
    "I-096",
    "I-097",
    "I-098",  # provisional: remesas no identificadas (SE43674), solo estatal; falta su clave en el Excel
)
ESTATALES = {"I-020", "I-044", "I-045", "I-093", "I-098"}

DE_DEVELOP = 209  # variables (y metodologías) que `develop` suma al catálogo, integradas el 16 nov
E8 = ("I-099",)  # indicadores que agrega la etapa 8


def _filas(nombre: str) -> list[dict[str, str]]:
    with (CATALOGOS / nombre).open(encoding="utf-8", newline="") as archivo:
        return [{k: (v or "").strip() for k, v in fila.items()} for fila in csv.DictReader(archivo)]


def _dominio(nombre: str) -> set[str]:
    return {f["clave"] for f in _filas("dominios.csv") if f["catalogo"] == nombre}


def test_indicadores_nuevos_del_corte_con_su_conjunto_y_tema() -> None:
    indicadores = _filas("indicadores.csv")
    # E8 suma I-099 (empleo formal estatal del IMSS).
    # E13 (sesión 4) suma las variables estatales de «Mi estado» (I-150 a I-158; I-156 es CLUES, I-157 los
    # centros de trabajo de la SEP e I-158 la población urbana y rural del ITER; sesión 5, I-160 a I-166:
    # ENCIG, ENVIPE y ENOE).
    e13 = [i for i in indicadores if "I-150" <= i["clave_catalogo"] <= "I-166"]
    assert len(e13) == 39 + 29 + 9 + 4 + 115
    # `develop` (integrado el 16 nov) suma 209 variables: Intercensal 2025 (I-100 a I-134) y más de
    # I-001, I-002 y I-070 (189 de ellas).
    de_develop = range(DE_DEVELOP)
    assert len(indicadores) == PREVIOS_INDICADORES + len(NUEVOS) + len(E8) + len(e13) + len(de_develop)
    claves = {i["clave"] for i in indicadores}
    assert len(claves) == len(indicadores)
    conjuntos = {(c["fuente"], c["nombre"]) for c in _filas("conjuntos.csv")}
    temas = {(t["ambito"], t["clave"]) for t in _filas("temas.csv")}
    for clave in NUEVOS:
        fila = next(i for i in indicadores if i["clave"] == clave)
        assert fila["clave_catalogo"] == clave
        assert (fila["fuente"], fila["conjunto"]) in conjuntos, clave
        assert (fila["ambito"], fila["tema"]) in temas, clave
        assert fila["unidad"] in _dominio("dom_unidad_indicador"), clave
        assert fila["sentido"] in _dominio("dom_sentido_indicador"), clave
        assert fila["nivel_minimo"] in _dominio("dom_nivel_territorial"), clave
        assert fila["frecuencia"] in _dominio("dom_ritmo"), clave
        assert fila["nombre"] and fila["definicion"], clave
        assert (fila["solo_estatal"] == "true") == (clave in ESTATALES), clave
        if fila["unidad"] in ("porcentaje", "tasa_100mil"):
            assert fila["denominador"], clave  # R11: el denominador es obligatorio
    # Solo las remesas tienen variable de origen confirmada: el procesador Banxico escribe `dato`
    # (municipios y total estatal) y `dato_no_identificado` (la serie SE43674, solo estatal).
    con_variable = {i["clave"]: i["variables_origen"] for i in indicadores if i["variables_origen"]}
    nuevos_con_variable = {c: v for c, v in con_variable.items() if c in NUEVOS}
    # E8: el procesador del PIBE da a I-020 la participación de la minería (precios corrientes).
    assert nuevos_con_variable == {
        "I-061": "dato",
        "I-098": "dato_no_identificado",
        "I-020": "participacion_mineria",
    }


def test_metodologias_nuevas_y_la_ruptura_sesnsp_2026() -> None:
    metodologias = _filas("metodologias.csv")
    # SESNSP trae dos filas por indicador; E8 suma la de I-099.
    # E13 (sesión 4): una metodología por variable estatal de «Mi estado».
    e13 = [m for m in metodologias if "I-150" <= m["indicador"][:5] <= "I-166"]
    assert len(e13) == 39 + 29 + 9 + 4 + 115
    de_develop = range(DE_DEVELOP)  # una metodología por cada variable que suma `develop`
    assert len(metodologias) == PREVIAS_METODOLOGIAS + len(NUEVOS) + 2 + len(E8) + len(e13) + len(de_develop)
    assert len({(m["indicador"], m["version"]) for m in metodologias}) == len(metodologias)
    for clave in NUEVOS:
        versiones = [m for m in metodologias if m["indicador"] == clave]
        assert versiones, clave
        for m in versiones:
            date.fromisoformat(m["vigente_desde"])
            assert m["ruptura"] in ("true", "false")
    rupturas = {(m["indicador"], m["version"]) for m in metodologias if m["ruptura"] == "true"}
    assert rupturas == {("I-040", "SESNSP-2026"), ("I-041", "SESNSP-2026")}
    viejas = {(m["indicador"], m["version"]) for m in metodologias if m["version"] == "SESNSP-2025"}
    assert viejas == {("I-040", "SESNSP-2025"), ("I-041", "SESNSP-2025")}


def test_temas_nuevos() -> None:
    temas = _filas("temas.csv")
    # E13 (sesión 4): finanzas estatales, victimización de empresas, pobreza, salud, unidades y escuelas
    # 36 hasta E13 y 70 que suma `develop` (integrado el 16 nov).
    assert len(temas) == 36 + 70
    assert len({(t["ambito"], t["clave"]) for t in temas}) == len(temas)
    assert ("campo", "ejidos") in {(t["ambito"], t["clave"]) for t in temas}


def test_sin_dato_con_nombre_y_ambito() -> None:
    from veta.territorial.adaptadores.orm.semillas_sin_dato import leer as leer_sin_dato

    filas = leer_sin_dato()
    assert len(filas) == 19
    ambitos = {a["clave"] for a in _filas("ambitos.csv")}
    for fila in filas:
        assert fila["nombre"] and fila["ambito"] in ambitos
        assert fila["presentacion"] in ("sin_dato", "estatal")
