"""Unidad: reglas puras del catálogo de actores, sus vínculos (alianzas) y su papel en una campaña.

Nada de esto lista personas ni partidos concretos: las pruebas usan actores sintéticos. Los actores reales
se dan de alta desde la aplicación (decisión del 3 nov 2026: nada fijo en el código).
"""

from datetime import date

import pytest

from veta.plataforma.dominio.actor import (
    Actor,
    ActorInvalido,
    PapelInvalido,
    Vinculo,
    VinculoInvalido,
    se_traslapan,
    validar_papel,
    validar_vinculo,
)

# --- Actor


def test_un_actor_valido_se_normaliza() -> None:
    a = Actor(clave="actor_uno", nombre="  Actor Uno  ", tipo="contendiente")
    assert (a.nombre, a.activo, a.patrones, a.notas) == ("Actor Uno", True, (), "")


@pytest.mark.parametrize("clave", ["", "Actor", "1actor", "actor uno", "actor-uno", "a" * 61, "ñandú"])
def test_la_clave_es_minusculas_y_guion_bajo(clave: str) -> None:
    with pytest.raises(ActorInvalido, match="clave"):
        Actor(clave=clave, nombre="X", tipo="opcion")


def test_el_nombre_no_puede_estar_vacio() -> None:
    with pytest.raises(ActorInvalido, match="nombre"):
        Actor(clave="x", nombre="   ", tipo="opcion")


@pytest.mark.parametrize("tipo", ["", "rival", "partido", "CONTENDIENTE"])
def test_el_tipo_debe_ser_uno_de_los_cuatro_del_contrato(tipo: str) -> None:
    with pytest.raises(ActorInvalido, match="tipo"):
        Actor(clave="x", nombre="X", tipo=tipo)


@pytest.mark.parametrize("tipo", ["contendiente", "referente", "partido_coalicion", "opcion"])
def test_los_cuatro_tipos_valen(tipo: str) -> None:
    assert Actor(clave="x", nombre="X", tipo=tipo).tipo == tipo


def test_los_patrones_de_busqueda_son_expresiones_regulares_validas() -> None:
    a = Actor(clave="x", nombre="X", tipo="contendiente", patrones=("actor uno", r"\buno\b"))
    assert a.patrones == ("actor uno", r"\buno\b")
    with pytest.raises(ActorInvalido, match="patrón"):
        Actor(clave="x", nombre="X", tipo="contendiente", patrones=("(sin cerrar",))
    with pytest.raises(ActorInvalido, match="patrón"):
        Actor(clave="x", nombre="X", tipo="contendiente", patrones=("  ",))


# --- Vínculos


def _v(**kw: object) -> Vinculo:
    base: dict[str, object] = {
        "actor_id": 1,
        "vinculado_id": 2,
        "tipo": "integra",
        "desde": None,
        "hasta": None,
    }
    return Vinculo(**{**base, **kw})  # type: ignore[arg-type]


def test_un_vinculo_no_puede_ser_consigo_mismo() -> None:
    with pytest.raises(VinculoInvalido, match="consigo"):
        _v(actor_id=3, vinculado_id=3)


def test_el_tipo_de_vinculo_debe_existir() -> None:
    with pytest.raises(VinculoInvalido, match="tipo"):
        _v(tipo="amigo_de")


def test_el_fin_no_puede_ser_anterior_al_inicio() -> None:
    with pytest.raises(VinculoInvalido, match="fin"):
        _v(desde=date(2027, 1, 2), hasta=date(2027, 1, 1))
    assert _v(desde=date(2027, 1, 1), hasta=date(2027, 1, 1))  # un día vale


@pytest.mark.parametrize(
    ("tipo", "actor", "vinculado"),
    [
        ("militante_de", "contendiente", "partido_coalicion"),
        ("postulado_por", "contendiente", "partido_coalicion"),
        ("integra", "partido_coalicion", "partido_coalicion"),
    ],
)
def test_combinaciones_validas_de_vinculo(tipo: str, actor: str, vinculado: str) -> None:
    validar_vinculo(_v(tipo=tipo), actor, vinculado)


@pytest.mark.parametrize(
    ("tipo", "actor", "vinculado"),
    [
        ("militante_de", "partido_coalicion", "partido_coalicion"),
        ("militante_de", "contendiente", "contendiente"),
        ("postulado_por", "referente", "partido_coalicion"),
        ("integra", "contendiente", "partido_coalicion"),
        ("integra", "partido_coalicion", "opcion"),
    ],
)
def test_combinaciones_invalidas_de_vinculo(tipo: str, actor: str, vinculado: str) -> None:
    with pytest.raises(VinculoInvalido):
        validar_vinculo(_v(tipo=tipo), actor, vinculado)


def test_dos_vinculos_iguales_con_fechas_que_se_cruzan_se_traslapan() -> None:
    a = _v(desde=date(2026, 1, 1), hasta=date(2026, 12, 31))
    assert se_traslapan(a, _v(desde=date(2026, 12, 31), hasta=None))
    assert se_traslapan(a, _v())  # sin fechas = siempre
    assert not se_traslapan(a, _v(desde=date(2027, 1, 1), hasta=None))
    assert not se_traslapan(_v(hasta=date(2025, 12, 31)), a)


def test_vinculos_distintos_no_se_traslapan_aunque_las_fechas_coincidan() -> None:
    assert not se_traslapan(_v(), _v(vinculado_id=9))
    assert not se_traslapan(_v(), _v(tipo="militante_de"))
    assert not se_traslapan(_v(), _v(actor_id=7))


# --- Papel en una campaña


@pytest.mark.parametrize(
    ("rol", "tipo"),
    [("candidato", "contendiente"), ("rival", "contendiente"), ("referente", "referente")],
)
def test_papeles_validos(rol: str, tipo: str) -> None:
    validar_papel(rol, tipo)


@pytest.mark.parametrize(
    ("rol", "tipo"),
    [
        ("candidato", "referente"),
        ("rival", "partido_coalicion"),
        ("referente", "contendiente"),
        ("referente", "opcion"),
        ("moderador", "contendiente"),
    ],
)
def test_papeles_invalidos(rol: str, tipo: str) -> None:
    with pytest.raises(PapelInvalido):
        validar_papel(rol, tipo)
