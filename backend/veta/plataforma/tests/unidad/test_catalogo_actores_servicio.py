"""Unidad: servicio de catálogo de actores que plataforma ofrece a los demás módulos (patrón de ADR-039).

`entorno` siembra los actores que trae un paquete y consulta el catálogo vigente sin importar los
adaptadores de plataforma. La siembra solo crea lo que falta: nunca toca ni reactiva lo que el operador
cambió.
"""

from contextlib import contextmanager
from typing import Any

import pytest

from veta.plataforma.aplicacion import catalogo_actores as servicio
from veta.plataforma.aplicacion.catalogo_actores import ActorNoValido, ActorNuevo
from veta.plataforma.dominio.bitacora import EntradaBitacora

from .falsos_actores import RepoActoresFalso


class BitacoraFalsa:
    def __init__(self) -> None:
        self.entradas: list[EntradaBitacora] = []

    def registrar(self, entrada: EntradaBitacora) -> None:
        self.entradas.append(entrada)


@contextmanager
def _sin_transaccion() -> Any:
    yield


@pytest.fixture
def configurado() -> Any:
    repo, bitacora = RepoActoresFalso(), BitacoraFalsa()
    servicio.configurar(lambda: repo, lambda: bitacora, lambda: _sin_transaccion())
    yield repo, bitacora
    servicio.configurar(None, None, None)


def test_sembrar_crea_los_que_faltan_y_el_catalogo_los_devuelve_con_su_id(configurado: Any) -> None:
    r = servicio.sembrar(
        [
            ActorNuevo(
                "actor_a",
                "Actor A",
                "contendiente",
                patrones=("actor a",),
                notas="Partido según el prototipo: X",
            ),
            ActorNuevo("partido_x", "Partido X", "partido_coalicion", activo=False),
        ]
    )
    assert r.creados == ("actor_a", "partido_x") and r.existentes == ()
    c = servicio.catalogo()
    assert set(c) == {"actor_a", "partido_x"}
    assert (c["actor_a"].tipo, c["actor_a"].activo, c["actor_a"].nombre) == ("contendiente", True, "Actor A")
    assert c["partido_x"].activo is False
    assert c["actor_a"].id != c["partido_x"].id


def test_sembrar_no_toca_ni_reactiva_lo_que_ya_existe(configurado: Any) -> None:
    _ = configurado
    servicio.sembrar([ActorNuevo("actor_a", "Actor A", "contendiente", activo=False)])
    r = servicio.sembrar([ActorNuevo("actor_a", "Nombre del paquete", "contendiente", activo=True)])
    assert r.creados == () and r.existentes == ("actor_a",)
    assert (
        servicio.catalogo()["actor_a"].activo is False and servicio.catalogo()["actor_a"].nombre == "Actor A"
    )


def test_un_actor_invalido_del_paquete_se_rechaza_con_un_error_de_negocio(configurado: Any) -> None:
    with pytest.raises(ActorNoValido):
        servicio.sembrar([ActorNuevo("Clave Mala", "X", "contendiente")])
    with pytest.raises(ActorNoValido):
        servicio.sembrar([ActorNuevo("x", "X", "tipo_inventado")])


def test_el_servicio_sin_configurar_avisa() -> None:
    servicio.configurar(None, None, None)
    with pytest.raises(RuntimeError, match="sin configurar"):
        servicio.catalogo()
