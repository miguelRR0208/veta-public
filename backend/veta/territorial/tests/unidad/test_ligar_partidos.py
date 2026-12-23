"""Liga por clave de los partidos de los cómputos con su actor (7 dic 2026).

Sin la liga no hay partidos de la campaña y el recálculo no da segmentos ni índice de prioridad.
"""

from collections.abc import Iterator, Mapping

import pytest

from veta.plataforma.aplicacion import operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso
from veta.territorial.aplicacion.ligar_partidos import ligar_partidos, ligas_pendientes
from veta.territorial.dominio.bloques import ligas_por_clave


class RepoLigasFalso:
    def __init__(self, partidos: dict[str, int | None], actores: dict[str, int]) -> None:
        self.partidos = partidos
        self.actores = actores
        self.escrituras = 0

    def partidos_sin_liga(self) -> frozenset[str]:
        return frozenset(c for c, a in self.partidos.items() if a is None)

    def actores_partido(self) -> dict[str, int]:
        return self.actores

    def ligar(self, ligas: Mapping[str, int]) -> None:
        self.escrituras += 1
        self.partidos.update(ligas)


@pytest.fixture
def bitacora() -> Iterator[BitacoraFalsa]:
    anteriores = operacion.servicios_actuales()
    falsa = BitacoraFalsa()
    operacion.configurar(outbox=OutboxFalso(), bitacora=falsa, avisos=AvisosFalsos())
    yield falsa
    operacion.restaurar(anteriores)


def test_liga_solo_las_siglas_que_coinciden_con_un_actor() -> None:
    assert ligas_por_clave({"pa", "pb", "loc"}, {"pa": 1, "pb": 2, "otro": 3}) == {"pa": 1, "pb": 2}


def test_sin_actores_no_liga_nada() -> None:
    assert ligas_por_clave({"pa"}, {}) == {}


def test_respeta_lo_ligado_a_mano_y_lo_registra(bitacora: BitacoraFalsa) -> None:
    # «pb» se ligó a mano a otro actor en el panel: no se toca aunque haya un actor con su clave.
    repo = RepoLigasFalso({"pa": None, "pb": 9, "loc": None}, {"pa": 1, "pb": 2})
    assert ligar_partidos(repo, usuario_id=5) == {"pa": 1}
    assert repo.partidos == {"pa": 1, "pb": 9, "loc": None}
    [entrada] = bitacora.entradas
    assert (entrada.accion, entrada.objeto_tipo, entrada.usuario_id) == ("cambio", "oro.partido", 5)
    assert entrada.detalle == {"ligados": ["pa"]}


def test_con_todo_ligado_no_escribe_ni_registra(bitacora: BitacoraFalsa) -> None:
    repo = RepoLigasFalso({"pa": None}, {"pa": 1})
    ligar_partidos(repo)
    assert ligas_pendientes(repo) == {}
    assert ligar_partidos(repo) == {}
    assert repo.escrituras == 1
    assert len(bitacora.entradas) == 1
