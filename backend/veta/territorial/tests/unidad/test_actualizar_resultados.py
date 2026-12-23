"""Unidad: la tabla de lectura de resultados por territorio se calcula desde las casillas de oro con el
reparto de ADR-017, en cuatro niveles (estado, municipio, distrito local y sección)."""

from collections.abc import Sequence

from veta.territorial.aplicacion.actualizar_resultados import (
    EleccionLeida,
    FilaResultado,
    actualizar_resultados,
)
from veta.territorial.aplicacion.totales_electorales import CasillaConVotos
from veta.territorial.dominio.boleta import leer_opcion


def _casilla(
    seccion: int | None, municipio: str | None, distrito: int | None, **votos: int
) -> CasillaConVotos:
    return CasillaConVotos(
        seccion=seccion,
        cvegeo_mun=municipio,
        distrito_local=distrito,
        tipo="basica" if seccion else "voto_anticipado",
        principio="mr",
        anulada=False,
        lista_nominal=100 if seccion else None,
        total_votos=sum(votos.values()),
        votos=[(leer_opcion(c), v) for c, v in votos.items()],
    )


class RepoFalso:
    def __init__(self) -> None:
        self.guardado: dict[int, list[FilaResultado]] = {}
        self.casillas = {
            1: [
                _casilla(100, "32010", 6, PAN=6, PRI=4),
                _casilla(101, "32010", 7, PAN=1, PRI=9),
                _casilla(None, "32056", 1, PAN=2),
            ],
            2: [_casilla(100, "32010", 6, PAN=1)],
        }

    def elecciones(self) -> list[EleccionLeida]:
        return [
            EleccionLeida(1, "32", "ayuntamiento", 2024, "2023-2024"),
            EleccionLeida(2, "32", "gubernatura", 2021, "2020-2021"),
        ]

    def casillas_de_eleccion(self, eleccion_id: int) -> list[CasillaConVotos]:
        return self.casillas[eleccion_id]

    def reemplazar_resultados_lectura(self, eleccion_id: int, filas: Sequence[FilaResultado]) -> int:
        self.guardado[eleccion_id] = list(filas)
        return len(filas)


def test_cuatro_niveles_por_eleccion() -> None:
    repo = RepoFalso()
    assert actualizar_resultados(repo=repo) == {1: 8, 2: 4}
    filas = {(f.nivel, f.clave): f for f in repo.guardado[1]}
    assert set(filas) == {
        ("estado", "32"),
        ("municipio", "32010"),
        ("municipio", "32056"),
        ("distrito", "1"),
        ("distrito", "6"),
        ("distrito", "7"),
        ("seccion", "100"),
        ("seccion", "101"),
    }
    assert filas[("estado", "32")].resultado.total_votos == 22
    assert filas[("municipio", "32010")].resultado.reparto.por_partido == {"pan": 7, "pri": 13}
    seccion = filas[("seccion", "101")]
    assert (seccion.municipio, seccion.estimado) == ("32010", False)
    # El voto anticipado no tiene sección: cuenta en su municipio y su distrito, no en una sección.
    assert ("seccion", "None") not in filas
    # 2021 por sección se liga por número al marco provisional: se marca como estimado.
    assert all(f.estimado for f in repo.guardado[2] if f.nivel == "seccion")
    assert not any(f.estimado for f in repo.guardado[2] if f.nivel != "seccion")


def test_solo_las_elecciones_pedidas() -> None:
    repo = RepoFalso()
    assert actualizar_resultados(repo=repo, elecciones={2}) == {2: 4}
    assert set(repo.guardado) == {2}
