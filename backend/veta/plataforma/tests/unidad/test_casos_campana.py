"""Unidad: casos de uso crear campaña y elegir campaña activa, con puertos falsos."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from veta.plataforma.aplicacion.campanas import crear_campana, elegir_campana_activa
from veta.plataforma.dominio.actor import Actor
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.campana import (
    Campana,
    CampanaInvalida,
    CampanaNoExclusiva,
    Eleccion,
    Membresia,
    SinAccesoACampana,
)
from veta.plataforma.puertos.actores import Papel

from .falsos_actores import RepoActoresFalso

GUBER_2027 = Eleccion(cargo="gubernatura", cve_ent="32", anio=2027)


class RepoFalso:
    """Imita a la base: la restricción de exclusividad ve todas las campañas."""

    def __init__(self) -> None:
        self.campanas: dict[int, Campana] = {}
        self.miembros: list[Membresia] = []
        self._siguiente = 100

    def reservar_id(self) -> int:
        self._siguiente += 1
        return self._siguiente

    def insertar(self, campana: Campana) -> None:
        if any(campana.choca_con(otra) for otra in self.campanas.values()):
            raise CampanaNoExclusiva(campana.eleccion)
        self.campanas[campana.id] = campana  # type: ignore[index]

    def agregar_miembro(self, campana_id: int, usuario_id: int, rol: str) -> None:
        estado = self.campanas[campana_id].estado
        self.miembros.append(Membresia(campana_id, usuario_id, rol, activo=True, estado=estado))

    def membresia(self, usuario_id: int, campana_id: int) -> Membresia | None:
        return next(
            (m for m in self.miembros if (m.usuario_id, m.campana_id) == (usuario_id, campana_id)), None
        )


class BitacoraFalsa:
    def __init__(self) -> None:
        self.entradas: list[EntradaBitacora] = []

    def registrar(self, entrada: EntradaBitacora) -> None:
        self.entradas.append(entrada)


@pytest.fixture
def piezas() -> dict[str, Any]:
    pasos: list[Any] = []

    @contextmanager
    def transaccion() -> Iterator[None]:
        pasos.append("abre")
        yield
        pasos.append("cierra")

    actores = RepoActoresFalso()
    candidato = actores.insertar(Actor("persona_uno", "Persona Uno", "contendiente"))
    partido = actores.insertar(Actor("partido_a", "Partido A", "partido_coalicion"))

    return {
        "repo": RepoFalso(),
        "actores": actores,
        "candidato": candidato,
        "partido": partido,
        "bitacora": BitacoraFalsa(),
        "pasos": pasos,
        "transaccion": transaccion,
        "contexto": lambda u, c: pasos.append(("contexto", u, list(c))),
    }


def _crear(p: dict[str, Any], nombre: str = "Campaña A", **kw: Any) -> int:
    datos = {
        "nombre": nombre,
        "eleccion": GUBER_2027,
        "etapa": "campana",
        "candidato_actor_id": p["candidato"],
        "partido_actor_id": p["partido"],
        **kw,
    }
    return crear_campana(
        datos,
        operador_id=7,
        repo=p["repo"],
        actores=p["actores"],
        bitacora=p["bitacora"],
        fijar_contexto=p["contexto"],
        transaccion=p["transaccion"],
    )


def test_crear_reserva_id_fija_contexto_inserta_agrega_operador_y_registra(piezas: dict[str, Any]) -> None:
    nuevo = _crear(piezas)

    assert nuevo == 101
    assert piezas["pasos"] == ["abre", ("contexto", 7, [101]), "cierra"]
    assert piezas["repo"].campanas[101].nombre == "Campaña A"
    assert piezas["repo"].miembros == [Membresia(101, 7, "operador", activo=True, estado="activa")]
    entrada = piezas["bitacora"].entradas[0]
    assert (entrada.accion, entrada.objeto_tipo, entrada.objeto_id) == ("alta", "campana", 101)
    assert (entrada.campana_id, entrada.usuario_id) == (101, 7)
    assert entrada.detalle == {
        "nombre": "Campaña A",
        "cargo": "gubernatura",
        "cve_ent": "32",
        "anio": 2027,
        "candidato": "persona_uno",
        "partido": "partido_a",
    }


def test_el_candidato_queda_como_papel_de_la_campana(piezas: dict[str, Any]) -> None:
    nuevo = _crear(piezas)
    assert piezas["actores"].papeles[(nuevo, piezas["candidato"])] == Papel("candidato", True)
    assert piezas["repo"].campanas[nuevo].candidato_actor_id == piezas["candidato"]
    assert piezas["repo"].campanas[nuevo].partido_actor_id == piezas["partido"]


def test_sin_candidato_o_sin_partido_no_se_crea(piezas: dict[str, Any]) -> None:
    for faltante in ("candidato_actor_id", "partido_actor_id"):
        with pytest.raises(CampanaInvalida, match="candidato y partido"):
            _crear(piezas, **{faltante: None})  # type: ignore[arg-type]
    assert piezas["repo"]._siguiente == 100


def test_el_candidato_debe_ser_un_contendiente_activo(piezas: dict[str, Any]) -> None:
    referente = piezas["actores"].insertar(Actor("referente_uno", "Referente Uno", "referente"))
    retirado = piezas["actores"].insertar(Actor("retirado", "Retirado", "contendiente", activo=False))
    with pytest.raises(CampanaInvalida, match="contendiente"):
        _crear(piezas, candidato_actor_id=referente)
    with pytest.raises(CampanaInvalida, match="retirado"):
        _crear(piezas, candidato_actor_id=retirado)
    with pytest.raises(CampanaInvalida, match="no existe"):
        _crear(piezas, candidato_actor_id=999)
    assert piezas["repo"]._siguiente == 100


def test_el_partido_puede_ser_una_coalicion_creada_en_la_app(piezas: dict[str, Any]) -> None:
    coalicion = piezas["actores"].insertar(Actor("alianza_x", "Alianza X", "partido_coalicion"))
    assert _crear(piezas, partido_actor_id=coalicion) == 101
    persona = piezas["candidato"]
    with pytest.raises(CampanaInvalida, match="partido o coalición"):
        _crear(piezas, nombre="Otra", partido_actor_id=persona)


def test_crear_valida_antes_de_reservar(piezas: dict[str, Any]) -> None:
    with pytest.raises(CampanaInvalida):
        _crear(piezas, nombre="  ")
    assert piezas["repo"]._siguiente == 100
    assert piezas["bitacora"].entradas == []


def test_segunda_campana_activa_de_la_misma_eleccion_no_se_crea(piezas: dict[str, Any]) -> None:
    _crear(piezas)
    with pytest.raises(CampanaNoExclusiva):
        _crear(piezas, nombre="Campaña B")
    assert len(piezas["repo"].campanas) == 1
    assert len(piezas["bitacora"].entradas) == 1


def test_precampana_cerrada_permite_abrir_la_campana(piezas: dict[str, Any]) -> None:
    _crear(piezas, nombre="Precampaña", etapa="precampana", estado="cerrada")
    assert _crear(piezas, nombre="Campaña", etapa="campana") == 102


def test_elegir_activa_siendo_miembro_registra_el_acceso(piezas: dict[str, Any]) -> None:
    nuevo = _crear(piezas)
    piezas["pasos"].clear()
    resultado = elegir_campana_activa(
        7, nuevo, repo=piezas["repo"], bitacora=piezas["bitacora"], fijar_contexto=piezas["contexto"]
    )
    assert resultado == nuevo
    assert piezas["pasos"] == [("contexto", 7, [nuevo])]
    entrada = piezas["bitacora"].entradas[-1]
    assert (entrada.accion, entrada.objeto_tipo, entrada.objeto_id, entrada.campana_id) == (
        "acceso",
        "campana",
        nuevo,
        nuevo,
    )


def test_elegir_activa_sin_ser_miembro_se_niega_y_no_deja_rastro_de_campana(piezas: dict[str, Any]) -> None:
    nuevo = _crear(piezas)
    antes = len(piezas["bitacora"].entradas)
    piezas["pasos"].clear()
    with pytest.raises(SinAccesoACampana):
        elegir_campana_activa(
            99, nuevo, repo=piezas["repo"], bitacora=piezas["bitacora"], fijar_contexto=piezas["contexto"]
        )
    assert len(piezas["bitacora"].entradas) == antes
    assert piezas["pasos"] == []  # no se fija ningún contexto
