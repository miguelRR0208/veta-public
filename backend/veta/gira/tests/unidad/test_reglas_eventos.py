"""Unidad: reglas de la tabla 6 del contrato (eventos y giras) con datos sintéticos.

Un evento se detiene si no tiene actor del catálogo, fecha, tipo o documento que lo respalde; los datos
dudosos de municipio pasan con aviso. La fecha puede ser la de publicación de la nota, no la del
evento, y eso se guarda tal cual. Las personas que acompañan solo se guardan si son actores del
catálogo (R4, R5).
"""

from datetime import date
from typing import Any

import pytest

from veta.gira.dominio.eventos import (
    COLUMNAS_REQUERIDAS,
    ActorEvento,
    faltantes,
    validar,
)

ACTORES = {
    "actor_a": ActorEvento("Actor A", True),
    "actor_b": ActorEvento("Actor B", False),  # retirado: sus eventos pasados siguen valiendo
    "partido_x": ActorEvento("Partido X", True),
}
DOCS = {"d-1", "d-2"}


def _ev(**cambios: str) -> dict[str, str]:
    base = {
        "evento_id": "ev-0001",
        "actor_id": "actor_a",
        "fecha": "2026-10-14",
        "fecha_es_publicacion": "no",
        "municipio_clave": "32010",
        "localidad": "",
        "tipo": "reunion",
        "con_quien": "",
        "doc_id": "d-1",
        "notas": "",
    }
    return {**base, **cambios}


def _validar(*filas: dict[str, str]):  # type: ignore[no-untyped-def]
    return validar(list(filas), DOCS, ACTORES, entidades=("32",))


def test_un_evento_valido_se_normaliza() -> None:
    r = _validar(_ev(localidad="Plaza de Armas", notas="Reunión cerrada"))
    assert r.problemas == [] and (r.filas_leidas, r.filas_cargadas) == (1, 1)
    e = r.eventos[0]
    assert (e["evento_id"], e["actor"], e["fecha"], e["fecha_es_publicacion"]) == (
        "ev-0001",
        "actor_a",
        date(2026, 10, 14),
        False,
    )
    assert (e["cvegeo"], e["localidad"], e["tipo"], e["doc_id"], e["notas"]) == (
        "32010",
        "Plaza de Armas",
        "reunion",
        "d-1",
        "Reunión cerrada",
    )


def test_la_fecha_de_publicacion_se_guarda_como_tal() -> None:
    assert _validar(_ev(fecha_es_publicacion="si")).eventos[0]["fecha_es_publicacion"] is True


def test_un_evento_sin_municipio_ni_localidad_es_valido_y_queda_vacio() -> None:
    e = _validar(_ev(municipio_clave="", localidad="")).eventos[0]
    assert (e["cvegeo"], e["localidad"]) == (None, None)


@pytest.mark.parametrize(
    "cambios",
    [
        {"evento_id": ""},
        {"actor_id": "nadie"},
        {"fecha": "14/10/2026"},
        {"fecha_es_publicacion": ""},
        {"fecha_es_publicacion": "quizá"},
        {"tipo": "fiesta"},
        {"doc_id": "d-99"},
        {"doc_id": ""},
    ],
)
def test_un_evento_invalido_se_detiene_con_su_registro(cambios: dict[str, str]) -> None:
    r = _validar(_ev(**cambios))
    assert r.eventos == [] and r.filas_cargadas == 0
    (p,) = r.problemas
    assert (p.accion, p.alcance, p.fila) == ("detener", "registro", 2)
    assert p.registro is not None and p.registro["actor_id"] == cambios.get("actor_id", "actor_a")


def test_el_id_repetido_detiene_el_segundo() -> None:
    r = _validar(_ev(), _ev(fecha="2026-10-15"))
    assert len(r.eventos) == 1 and (r.problemas[0].regla, r.problemas[0].fila) == (
        "territorio_faltante_o_duplicado",
        3,
    )


def test_un_actor_retirado_sigue_valiendo() -> None:
    assert len(_validar(_ev(actor_id="actor_b")).eventos) == 1


def test_un_municipio_mal_escrito_se_ignora_con_aviso_y_el_evento_pasa() -> None:
    r = _validar(_ev(municipio_clave="3201"))
    assert r.eventos[0]["cvegeo"] is None
    assert [(p.accion, p.regla) for p in r.problemas] == [("avisar", "clave_inexistente")]


def test_un_municipio_de_otro_estado_se_conserva_con_aviso() -> None:
    r = _validar(_ev(municipio_clave="14025"))
    assert r.eventos[0]["cvegeo"] == "14025"
    assert [(p.accion, p.regla) for p in r.problemas] == [("avisar", "clave_inexistente")]


def test_con_quien_solo_guarda_actores_del_catalogo_y_el_resto_es_un_solo_aviso() -> None:
    r = _validar(
        _ev(con_quien="Actor B; Una Persona Cualquiera; Partido X (el partido)"),
        _ev(evento_id="ev-2", con_quien="Otra Persona"),
    )
    assert r.eventos[0]["con"] == ["actor_b", "partido_x"] and r.eventos[1]["con"] == []
    resumen = [p for p in r.problemas if p.fila is None]
    assert len(resumen) == 1 and resumen[0].accion == "avisar" and resumen[0].alcance == "archivo"
    assert "2" in resumen[0].detalle
    assert "Cualquiera" not in str(r.eventos) and "Cualquiera" not in resumen[0].detalle  # R4, R5


def test_los_ids_del_paquete_incluyen_los_detenidos() -> None:
    r = _validar(_ev(), _ev(evento_id="ev-2", tipo="fiesta"))
    assert r.ids_en_paquete == {"ev-0001", "ev-2"} and len(r.eventos) == 1


def test_faltantes_pide_la_tabla_y_sus_columnas() -> None:
    assert faltantes({}) == [("tablas/eventos.csv", None), ("tablas/documentos.csv", None)]
    sin_tipo: list[dict[str, Any]] = [
        {k: "x" for k in COLUMNAS_REQUERIDAS["tablas/eventos.csv"] if k != "tipo"}
    ]
    docs: list[dict[str, Any]] = [{"doc_id": "d"}]
    assert faltantes({"tablas/eventos.csv": sin_tipo, "tablas/documentos.csv": docs}) == [
        ("tablas/eventos.csv", "tipo")
    ]
    assert faltantes({"tablas/eventos.csv": [], "tablas/documentos.csv": []}) == []
