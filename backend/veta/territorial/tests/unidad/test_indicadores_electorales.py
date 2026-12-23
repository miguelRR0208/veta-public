"""Unidad: indicadores de «Electoral y político» calculados con los resultados (C-25)."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from veta.compartido.eventos import EventoDominio
from veta.territorial.aplicacion.consolidar_valores import FilaValor
from veta.territorial.aplicacion.derivar_indicadores_electorales import (
    EleccionCargada,
    derivar_indicadores_electorales,
)
from veta.territorial.dominio.indicadores_electorales import valor


class RepoFalso:
    def __init__(self) -> None:
        self.guardadas: list[FilaValor] = []
        self.eventos: list[EventoDominio] = []

    def eleccion(self, cargo: str, anio: int) -> EleccionCargada | None:
        return EleccionCargada(4, date(2024, 6, 2), 77) if (cargo, anio) == ("ayuntamiento", 2024) else None

    def resultados(self, eleccion_id: int) -> list[tuple[str, Decimal | None, int | None]]:
        return [("32", Decimal("0.6"), 1000), ("32010", Decimal("0.55"), 200), ("32017", None, None)]

    def indicador(self, clave: str, fecha: date) -> tuple[int, int] | None:
        return {"I-134.PART_AYUN_2024": (1, 11), "I-133.LISTA_AYUN_2024": (2, 22)}.get(clave)

    def territorios(self, claves: set[str]) -> dict[str, int]:
        return {"32": 1, "32010": 10, "32017": 17}

    def guardar_valores(self, filas: Sequence[FilaValor]) -> int:
        self.guardadas += filas
        return len(filas)

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def test_valor_en_porcentaje_y_lista() -> None:
    assert valor("participacion", Decimal("0.55"), 200) == Decimal("55.000000")
    assert valor("lista_nominal", Decimal("0.55"), 200) == Decimal(200)
    assert valor("participacion", None, None) is None and valor("lista_nominal", None, 0) is None


def test_escribe_lo_que_hay_y_dice_lo_que_falta() -> None:
    repo = RepoFalso()
    informe = derivar_indicadores_electorales(repo)
    assert informe == {
        "I-134.PART_AYUN_2024": 2,
        "I-134.PART_GUB_2021": "sin cómputo de gubernatura 2021",
        "I-133.LISTA_AYUN_2024": 2,
    }
    fresnillo = next(f for f in repo.guardadas if f.territorio_id == 10 and f.indicador_id == 1)
    assert fresnillo.valor.valor == Decimal("55.000000")
    assert (fresnillo.version_id, fresnillo.origen, fresnillo.periodo_etiqueta) == (77, "calculado", "2024")
    assert fresnillo.periodo_inicio == fresnillo.periodo_fin == date(2024, 6, 2)
    assert [e.nombre for e in repo.eventos] == ["oro.indicadores_actualizados"]
