"""Unidad: búsquedas de demanda por municipio y tema con rotación semanal (E11, decisión 16 del 12 nov)."""

import csv
from datetime import date, timedelta
from pathlib import Path

import pytest
from django.conf import settings

from veta.entorno.dominio import rotacion
from veta.entorno.dominio.lotes import DocumentoParaLote, seleccionar
from veta.entorno.dominio.semillas import MUNICIPIO_TEMA, SemillaInvalida, busquedas_demanda

MUNICIPIOS = [f"32{n:03d}" for n in range(1, 59)]  # 58 claves sintéticas


def test_en_tantas_semanas_como_grupos_se_recorren_todos_los_municipios_una_vez() -> None:
    grupos = 6
    lunes = date(2026, 11, 9)
    vistos: list[str] = []
    for k in range(grupos):
        hasta = lunes + timedelta(weeks=k)
        vistos += [c for c in MUNICIPIOS if rotacion.toca(MUNICIPIO_TEMA, c, MUNICIPIOS, hasta, grupos)]
    assert sorted(vistos) == MUNICIPIOS  # cada uno exactamente una vez
    por_semana = [
        sum(
            rotacion.toca(MUNICIPIO_TEMA, c, MUNICIPIOS, lunes + timedelta(weeks=k), grupos)
            for c in MUNICIPIOS
        )
        for k in range(grupos)
    ]
    assert max(por_semana) - min(por_semana) <= 1 and max(por_semana) == -(-len(MUNICIPIOS) // grupos)


def test_dentro_de_la_misma_semana_toca_el_mismo_grupo() -> None:
    lunes, domingo = date(2026, 11, 9), date(2026, 11, 15)
    assert rotacion.grupo_de_la_semana(lunes, 6) == rotacion.grupo_de_la_semana(domingo, 6)


def test_las_busquedas_de_actor_y_de_sitio_no_rotan() -> None:
    assert rotacion.toca("actor", None, MUNICIPIOS, date(2026, 11, 9), 6)
    assert rotacion.toca("termino_sitio", None, MUNICIPIOS, date(2026, 11, 9), 6)


def test_con_un_grupo_corren_todas() -> None:
    assert all(rotacion.toca(MUNICIPIO_TEMA, c, MUNICIPIOS, date(2026, 11, 9), 1) for c in MUNICIPIOS)
    with pytest.raises(rotacion.RotacionInvalida):
        rotacion.toca(MUNICIPIO_TEMA, "32001", MUNICIPIOS, date(2026, 11, 9), 0)


def test_la_semilla_del_repositorio_genera_una_busqueda_por_municipio_y_tema() -> None:
    ruta = Path(settings.BASE_DIR) / "catalogos" / "discurso" / "busquedas_demanda.csv"
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        plantillas = list(csv.DictReader(f))
    assert {p["tema"] for p in plantillas} == {"agua", "seguridad", "servicios_publicos", "campo", "empleo"}
    municipios = {"32010": "Fresnillo", "32056": "Zacatecas"}
    semillas = busquedas_demanda(plantillas, municipios)
    assert len(semillas) == len(plantillas) * len(municipios)
    assert all(s.tipo == MUNICIPIO_TEMA and s.mecanismo == "google_news" and not s.actor for s in semillas)
    agua = next(s for s in semillas if s.tema == "agua" and s.cvegeo == "32010")
    assert '"Fresnillo"' in agua.consulta and "{municipio}" not in agua.consulta
    with pytest.raises(SemillaInvalida):
        busquedas_demanda([{"tema": "agua", "consulta": "agua Zacatecas"}], municipios)


def test_una_nota_de_demanda_entra_al_lote_aunque_no_nombre_a_un_actor() -> None:
    de_demanda = DocumentoParaLote("d-1", {}, True, True, 300, por_demanda=True)
    sin_actor = DocumentoParaLote("d-2", {}, True, True, 300)
    con_texto, _ = seleccionar(
        [de_demanda, sin_actor],
        actores=["actor_a"],
        niveles=["protagonista"],
        ya_leidos_con_texto=[],
        ya_en_lote=[],
    )
    assert [d.doc_id for d in con_texto] == ["d-1"]
