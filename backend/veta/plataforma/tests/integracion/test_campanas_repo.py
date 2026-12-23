"""Integración (PostGIS real): casos de uso de campaña con el repositorio ORM, la bitácora y el contexto
de seguridad reales. La exclusividad la garantiza la base aunque la otra campaña no sea visible."""

from typing import Any

import pytest
from django.db import transaction

from veta.plataforma.adaptadores.orm.actor import Actor
from veta.plataforma.adaptadores.orm.actores_repo import RepositorioActoresOrm
from veta.plataforma.adaptadores.orm.campana import Campana as CampanaOrm
from veta.plataforma.adaptadores.orm.campanas_repo import RepositorioCampanasOrm
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad, fijar_contexto
from veta.plataforma.aplicacion.campanas import crear_campana, elegir_campana_activa
from veta.plataforma.dominio.campana import CampanaNoExclusiva, Eleccion, SinAccesoACampana

GUBER_2027 = Eleccion(cargo="gubernatura", cve_ent="32", anio=2027)


def _crear(usuario: Any, nombre: str = "Campaña A", **kw: Any) -> int:
    candidato, _ = Actor.objects.get_or_create(
        clave="candidato_a", defaults={"nombre": "Candidato A", "tipo_id": "contendiente"}
    )
    partido, _ = Actor.objects.get_or_create(
        clave="partido_a", defaults={"nombre": "Partido A", "tipo_id": "partido_coalicion"}
    )
    return crear_campana(
        {
            "nombre": nombre,
            "eleccion": GUBER_2027,
            "etapa": "campana",
            "candidato_actor_id": candidato.pk,
            "partido_actor_id": partido.pk,
            **kw,
        },
        operador_id=usuario.pk,
        repo=RepositorioCampanasOrm(),
        actores=RepositorioActoresOrm(),
        bitacora=BitacoraRepo(),
        fijar_contexto=fijar_contexto,
        transaccion=transaction.atomic,
    )


def test_crear_guarda_campana_miembro_y_bitacora(catalogos: None, crear_usuario: Any) -> None:
    u = crear_usuario("operador-a")
    nuevo = _crear(u)
    with contexto_seguridad(u.pk, [nuevo]):
        c = CampanaOrm.objects.get()
        assert (c.id, c.nombre, c.cargo_id, c.estado_id) == (nuevo, "Campaña A", "gubernatura", "activa")
        assert list(c.miembros.values_list("usuario_id", "rol_id")) == [(u.pk, "operador")]
        assert BitacoraOrm.objects.get().objeto_id == nuevo


def test_segunda_activa_de_la_misma_eleccion_falla_aunque_no_se_vea_la_primera(
    catalogos: None, crear_usuario: Any
) -> None:
    ua, ub = crear_usuario("operador-a"), crear_usuario("operador-b")
    _crear(ua)
    with pytest.raises(CampanaNoExclusiva):
        _crear(ub, nombre="Campaña B")
    with contexto_seguridad(None, []):
        assert BitacoraOrm.objects.filter(campana_id__isnull=False).count() == 0  # nada visible sin contexto


def test_precampana_cerrada_y_campana_activa_conviven(catalogos: None, crear_usuario: Any) -> None:
    u = crear_usuario("operador-a")
    _crear(u, nombre="Precampaña", etapa="precampana", estado="cerrada")
    _crear(u, nombre="Campaña")


def test_elegir_activa_con_y_sin_membresia(catalogos: None, crear_usuario: Any) -> None:
    ua, ub = crear_usuario("operador-a"), crear_usuario("operador-b")
    nuevo = _crear(ua)
    piezas: dict[str, Any] = {
        "repo": RepositorioCampanasOrm(),
        "bitacora": BitacoraRepo(),
        "fijar_contexto": fijar_contexto,
    }
    with contexto_seguridad(ua.pk, []):
        assert elegir_campana_activa(ua.pk, nuevo, **piezas) == nuevo
        assert BitacoraOrm.objects.filter(accion_id="acceso", campana_id=nuevo).count() == 1
    with contexto_seguridad(ub.pk, []), pytest.raises(SinAccesoACampana):
        elegir_campana_activa(ub.pk, nuevo, **piezas)
