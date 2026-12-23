"""Unidad: casos de uso del catálogo de actores, sus vínculos y su papel en una campaña, con puertos falsos.

Regla del 3 nov 2026: los actores se dan de alta, se editan y se retiran desde la aplicación. Retirar nunca
borra (sus afirmaciones y encuestas quedan), y sembrar solo crea lo que falta: nunca toca, ni reactiva, un
actor que el operador ya cambió.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

import pytest

from veta.plataforma.aplicacion.actores import (
    agregar_vinculo,
    asignar_papel,
    cerrar_vinculo,
    crear_actor,
    editar_actor,
    retirar_papel,
    sembrar_actores,
)
from veta.plataforma.dominio.actor import (
    Actor,
    ActorDuplicado,
    ActorEnUso,
    ActorInvalido,
    ActorNoEncontrado,
    PapelInvalido,
    Vinculo,
    VinculoInvalido,
    VinculoTraslapado,
)
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.puertos.actores import Papel

from .falsos_actores import RepoActoresFalso


class BitacoraFalsa:
    def __init__(self) -> None:
        self.entradas: list[EntradaBitacora] = []

    def registrar(self, entrada: EntradaBitacora) -> None:
        self.entradas.append(entrada)


@pytest.fixture
def p() -> dict[str, Any]:
    pasos: list[str] = []

    @contextmanager
    def transaccion() -> Iterator[None]:
        pasos.append("abre")
        yield
        pasos.append("cierra")

    return {
        "repo": RepoActoresFalso(),
        "bitacora": BitacoraFalsa(),
        "pasos": pasos,
        "transaccion": transaccion,
    }


def _kw(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "usuario_id": 7,
        "repo": p["repo"],
        "bitacora": p["bitacora"],
        "transaccion": p["transaccion"],
    }


def _actor(clave: str = "actor_uno", tipo: str = "contendiente", **kw: Any) -> Actor:
    return Actor(clave=clave, nombre=kw.pop("nombre", clave.replace("_", " ").title()), tipo=tipo, **kw)


# --- crear


def test_crear_guarda_y_registra_el_alta_sin_el_nombre(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    assert p["repo"].actores[nuevo].clave == "actor_uno"
    assert p["pasos"] == ["abre", "cierra"]
    e = p["bitacora"].entradas[0]
    assert (e.accion, e.objeto_tipo, e.objeto_id, e.usuario_id) == ("alta", "actor", nuevo, 7)
    assert e.detalle == {"clave": "actor_uno", "tipo": "contendiente"}


def test_crear_con_una_clave_repetida_se_niega_y_no_deja_rastro(p: dict[str, Any]) -> None:
    crear_actor(_actor(), **_kw(p))
    with pytest.raises(ActorDuplicado):
        crear_actor(_actor(nombre="Otro nombre"), **_kw(p))
    assert len(p["repo"].actores) == 1
    assert len(p["bitacora"].entradas) == 1


# --- editar y retirar


def test_editar_registra_el_antes_y_el_despues_solo_de_lo_que_cambio(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    cambio = editar_actor(nuevo, _actor(nombre="Nombre Corregido"), **_kw(p))
    assert cambio is True
    assert p["repo"].actores[nuevo].nombre == "Nombre Corregido"
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.objeto_tipo, e.objeto_id) == ("cambio", "actor", nuevo)
    assert e.detalle == {
        "clave": "actor_uno",
        "antes": {"nombre": "Actor Uno"},
        "despues": {"nombre": "Nombre Corregido"},
    }


def test_editar_sin_cambios_no_hace_nada(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    assert editar_actor(nuevo, _actor(), **_kw(p)) is False
    assert len(p["bitacora"].entradas) == 1


def test_la_clave_de_un_actor_no_cambia(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    with pytest.raises(ActorInvalido, match="clave"):
        editar_actor(nuevo, _actor(clave="otra_clave"), **_kw(p))


def test_editar_un_actor_inexistente(p: dict[str, Any]) -> None:
    with pytest.raises(ActorNoEncontrado):
        editar_actor(99, _actor(), **_kw(p))


def test_retirar_es_una_baja_que_no_borra(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    editar_actor(nuevo, _actor(activo=False), **_kw(p))
    assert p["repo"].actores[nuevo].activo is False
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.detalle) == (
        "baja",
        {"clave": "actor_uno", "antes": {"activo": True}, "despues": {"activo": False}},
    )


def test_reactivar_es_un_cambio(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(activo=False), **_kw(p))
    editar_actor(nuevo, _actor(activo=True), **_kw(p))
    assert p["bitacora"].entradas[-1].accion == "cambio"


def test_no_se_retira_a_quien_es_candidato_de_una_campana_activa(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    p["repo"].campanas_activas_de[nuevo] = [101]
    with pytest.raises(ActorEnUso, match="candidato"):
        editar_actor(nuevo, _actor(activo=False), **_kw(p))
    assert p["repo"].actores[nuevo].activo is True


def test_si_el_candidato_ya_no_esta_en_campanas_activas_si_se_retira(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor(), **_kw(p))
    p["repo"].campanas_activas_de[nuevo] = []
    editar_actor(nuevo, _actor(activo=False), **_kw(p))
    assert p["repo"].actores[nuevo].activo is False


def test_un_referente_que_decide_contender_cambia_de_tipo_si_no_tiene_relaciones(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor("persona", "referente"), **_kw(p))
    editar_actor(nuevo, _actor("persona", "contendiente"), **_kw(p))
    assert p["repo"].actores[nuevo].tipo == "contendiente"


def test_el_tipo_no_cambia_si_el_actor_ya_tiene_papeles_o_vinculos(p: dict[str, Any]) -> None:
    nuevo = crear_actor(_actor("persona", "referente"), **_kw(p))
    asignar_papel(101, nuevo, "referente", **_kw(p))
    with pytest.raises(ActorInvalido, match="tipo"):
        editar_actor(nuevo, _actor("persona", "contendiente"), **_kw(p))
    assert p["repo"].actores[nuevo].tipo == "referente"


# --- sembrar


def test_sembrar_crea_solo_lo_que_falta_y_registra_una_entrada(p: dict[str, Any]) -> None:
    existente = crear_actor(_actor("ya_estaba", nombre="Nombre del operador", activo=False), **_kw(p))
    antes = len(p["bitacora"].entradas)
    r = sembrar_actores(
        [
            _actor("ya_estaba", nombre="Nombre del paquete"),
            _actor("nuevo_uno"),
            _actor("nuevo_dos", "opcion"),
        ],
        **_kw(p),
    )
    assert (r.creados, r.existentes) == (("nuevo_uno", "nuevo_dos"), ("ya_estaba",))
    # lo que el operador cambió no se toca ni se reactiva
    assert (p["repo"].actores[existente].nombre, p["repo"].actores[existente].activo) == (
        "Nombre del operador",
        False,
    )
    assert len(p["bitacora"].entradas) == antes + 1
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.objeto_tipo, e.objeto_id) == ("alta", "actor", None)
    assert e.detalle == {"creados": ["nuevo_uno", "nuevo_dos"], "existentes": 1}


def test_sembrar_dos_veces_no_cambia_nada(p: dict[str, Any]) -> None:
    sembrar_actores([_actor("a"), _actor("b")], **_kw(p))
    r = sembrar_actores([_actor("a"), _actor("b")], **_kw(p))
    assert (r.creados, r.existentes) == ((), ("a", "b"))
    assert len(p["bitacora"].entradas) == 1  # la segunda corrida no deja entrada


def test_sembrar_una_clave_repetida_en_el_mismo_paquete_se_queda_con_la_primera(p: dict[str, Any]) -> None:
    r = sembrar_actores([_actor("a", nombre="Primera"), _actor("a", nombre="Segunda")], **_kw(p))
    assert r.creados == ("a",)
    assert p["repo"].por_clave("a").actor.nombre == "Primera"  # type: ignore[union-attr]


# --- vínculos (alianzas)


def _partido_y_coalicion(p: dict[str, Any]) -> tuple[int, int, int]:
    contendiente = crear_actor(_actor("persona"), **_kw(p))
    partido = crear_actor(_actor("partido_a", "partido_coalicion"), **_kw(p))
    coalicion = crear_actor(_actor("coalicion_x", "partido_coalicion"), **_kw(p))
    return contendiente, partido, coalicion


def test_un_partido_se_integra_a_una_coalicion_creada_en_la_app(p: dict[str, Any]) -> None:
    _, partido, coalicion = _partido_y_coalicion(p)
    nuevo = agregar_vinculo(Vinculo(partido, coalicion, "integra", date(2027, 1, 1), None), **_kw(p))
    assert p["repo"].vinculos[nuevo].vinculado_id == coalicion
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.objeto_tipo, e.objeto_id) == ("alta", "actor_vinculo", nuevo)
    assert e.detalle == {
        "actor": "partido_a",
        "vinculado": "coalicion_x",
        "tipo": "integra",
        "desde": "2027-01-01",
    }


def test_el_vinculo_valida_los_tipos_de_los_dos_actores(p: dict[str, Any]) -> None:
    persona, partido, _ = _partido_y_coalicion(p)
    with pytest.raises(VinculoInvalido):
        agregar_vinculo(Vinculo(partido, persona, "integra", None, None), **_kw(p))
    assert p["repo"].vinculos == {}


def test_el_vinculo_con_un_actor_inexistente(p: dict[str, Any]) -> None:
    _, partido, _ = _partido_y_coalicion(p)
    with pytest.raises(ActorNoEncontrado):
        agregar_vinculo(Vinculo(partido, 999, "integra", None, None), **_kw(p))


def test_no_se_repite_el_mismo_vinculo_en_fechas_que_se_cruzan(p: dict[str, Any]) -> None:
    _, partido, coalicion = _partido_y_coalicion(p)
    agregar_vinculo(Vinculo(partido, coalicion, "integra", date(2027, 1, 1), date(2027, 6, 30)), **_kw(p))
    with pytest.raises(VinculoTraslapado):
        agregar_vinculo(Vinculo(partido, coalicion, "integra", date(2027, 6, 30), None), **_kw(p))
    # después de que termina, sí puede volver a integrarse
    agregar_vinculo(Vinculo(partido, coalicion, "integra", date(2027, 7, 1), None), **_kw(p))
    assert len(p["repo"].vinculos) == 2


def test_cerrar_un_vinculo_pone_fecha_de_fin_y_lo_registra(p: dict[str, Any]) -> None:
    _, partido, coalicion = _partido_y_coalicion(p)
    nuevo = agregar_vinculo(Vinculo(partido, coalicion, "integra", date(2027, 1, 1), None), **_kw(p))
    cerrar_vinculo(nuevo, date(2027, 3, 1), **_kw(p))
    assert p["repo"].vinculos[nuevo].hasta == date(2027, 3, 1)
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.objeto_tipo, e.objeto_id) == ("cambio", "actor_vinculo", nuevo)
    assert e.detalle == {"hasta": "2027-03-01"}


def test_cerrar_un_vinculo_antes_de_su_inicio_se_niega(p: dict[str, Any]) -> None:
    _, partido, coalicion = _partido_y_coalicion(p)
    nuevo = agregar_vinculo(Vinculo(partido, coalicion, "integra", date(2027, 1, 1), None), **_kw(p))
    with pytest.raises(VinculoInvalido, match="fin"):
        cerrar_vinculo(nuevo, date(2026, 12, 31), **_kw(p))


# --- papel en una campaña


def test_asignar_un_papel_lo_guarda_y_lo_registra_en_la_campana(p: dict[str, Any]) -> None:
    rival = crear_actor(_actor("rival_uno"), **_kw(p))
    asignar_papel(101, rival, "rival", **_kw(p))
    assert p["repo"].papeles[(101, rival)] == Papel("rival", True)
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.objeto_tipo, e.objeto_id, e.campana_id) == (
        "configuracion",
        "campana_actor",
        rival,
        101,
    )
    assert e.detalle == {"actor": "rival_uno", "rol": "rival", "activo": True}


def test_asignar_el_mismo_papel_otra_vez_no_hace_nada(p: dict[str, Any]) -> None:
    rival = crear_actor(_actor("rival_uno"), **_kw(p))
    asignar_papel(101, rival, "rival", **_kw(p))
    n = len(p["bitacora"].entradas)
    asignar_papel(101, rival, "rival", **_kw(p))
    assert len(p["bitacora"].entradas) == n


def test_el_papel_debe_corresponder_al_tipo_de_actor(p: dict[str, Any]) -> None:
    partido = crear_actor(_actor("partido_a", "partido_coalicion"), **_kw(p))
    with pytest.raises(PapelInvalido):
        asignar_papel(101, partido, "rival", **_kw(p))


def test_un_actor_retirado_no_recibe_papel_nuevo(p: dict[str, Any]) -> None:
    retirado = crear_actor(_actor("retirado", activo=False), **_kw(p))
    with pytest.raises(PapelInvalido, match="retirado"):
        asignar_papel(101, retirado, "rival", **_kw(p))


def test_el_candidato_de_la_campana_no_se_asigna_como_papel_suelto(p: dict[str, Any]) -> None:
    a = crear_actor(_actor("a"), **_kw(p))
    b = crear_actor(_actor("b"), **_kw(p))
    p["repo"].candidatos[101] = a
    asignar_papel(101, a, "candidato", **_kw(p))  # es el candidato de la campaña
    with pytest.raises(PapelInvalido, match="candidato"):
        asignar_papel(101, b, "candidato", **_kw(p))


def test_retirar_a_un_rival_de_la_campana_no_lo_borra_ni_toca_a_las_demas(p: dict[str, Any]) -> None:
    rival = crear_actor(_actor("rival_uno"), **_kw(p))
    asignar_papel(101, rival, "rival", **_kw(p))
    asignar_papel(102, rival, "rival", **_kw(p))
    retirar_papel(101, rival, **_kw(p))
    assert p["repo"].papeles[(101, rival)] == Papel("rival", False)
    assert p["repo"].papeles[(102, rival)] == Papel("rival", True)
    assert p["repo"].actores[rival].activo is True  # sigue en el catálogo general
    e = p["bitacora"].entradas[-1]
    assert (e.accion, e.campana_id) == ("baja", 101)
    assert e.detalle == {"actor": "rival_uno", "rol": "rival"}


def test_no_se_retira_el_papel_de_candidato(p: dict[str, Any]) -> None:
    a = crear_actor(_actor("a"), **_kw(p))
    p["repo"].candidatos[101] = a
    asignar_papel(101, a, "candidato", **_kw(p))
    with pytest.raises(PapelInvalido, match="candidato"):
        retirar_papel(101, a, **_kw(p))


def test_retirar_un_papel_que_no_existe(p: dict[str, Any]) -> None:
    a = crear_actor(_actor("a"), **_kw(p))
    with pytest.raises(PapelInvalido, match="no tiene papel"):
        retirar_papel(101, a, **_kw(p))


def test_dar_o_retirar_un_papel_avisa_para_rehacer_la_configuracion(p: dict[str, Any]) -> None:
    """C-21: cada cambio real de papel avisa una vez; repetir lo mismo no avisa."""
    rival = crear_actor(_actor("rival_c21"), **_kw(p))
    avisos: list[tuple[int, dict[str, Any]]] = []

    def al_cambiar(campana_id: int, detalle: Any) -> None:
        avisos.append((campana_id, dict(detalle)))

    asignar_papel(101, rival, "rival", **_kw(p), al_cambiar=al_cambiar)
    asignar_papel(101, rival, "rival", **_kw(p), al_cambiar=al_cambiar)  # sin cambio
    retirar_papel(101, rival, **_kw(p), al_cambiar=al_cambiar)
    retirar_papel(101, rival, **_kw(p), al_cambiar=al_cambiar)  # ya estaba retirado
    assert avisos == [
        (101, {"actor": "rival_c21", "rol": "rival", "activo": True}),
        (101, {"actor": "rival_c21", "rol": "rival", "activo": False}),
    ]
