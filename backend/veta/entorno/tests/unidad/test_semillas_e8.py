"""E8, sesión 1: las semillas del verificador de cifras y de las series de encuestas son coherentes con los
catálogos (y, si se conecta `recoleccion/`, cubren todo lo que trae el prototipo)."""

import csv
import os
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest

from veta.entorno.dominio import cifras as c
from veta.entorno.tests.privado import semillas_reales

BACKEND = Path(__file__).resolve().parents[4]
DISCURSO = BACKEND / "catalogos" / "discurso"
VETA = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe")) / "datos" / "veta"
con_prototipo = pytest.mark.skipif(not (VETA / "cifras_citadas.csv").is_file(), reason="sin VETA_PROTOTIPO")


def _csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _dominios() -> dict[str, set[str]]:
    d: dict[str, set[str]] = defaultdict(set)
    for f in _csv(BACKEND / "catalogos" / "dominios.csv"):
        d[f["catalogo"]].add(f["clave"])
    return d


def _ligas(carpeta: Path = DISCURSO) -> dict[str, c.Liga]:
    return c.leer_ligas(_csv(carpeta / "cifras_indicadores.csv"))


def _no_declarados() -> list[str]:
    texto = (DISCURSO / "periodos_no_declarados.txt").read_text(encoding="utf-8")
    return [x.strip() for x in texto.splitlines() if x.strip() and not x.startswith("#")]


def _nombrados() -> dict[str, c.PeriodoNombrado]:
    salida = {}
    for f in _csv(DISCURSO / "periodos_nombrados.csv"):
        fin = date.fromisoformat(f["fin"]) if f["fin"] else None
        salida[f["nombre"]] = c.PeriodoNombrado(date.fromisoformat(f["inicio"]), fin)
    return salida


def test_ligas_con_motivos_y_agregaciones_del_catalogo() -> None:
    dom = _dominios()
    ligas = _ligas()
    assert ligas
    assert {x.motivo for x in ligas.values() if x.motivo} <= dom["dom_motivo_no_comparable"]
    assert {x.agregacion for x in ligas.values()} <= dom["dom_agregacion_cifra"]


def test_liga_repetida_es_error() -> None:
    fila = {"indicador_texto": "x", "motivo": "fuente_no_cargada"}
    with pytest.raises(ValueError, match="repetida"):
        c.leer_ligas([fila, fila])


def test_cada_metrica_tiene_su_grupo() -> None:
    dom = _dominios()
    filas = _csv(DISCURSO / "metricas_serie.csv")
    assert {f["metrica"] for f in filas} == dom["dom_metrica_encuesta"]
    assert {f["grupo"] for f in filas} <= dom["dom_grupo_metrica"]


def test_periodos_nombrados_y_no_declarados_se_leen() -> None:
    assert _nombrados()
    assert _no_declarados()


@con_prototipo
def test_cada_dato_citado_del_prototipo_tiene_liga() -> None:
    citados = {f["indicador"] for f in _csv(VETA / "cifras_citadas.csv")}
    assert citados - set(_ligas(semillas_reales())) == set()  # las ligas reales (carpeta privada)


@con_prototipo
def test_cada_escenario_del_prototipo_tiene_nombre() -> None:
    escenarios = {f["escenario"] for f in _csv(VETA / "encuestas_resultados.csv")}
    reales = _csv(semillas_reales() / "escenarios_encuesta.csv")  # carpeta privada
    assert escenarios - {f["clave"] for f in reales} == set()


@con_prototipo
def test_los_periodos_del_prototipo_se_leen_o_esperan_al_operador() -> None:
    nombrados, no_decl = _nombrados(), _no_declarados()
    for f in _csv(VETA / "cifras_citadas.csv"):
        lectura = c.leer_periodo(
            f["periodo_referido"],
            fecha_cita=date.fromisoformat(f["fecha"]),
            nombrados=nombrados,
            no_declarados=no_decl,
        )
        assert lectura.periodo is not None or not lectura.declarado or lectura.motivo == "periodo_sin_leer"
