"""Reglas de los registros legislativos (IC-11) contra el prototipo.

Los valores esperados salen de correr el código real de `recoleccion/3_trayectoria` (t1 y t2, incluido el
ciclo de votaciones de `t1.main`) con el Python 3.12 de Windows sobre páginas sintéticas
(`tests/datos/prototipo_sitl.json`). Ninguna página es una grabación del sitio real.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from veta.entorno.dominio import sitl

REF: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parent.parent / "datos" / "prototipo_sitl.json").read_text(encoding="utf-8")
)
H = REF["html"]


def _registro(ids_prototipo: bool = True) -> sitl.RegistroLegislativo:
    return sitl.RegistroLegislativo(
        actor="candidato_a",
        legislatura="LXII",
        base_url=REF["base_url"],
        sufijo="lxii",
        dipt=REF["dipt"],
        apellido_gaceta="arriaga",
        nombre_gaceta="eduardo arriaga",
        ids_prototipo=ids_prototipo,
    )


def test_periodos_como_el_prototipo() -> None:
    assert sitl.periodos(H["indice_ini"], "iniciativas", _registro()) == REF["periodos"]


@pytest.mark.parametrize("entrada", list(REF["fechas"]))
def test_fechas_como_el_prototipo(entrada: str) -> None:
    assert sitl.fecha_iso(entrada) == REF["fechas"][entrada]


def test_iniciativas_y_puntos_de_acuerdo_como_el_prototipo() -> None:
    assert sitl.filas_asuntos(H["pagina_ini"], "iniciativa", REF["base_url"]) == REF["iniciativas"]
    assert sitl.filas_asuntos(H["pagina_pa"], "punto_acuerdo", REF["base_url"]) == REF["puntos"]


def test_votaciones_como_el_ciclo_del_prototipo() -> None:
    assert sitl.votaciones(H["pagina_votos"], "5") == REF["votos"]


def test_recorte_de_la_gaceta_y_autoria_como_el_prototipo() -> None:
    assert sitl.recortar(H["gaceta"], "Iniciativa5") == REF["recorte"]
    assert sitl.recortar(H["gaceta"], "Iniciativa99") == REF["recorte_sin_ancla"]
    for caso, texto in H["encabezados"].items():
        assert sitl.autoria_gaceta(texto, "arriaga", "eduardo arriaga") == REF["autorias"][caso], caso


def test_urls_del_registro() -> None:
    r = _registro()
    assert (
        r.indice("iniciativas")
        == f"{REF['base_url']}iniciativas_diputados_xperiodonplxii.php?dipt={REF['dipt']}"
    )
    assert (
        r.periodo("votaciones", "3")
        == f"{REF['base_url']}votaciones_por_pernplxii.php?iddipt={REF['dipt']}&pert=3"
    )
    assert r.clave == "candidato_a-lxii"


def test_ids_del_prototipo_y_con_id_del_diputado() -> None:
    a = REF["iniciativas"][0]
    v = REF["votos"][0]
    fecha, numero = a["fecha"].replace("-", ""), a["numero"]
    assert sitl.id_asunto(_registro(), a, 0) == f"t-lxii-ini-{fecha}-{numero}"
    assert sitl.id_asunto(_registro(False), a, 0) == f"t-lxii-{REF['dipt']}-ini-{fecha}-{numero}"
    base = f"{v['fecha'].replace('-', '')}-{v['periodo']}-{v['numero']}"
    assert sitl.id_voto(_registro(), v) == f"v-{base}"
    assert sitl.id_voto(_registro(False), v) == f"v-lxii-{REF['dipt']}-{base}"


def test_trayectoria_con_las_reglas_de_v1() -> None:
    asuntos = REF["iniciativas"] + REF["puntos"]
    paginas = ["pagina-periodo"] * len(asuntos)
    filas = sitl.a_trayectoria(_registro(), asuntos, REF["votos"], paginas)
    assert len(filas) == len(asuntos) + len(REF["votos"])
    assert not sitl.duplicados(filas)
    por_rol = {a["rol"]: f for a, f in zip(asuntos, filas, strict=False)}
    assert por_rol["adherente"]["autoria"] == "adhesion"
    assert por_rol["proponente"]["autoria"] is None
    assert "autoría por verificar en la Gaceta" in str(por_rol["proponente"]["notas"])
    sin_gaceta = [f for a, f in zip(asuntos, filas, strict=False) if not a["url"]]
    assert sin_gaceta and all(f["fuente_oficial_url"] == "pagina-periodo" for f in sin_gaceta)
    con_estatus = next(a for a in asuntos if a["fecha_estatus"])
    fila = filas[asuntos.index(con_estatus)]
    assert fila["resultado"] == f"{con_estatus['estatus']} ({con_estatus['fecha_estatus']})"
    votos = [f for f in filas if f["tipo"] == "votacion"]
    esperados = {"A favor": "a_favor", "Ausente": "ausente", "Abstención": "abstencion"}
    assert [f["sentido_voto"] for f in votos] == [esperados[v["sentido"]] for v in REF["votos"]]
    assert all(str(f["fuente_oficial_url"]).endswith("&pert=5") for f in votos)


def test_autoria_del_contrato_como_v1() -> None:
    assert sitl.AUTORIA_CONTRATO == {"autor": "propia", "suscriptor": "adhesion", "adherente": "adhesion"}


def test_pdf_y_ancla() -> None:
    assert sitl.es_pdf("https://gaceta.diputados.gob.mx/PDF/62/2013/mar/x.pdf#page=3")
    assert sitl.partir_url("https://g.example/a.html#Iniciativa5 ") == (
        "https://g.example/a.html",
        "Iniciativa5",
    )
