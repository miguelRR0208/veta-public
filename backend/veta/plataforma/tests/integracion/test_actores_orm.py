"""Integración: el catálogo de actores, sus vínculos y su papel por campaña contra PostGIS real.

Los actores de las pruebas son sintéticos («Actor A»…): nada de personas reales (R9). Incluye la seguridad
por fila de campana.campana_actor (RT-05) y el recorrido completo de los casos de uso sobre el ORM.
"""

from datetime import date
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from veta.plataforma.adaptadores.orm.actor import Actor as ActorOrm
from veta.plataforma.adaptadores.orm.actor import ActorVinculo
from veta.plataforma.adaptadores.orm.actores_repo import RepositorioActoresOrm
from veta.plataforma.adaptadores.orm.campana import CampanaActor
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.aplicacion.actores import (
    agregar_vinculo,
    asignar_papel,
    crear_actor,
    editar_actor,
    retirar_papel,
    sembrar_actores,
)
from veta.plataforma.dominio.actor import (
    Actor,
    ActorDuplicado,
    ActorEnUso,
    PapelInvalido,
    Vinculo,
    VinculoTraslapado,
)
from veta.plataforma.puertos.actores import Papel

pytestmark = pytest.mark.django_db(transaction=True)


def _kw(usuario_id: int | None = None) -> dict[str, Any]:
    return {
        "usuario_id": usuario_id,
        "repo": RepositorioActoresOrm(),
        "bitacora": BitacoraRepo(),
        "transaccion": transaction.atomic,
    }


def _crear(clave: str, tipo: str = "contendiente", **kw: Any) -> int:
    return crear_actor(Actor(clave=clave, nombre=clave.replace("_", " ").title(), tipo=tipo, **kw), **_kw())


# --- repositorio


def test_un_actor_se_guarda_y_se_lee_con_sus_patrones(catalogos: None) -> None:
    nuevo = _crear("actor_a", patrones=("actor a", r"\ba\b"), notas="  nota  ")
    guardado = RepositorioActoresOrm().por_clave("actor_a")
    assert guardado is not None and guardado.id == nuevo
    assert guardado.actor == Actor(
        clave="actor_a", nombre="Actor A", tipo="contendiente", patrones=("actor a", r"\ba\b"), notas="nota"
    )
    assert RepositorioActoresOrm().por_id(nuevo) == guardado
    assert RepositorioActoresOrm().por_clave("no_existe") is None


def test_la_clave_repetida_se_detiene_con_un_error_de_negocio(catalogos: None) -> None:
    _crear("actor_a")
    with pytest.raises(ActorDuplicado):
        _crear("actor_a")


def test_la_base_tambien_impide_dos_actores_con_la_misma_clave(catalogos: None) -> None:
    _crear("actor_a")
    with pytest.raises(IntegrityError), transaction.atomic():
        ActorOrm.objects.create(clave="actor_a", nombre="Otro", tipo_id="opcion")


def test_un_tipo_fuera_del_catalogo_lo_detiene_la_base(catalogos: None) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        ActorOrm.objects.create(clave="x", nombre="X", tipo_id="rival")


def test_los_vinculos_se_ordenan_y_la_base_impide_el_vinculo_consigo_mismo(catalogos: None) -> None:
    a = _crear("partido_a", "partido_coalicion")
    with pytest.raises(IntegrityError), transaction.atomic():
        ActorVinculo.objects.create(actor_id=a, vinculado_id=a, tipo_id="integra")


def test_la_base_impide_un_fin_anterior_al_inicio(catalogos: None) -> None:
    a = _crear("partido_a", "partido_coalicion")
    b = _crear("coalicion_x", "partido_coalicion")
    with pytest.raises(IntegrityError), transaction.atomic():
        ActorVinculo.objects.create(
            actor_id=a, vinculado_id=b, tipo_id="integra", desde=date(2027, 2, 1), hasta=date(2027, 1, 1)
        )


# --- alianzas flexibles


def test_una_coalicion_creada_en_la_app_se_arma_y_se_deshace_con_fechas(catalogos: None) -> None:
    pan = _crear("partido_a", "partido_coalicion")
    pri = _crear("partido_b", "partido_coalicion")
    alianza = _crear("alianza_x", "partido_coalicion")
    v1 = agregar_vinculo(Vinculo(pan, alianza, "integra", date(2027, 1, 1), date(2027, 3, 31)), **_kw())
    agregar_vinculo(Vinculo(pri, alianza, "integra", date(2027, 1, 1)), **_kw())
    # el partido A sale en marzo y vuelve en junio: dos vínculos que no se cruzan
    agregar_vinculo(Vinculo(pan, alianza, "integra", date(2027, 6, 1)), **_kw())
    with pytest.raises(VinculoTraslapado):
        agregar_vinculo(Vinculo(pan, alianza, "integra", date(2027, 3, 1), date(2027, 7, 1)), **_kw())

    repo = RepositorioActoresOrm()
    primero = repo.vinculos_de(pan)[0]
    assert (primero.id == v1, primero.vinculo.hasta) == (True, date(2027, 3, 31))
    assert len(repo.vinculos_de(pan)) == 2
    assert repo.tiene_relaciones(pan) and repo.tiene_relaciones(alianza)


# --- papel por campaña y seguridad por fila


def test_el_papel_vive_en_la_campana_y_no_se_ve_desde_otra(
    catalogos: None, crear_campana: Any, crear_usuario: Any
) -> None:
    u = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(u,))
    b = crear_campana("Campaña B", anio=2030, miembros=(u,))
    rival = _crear("rival_uno")

    with contexto_seguridad(u.pk, [a.pk]):
        asignar_papel(a.pk, rival, "rival", **_kw(u.pk))
        assert RepositorioActoresOrm().papel_de(a.pk, rival) == Papel("rival", True)
    with contexto_seguridad(u.pk, [b.pk]):
        assert RepositorioActoresOrm().papel_de(a.pk, rival) is None  # aislamiento (RT-05)
        assert CampanaActor.objects.count() == 0
    with contexto_seguridad(None, []):
        assert CampanaActor.objects.count() == 0  # sin contexto no hay filas


def test_no_se_escribe_un_papel_en_otra_campana(
    catalogos: None, crear_campana: Any, crear_usuario: Any
) -> None:
    u = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(u,))
    b = crear_campana("Campaña B", anio=2030, miembros=(u,))
    rival = _crear("rival_uno")
    with pytest.raises(Exception, match="row-level security"), contexto_seguridad(u.pk, [a.pk]):
        CampanaActor.objects.create(campana_id=b.pk, actor_id=rival, rol_id="rival")


def test_retirar_a_un_rival_de_una_campana_no_lo_quita_de_otra(
    catalogos: None, crear_campana: Any, crear_usuario: Any
) -> None:
    u = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(u,))
    b = crear_campana("Campaña B", anio=2030, miembros=(u,))
    rival = _crear("rival_uno")
    for c in (a, b):
        with contexto_seguridad(u.pk, [c.pk]):
            asignar_papel(c.pk, rival, "rival", **_kw(u.pk))
    with contexto_seguridad(u.pk, [a.pk]):
        retirar_papel(a.pk, rival, **_kw(u.pk))
        assert RepositorioActoresOrm().papel_de(a.pk, rival) == Papel("rival", False)
    with contexto_seguridad(u.pk, [b.pk]):
        assert RepositorioActoresOrm().papel_de(b.pk, rival) == Papel("rival", True)
    assert ActorOrm.objects.get(pk=rival).activo is True


def test_un_solo_candidato_activo_por_campana_lo_garantiza_la_base(
    catalogos: None, crear_campana: Any, crear_usuario: Any
) -> None:
    u = crear_usuario("operador-a")
    a = crear_campana("Campaña A", miembros=(u,))
    uno, dos = _crear("persona_uno"), _crear("persona_dos")
    with contexto_seguridad(u.pk, [a.pk]):
        CampanaActor.objects.create(campana_id=a.pk, actor_id=uno, rol_id="candidato")
        with pytest.raises(IntegrityError), transaction.atomic():
            CampanaActor.objects.create(campana_id=a.pk, actor_id=dos, rol_id="candidato")


def test_el_candidato_de_la_campana_sale_de_la_campana(
    catalogos: None, crear_campana: Any, crear_usuario: Any
) -> None:
    u = crear_usuario("operador-a")
    persona = _crear("persona_uno")
    a = crear_campana("Campaña A", miembros=(u,), candidato_actor_id=persona)
    with contexto_seguridad(u.pk, [a.pk]):
        repo = RepositorioActoresOrm()
        assert repo.candidato_de(a.pk) == persona
        assert repo.campanas_activas_con_candidato(persona) == [a.pk]
        asignar_papel(a.pk, persona, "candidato", **_kw(u.pk))
        with pytest.raises(PapelInvalido, match="candidato"):
            asignar_papel(a.pk, _crear("persona_dos"), "candidato", **_kw(u.pk))
        with pytest.raises(ActorEnUso):
            editar_actor(
                persona, Actor("persona_uno", "Persona Uno", "contendiente", activo=False), **_kw(u.pk)
            )


# --- siembra y bitácora


def test_sembrar_no_toca_lo_que_el_operador_cambio_y_deja_bitacora_sin_nombres(catalogos: None) -> None:
    existente = _crear("actor_a")
    editar_actor(existente, Actor("actor_a", "Nombre del operador", "contendiente", activo=False), **_kw(5))
    r = sembrar_actores(
        [Actor("actor_a", "Nombre del paquete", "contendiente"), Actor("actor_b", "Actor B", "opcion")],
        **_kw(5),
    )
    assert (r.creados, r.existentes) == (("actor_b",), ("actor_a",))
    a = ActorOrm.objects.get(clave="actor_a")
    assert (a.nombre, a.activo) == ("Nombre del operador", False)

    with contexto_seguridad(None, []):
        filas = list(BitacoraOrm.objects.filter(objeto_tipo="actor").order_by("id"))
    assert [f.accion_id for f in filas] == ["alta", "baja", "alta"]
    assert filas[1].detalle == {  # el cambio de nombre y el retiro van en la misma entrada
        "clave": "actor_a",
        "antes": {"nombre": "Actor A", "activo": True},
        "despues": {"nombre": "Nombre del operador", "activo": False},
    }
    assert filas[2].detalle == {"creados": ["actor_b"], "existentes": 1}
    assert all("Paquete" not in str(f.detalle) for f in filas)
