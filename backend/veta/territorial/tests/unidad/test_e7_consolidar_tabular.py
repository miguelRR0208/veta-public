"""Unidad: consolidar en oro los conjuntos tabulares y el DENUE (E7, Sesión 2).

Con lector y repositorio falsos. El universo de prueba es la entidad 32 con dos municipios
(32001, 32002): los esperados (periodos, conteos, ceros) se calculan desde las filas de entrada.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import FilaTabularLeida
from veta.territorial.aplicacion.consolidar_tabular import (
    Operacion,
    consolidar_denue,
    consolidar_tabular,
)
from veta.territorial.aplicacion.consolidar_valores import (
    ConsolidacionImposible,
    FilaValor,
    IndicadorDeConjunto,
)

MUNICIPIOS = {"32001", "32002"}


@dataclass
class LectorFalso:
    filas: list[FilaTabularLeida] = field(default_factory=list)
    corte: date | None = date(2026, 7, 1)
    conjunto_id: int = 9
    denue: bool = False
    configuracion: dict[str, Any] = field(default_factory=lambda: {"actividad": "0", "estrato": "0"})

    def fecha_corte(self, version_id: int) -> date | None:
        return self.corte

    def conjunto_de_version(self, version_id: int) -> int:
        return self.conjunto_id

    def filas_tabulares(self, version_id: int) -> list[FilaTabularLeida]:
        return self.filas

    def ambitos_00l(self, version_id: int) -> list[tuple[str, str]]:
        return []

    def es_denue(self, version_id: int) -> bool:
        return self.denue

    def configuracion_de_version(self, version_id: int) -> dict[str, Any]:
        return self.configuracion


@dataclass
class RepoFalso:
    indicadores: list[IndicadorDeConjunto] = field(default_factory=list)
    por_clave: dict[str, IndicadorDeConjunto] = field(default_factory=dict)
    guardadas: list[FilaValor] = field(default_factory=list)

    def indicadores_del_conjunto(self, conjunto_id: int, fecha: date) -> list[IndicadorDeConjunto]:
        return self.indicadores

    def indicador_por_clave(self, clave_catalogo: str, fecha: date) -> IndicadorDeConjunto | None:
        return self.por_clave.get(clave_catalogo)

    def territorios(self, claves: set[str]) -> dict[str, int]:
        return {c: int(c) for c in claves if c in ({"32"} | MUNICIPIOS)}

    def municipios_de(self, entidades: set[str]) -> set[str]:
        return set(MUNICIPIOS) if "32" in entidades else set()

    def guardar_valores(self, filas: Sequence[FilaValor]) -> int:
        self.guardadas.extend(filas)
        return len(filas)


@dataclass
class OperacionFalsa(Operacion):
    publicados: list[EventoDominio] = field(default_factory=list)

    def publicar(self, evento: EventoDominio) -> bool:
        self.publicados.append(evento)
        return True


def _fila(fila_origen: int, cvegeo: str, valor: str, fecha: str) -> FilaTabularLeida:
    return FilaTabularLeida(fila_origen, cvegeo, "dato", Decimal(valor), None, {"fecha": fecha})


def _remesas() -> list[FilaTabularLeida]:
    filas: list[FilaTabularLeida] = []
    n = 0
    for cvegeo in ("32", "32001", "32002"):
        for fecha, valor in (("2013-01-01", "0.5"), ("2013-04-01", "0.7")):
            n += 1
            filas.append(_fila(n, cvegeo, valor, fecha))
    return filas


def test_banxico_trimestral_a_oro_con_su_periodo() -> None:
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(61, "dato", 1, frecuencia="trimestral")])
    operacion = OperacionFalsa()
    total = consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=_remesas()), operacion=operacion)
    assert total == 6
    assert len(repo.guardadas) == 6
    etiquetas = {(f.periodo_etiqueta, f.territorio_id) for f in repo.guardadas}
    assert etiquetas == {
        ("2013-T1", 32),
        ("2013-T1", 32001),
        ("2013-T1", 32002),
        ("2013-T2", 32),
        ("2013-T2", 32001),
        ("2013-T2", 32002),
    }
    assert {f.valor.valor for f in repo.guardadas} == {Decimal("0.5"), Decimal("0.7")}
    assert [e.nombre for e in operacion.publicados] == ["oro.indicadores_actualizados"]


def test_las_marcas_de_la_fila_de_plata_viajan_a_oro() -> None:
    """E13, sesión 4: la marca `preliminar` de una cifra llega a su valor; la fila sin marca no la lleva."""
    filas = [
        FilaTabularLeida(1, "32", "dato", Decimal(5), None, {"fecha": "2024-12-31"}),
        FilaTabularLeida(2, "32", "dato", Decimal(6), None, {"fecha": "2025-12-31"}, ("preliminar",)),
    ]
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(100, "dato", 1, frecuencia="anual")])
    consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=filas), operacion=OperacionFalsa())
    marcas = {f.periodo_etiqueta: f.valor.marcas for f in repo.guardadas}
    assert marcas == {"2024": ("censo_completo",), "2025": ("preliminar", "censo_completo")}


def test_sin_filas_no_es_su_version() -> None:
    assert consolidar_tabular(1, repo=RepoFalso(), lector=LectorFalso(filas=[])) is None


def test_sin_indicadores_del_conjunto_no_escribe() -> None:
    assert consolidar_tabular(1, repo=RepoFalso(), lector=LectorFalso(filas=_remesas())) is None


def test_variable_con_texto_se_detiene() -> None:
    filas = [
        FilaTabularLeida(1, "32001", "dato", None, "D2", {"fecha": "2026-10-15"}),
        FilaTabularLeida(2, "32002", "dato", None, "D2", {"fecha": "2026-10-15"}),
    ]
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(52, "dato", 1, frecuencia="quincenal")])
    with pytest.raises(ConsolidacionImposible, match="D2"):
        consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=filas))


def test_dimension_que_no_es_fecha_se_detiene() -> None:
    filas = [
        FilaTabularLeida(1, "32001", "dato", Decimal("5"), None, {"Año": "2025", "Tipo de delito": "Robo"}),
        FilaTabularLeida(2, "32002", "dato", Decimal("3"), None, {"Año": "2025", "Tipo de delito": "Robo"}),
    ]
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(40, "dato", 1, frecuencia="mensual")])
    with pytest.raises(ConsolidacionImposible, match="Tipo de delito"):
        consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=filas))


def test_universo_incompleto_se_detiene() -> None:
    filas = [_fila(1, "32001", "0.5", "2013-01-01")]
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(61, "dato", 1, frecuencia="trimestral")])
    with pytest.raises(ConsolidacionImposible, match="32002"):
        consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=filas))


def test_territorio_desconocido_se_detiene() -> None:
    filas = [_fila(1, "32001", "0.5", "2013-01-01"), _fila(2, "99999", "0.5", "2013-01-01")]
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(61, "dato", 1, frecuencia="trimestral")])
    with pytest.raises(ConsolidacionImposible, match="99999"):
        consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=filas))


def test_sin_fecha_de_corte_se_detiene() -> None:
    repo = RepoFalso(indicadores=[IndicadorDeConjunto(61, "dato", 1, frecuencia="trimestral")])
    with pytest.raises(ConsolidacionImposible, match="fecha de corte"):
        consolidar_tabular(1, repo=repo, lector=LectorFalso(filas=_remesas(), corte=None))


# ------------------------------------------------------------------------------------------- DENUE
# Cuantificar (E7, Sesión 3): cada fila es un conteo de la API — variable «total», cvegeo el AG
# (municipio de 5 dígitos), dimensiones la actividad (AE). No se reconstruye ningún
# establecimiento: la API ya devolvió el conteo por área y actividad.
# Con la actividad «0» la API devuelve la jerarquía completa (sector de 2 dígitos, subsector de 3,
# rama de 4…): cada establecimiento sale una vez por nivel. Verificado con Fresnillo el 8 nov 2026:
# sector, subsector y rama suman 10,422 cada uno. El total del municipio es el del nivel de sector.


def _conteo(n: int, ag: str, total: str, ae: str = "11") -> FilaTabularLeida:
    return FilaTabularLeida(n, ag, "total", Decimal(total), None, {"AE": ae})


def _jerarquia(ag: str, sector: str, subsectores: dict[str, str], inicio: int = 1) -> list[FilaTabularLeida]:
    """Una respuesta con la forma real: un sector y sus subsectores, que suman lo mismo."""
    filas = [_conteo(inicio, ag, sector, "11")]
    for i, (clave, total) in enumerate(subsectores.items(), start=inicio + 1):
        filas.append(_conteo(i, ag, total, clave))
    return filas


def test_denue_cuenta_el_nivel_de_sector_y_el_cero_es_un_dato() -> None:
    filas = [
        *_jerarquia("32001", "5", {"111": "4", "112": "1"}),
        *_jerarquia("32002", "0", {"111": "0", "112": "0"}, inicio=10),
    ]
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    total = consolidar_denue(
        1, repo=repo, lector=LectorFalso(filas=filas, denue=True), operacion=OperacionFalsa()
    )
    assert total == 2  # un valor por municipio, incluido el cero
    por_municipio = {f.territorio_id: f.valor.valor for f in repo.guardadas}
    # 5 y no 10: el sector (5) y sus subsectores (4 + 1) son el mismo conjunto de establecimientos.
    assert por_municipio == {32001: Decimal(5), 32002: Decimal(0)}
    assert repo.guardadas[0].periodo_etiqueta == "2026-S2"  # el corte es 2026-07-01


def test_denue_niveles_que_no_cuadran_se_detienen() -> None:
    filas = [*_jerarquia("32001", "5", {"111": "4", "112": "2"}), *_jerarquia("32002", "0", {}, inicio=10)]
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    with pytest.raises(ConsolidacionImposible, match="no cuadran"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=filas, denue=True))
    assert repo.guardadas == []  # no se guardó nada


def test_denue_sin_nivel_de_sector_se_detiene() -> None:
    filas = [_conteo(1, "32001", "4", "111"), _conteo(2, "32001", "1", "112")]
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    with pytest.raises(ConsolidacionImposible, match="sector"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=filas, denue=True))


def test_denue_actividad_repetida_o_invalida_se_detiene() -> None:
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    repetida = [_conteo(1, "32001", "5", "11"), _conteo(2, "32001", "5", "11")]
    with pytest.raises(ConsolidacionImposible, match="repite"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=repetida, denue=True))
    invalida = [_conteo(1, "32001", "5", "0")]
    with pytest.raises(ConsolidacionImposible, match="actividad"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=invalida, denue=True))


def test_denue_sin_total_numerico_se_detiene() -> None:
    filas = [_conteo(1, "32001", "5"), FilaTabularLeida(2, "32002", "total", None, "muchos", {"AE": "0"})]
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    with pytest.raises(ConsolidacionImposible, match="total"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=filas, denue=True))


def test_denue_que_no_cubre_un_municipio_se_detiene() -> None:
    filas = [_conteo(1, "32001", "5")]
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    with pytest.raises(ConsolidacionImposible, match="32002"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=filas, denue=True))


def test_denue_sin_filas_se_detiene() -> None:
    repo = RepoFalso(por_clave={"I-015": IndicadorDeConjunto(15, "", 1, frecuencia="semestral")})
    with pytest.raises(ConsolidacionImposible, match="conteo"):
        consolidar_denue(1, repo=repo, lector=LectorFalso(filas=[], denue=True))


def test_denue_no_es_su_version() -> None:
    assert consolidar_denue(1, repo=RepoFalso(), lector=LectorFalso(denue=False)) is None
