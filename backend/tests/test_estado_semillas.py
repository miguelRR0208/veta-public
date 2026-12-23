"""Unidad: la semilla de «Mi estado» es coherente (UI-15, ADR-043; maqueta v3).

8 temas, 14 subtemas y 27 tarjetas; cada tarjeta se puede dibujar; cada serie apunta a una variable que existe
en `indicadores.csv`; y toda tarjeta que aún no tiene series dice por qué («En espera de su fuente», R11).
"""

import csv
from pathlib import Path

from veta.territorial.dominio.estado import DefinicionSerie, validar_series, validar_tarjeta

CATALOGOS = Path(__file__).resolve().parents[1] / "catalogos"


def _leer(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


TEMAS = _leer(CATALOGOS / "estado" / "temas.csv")
TARJETAS = _leer(CATALOGOS / "estado" / "tarjetas.csv")
SERIES = _leer(CATALOGOS / "estado" / "series.csv")
INDICADORES = {f["clave"] for f in _leer(CATALOGOS / "indicadores.csv")}
AMBITOS = {f["clave"] for f in _leer(CATALOGOS / "ambitos.csv")}


def test_la_estructura_es_la_de_la_maqueta_v3() -> None:
    temas = [t for t in TEMAS if not t["padre"]]
    subtemas = [t for t in TEMAS if t["padre"]]
    assert (len(temas), len(subtemas), len(TARJETAS)) == (8, 14, 27)
    assert len({t["clave"] for t in TEMAS}) == len(TEMAS)
    assert len({t["clave"] for t in TARJETAS}) == len(TARJETAS)
    assert {t["padre"] for t in subtemas} == {t["clave"] for t in temas}
    assert all(t["ambito"] in AMBITOS for t in temas) and not any(t["ambito"] for t in subtemas)
    assert {t["subtema"] for t in TARJETAS} == {t["clave"] for t in subtemas}


def test_cada_tarjeta_se_puede_dibujar_y_sus_series_siguen_su_eje() -> None:
    for t in TARJETAS:
        validar_tarjeta(
            clave=t["clave"],
            tipo=t["tipo"],
            eje=t["eje"],
            color=t["color"],
            alto=t["alto"],
            ancho=int(t["ancho"]),
            nivel=t["nivel"],
            centro=t["centro"] or None,
        )
        series = [
            DefinicionSerie(s["serie"], s["categoria"], s["indicador"])
            for s in SERIES
            if s["tarjeta"] == t["clave"]
        ]
        validar_series(t["clave"], t["eje"], series)


def test_las_filas_de_cada_subtema_llenan_la_rejilla_de_12() -> None:
    for subtema in {t["subtema"] for t in TARJETAS}:
        assert sum(int(t["ancho"]) for t in TARJETAS if t["subtema"] == subtema) % 12 == 0, subtema


def test_cada_serie_y_cada_titular_apunta_a_una_variable_del_catalogo() -> None:
    assert {s["tarjeta"] for s in SERIES} <= {t["clave"] for t in TARJETAS}
    assert {s["indicador"] for s in SERIES} <= INDICADORES
    for t in TEMAS:
        for columna in ("titular", "reserva"):
            indicador, etiqueta = t[f"{columna}_indicador"], t[f"{columna}_etiqueta"]
            assert bool(indicador) == bool(etiqueta), t["clave"]
            assert not indicador or indicador in INDICADORES, t["clave"]


def test_una_tarjeta_sin_series_dice_por_que_no_tiene_dato() -> None:
    con_series = {s["tarjeta"] for s in SERIES}
    # La pirámide (ya en oro) y las tarjetas cuyas fuentes tienen procesador desde la sesión 4 de E13
    # (con CLUES y la SEP).
    assert con_series == {
        "piramide",
        "ingresos",
        "composicion",
        "egresos",
        "empresas",
        "incidencia",
        "carencia",
        "pobreza",
        "imss",
        "unidades",
        "escuelas",
        "urbana",
        # Sesión 5: las encuestas por tabulados del INEGI.
        "confianza",
        "frecuencia",
        "servicios",
        "problemas",
        "victimas",
        "percepcion",
        "desocupacion",
        "sector",
        "posicion",
        "ingreso",
        "pea",
    }
    for t in TARJETAS:
        assert t["clave"] in con_series or t["motivo_sin_dato"], t["clave"]


def test_la_piramide_tiene_16_grupos_por_sexo() -> None:
    piramide = [s for s in SERIES if s["tarjeta"] == "piramide"]
    assert [s["serie"] for s in piramide] == ["Hombres"] * 16 + ["Mujeres"] * 16
    assert [s["categoria"] for s in piramide[:16]] == [s["categoria"] for s in piramide[16:]]
    assert all(s["indicador"].endswith("_M") for s in piramide[:16])
    assert all(s["indicador"].endswith("_F") for s in piramide[16:])
