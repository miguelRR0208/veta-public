"""E8, sesión 2: semillas del verificador, estado final de una cifra y el caso de uso de cotejo con dobles."""

import csv
from contextlib import nullcontext
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.entorno.aplicacion.cotejar_cifras import EVENTO_CIFRAS_COTEJADAS, cotejar_cifras
from veta.entorno.dominio import cifras as c
from veta.entorno.dominio import semillas_verificacion as sv
from veta.entorno.dominio.semillas import SemillaInvalida
from veta.entorno.puertos.verificacion import CifraGuardada, CotejoAGuardar
from veta.territorial.aplicacion.valores_oficiales import ValorPublicado

DISCURSO = Path(__file__).resolve().parents[4] / "catalogos" / "discurso"


# --- semillas


def test_las_semillas_versionadas_se_leen_sin_error() -> None:
    def filas(nombre: str) -> list[dict[str, str]]:
        with (DISCURSO / nombre).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    vinculos = sv.vinculos(filas("vinculos_actores.csv"))
    assert vinculos and all(v.tipo == "militante_de" for v in vinculos)
    assert sv.ligas(filas("cifras_indicadores.csv"))
    assert sv.periodos(filas("periodos_nombrados.csv"))
    assert sv.escenarios(filas("escenarios_encuesta.csv"))
    assert sv.metricas(filas("metricas_serie.csv"))
    assert "anual" in sv.no_declarados((DISCURSO / "periodos_no_declarados.txt").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("filas", "mensaje"),
    [
        ([{"nombre": "x", "inicio": "", "fin": ""}], "falta el inicio"),
        ([{"nombre": "x", "inicio": "2024-02-01", "fin": "2024-01-01"}], "antes de empezar"),
        ([{"nombre": "x", "inicio": "2024-13-01", "fin": ""}], "fecha inválida"),
        ([{"nombre": "x", "inicio": "2024-01-01"}, {"nombre": "x", "inicio": "2024-01-01"}], "repetido"),
    ],
)
def test_periodo_invalido_se_detiene(filas: list[dict[str, str]], mensaje: str) -> None:
    with pytest.raises(SemillaInvalida, match=mensaje):
        sv.periodos(filas)


def test_vinculo_repetido_por_actor_y_tipo_se_detiene() -> None:
    fila = {"actor": "a", "vinculado": "p", "tipo": "militante_de"}
    with pytest.raises(SemillaInvalida, match="repetido"):
        sv.vinculos([fila, {**fila, "vinculado": "q"}])
    with pytest.raises(SemillaInvalida, match="necesita"):
        sv.vinculos([{"actor": "a", "vinculado": "", "tipo": "militante_de"}])


def test_escenario_y_metrica_sin_nombre_o_grupo_se_detienen() -> None:
    with pytest.raises(SemillaInvalida, match="sin nombre"):
        sv.escenarios([{"clave": "base", "nombre": ""}])
    with pytest.raises(SemillaInvalida, match="sin grupo"):
        sv.metricas([{"metrica": "x", "grupo": ""}])


# --- estado final


@pytest.mark.parametrize(
    ("paquete", "cotejo", "inconsistente", "esperado"),
    [
        ("por_verificar", "sin_fuente_oficial", False, ("sin_fuente_oficial", True)),
        ("por_verificar", "difiere", False, ("difiere", True)),
        ("coincide", "difiere", False, ("difiere", True)),  # lo oficial manda
        ("inconsistente_consigo_mismo", "sin_fuente_oficial", False, ("inconsistente_consigo_mismo", False)),
        ("difiere", "por_verificar", False, ("difiere", False)),
        ("por_verificar", "sin_fuente_oficial", True, ("inconsistente_consigo_mismo", True)),
        ("por_verificar", "coincide", True, ("coincide", True)),  # el cotejo oficial prevalece
        ("sin_fuente_oficial", "por_verificar", False, ("por_verificar", True)),
    ],
)
def test_resolver_estado(paquete: str, cotejo: str, inconsistente: bool, esperado: tuple[str, bool]) -> None:
    r = c.resolver_estado(paquete, c.Cotejo(cotejo), inconsistente)
    assert (r.estado, r.calculado) == esperado


# --- caso de uso con dobles

TRIMESTRES = [
    (date(2025, 1, 1), date(2025, 3, 31), Decimal("100.5")),
    (date(2025, 4, 1), date(2025, 6, 30), Decimal("110.25")),
    (date(2025, 7, 1), date(2025, 9, 30), Decimal("120")),
    (date(2025, 10, 1), date(2025, 12, 31), Decimal("130.75")),
]
SUMA = sum((v for _, _, v in TRIMESTRES), Decimal(0))


def _valores(indicador: str) -> list[ValorPublicado]:
    return [
        ValorPublicado(
            i, indicador, "Remesas", "32", a, b, f"{a:%Y-%m}", v, "m", False, "F-04", "Remesas", b, b
        )
        for i, (a, b, v) in enumerate(TRIMESTRES, start=1)
    ]


def _cifra(
    i: int,
    texto: str,
    valor: Decimal,
    *,
    estado: str = "por_verificar",
    origen: str = "paquete",
    periodo: str | None = "2025",
) -> CifraGuardada:
    fecha = date(2026, 10, 1)
    return CifraGuardada(i, f"cif-{i}", "actor_a", texto, valor, None, periodo, fecha, None, estado, origen)


class RepoFalso:
    def __init__(self, cifras: list[CifraGuardada]) -> None:
        self._cifras = cifras
        self.guardado: dict[int, CotejoAGuardar] = {}

    def ligas(self) -> dict[str, c.Liga]:
        return {
            "remesas": c.Liga(
                "remesas", "I-061", territorio="32", agregacion="suma", tolerancia_relativa=Decimal("0.05")
            ),
            "programa": c.Liga("programa", None, "sin_registro_publico"),
            "encuesta": c.Liga("encuesta", None, "cifra_de_encuesta"),
        }

    def periodos_nombrados(self) -> dict[str, c.PeriodoNombrado]:
        return {}

    def cifras(self) -> list[CifraGuardada]:
        return self._cifras

    def guardar(self, cifra_id: int, cotejo: CotejoAGuardar) -> bool:
        cambio = self.guardado.get(cifra_id) != cotejo
        self.guardado[cifra_id] = cotejo
        return cambio


def _correr(repo: RepoFalso) -> tuple[Any, list[EventoDominio]]:
    eventos: list[EventoDominio] = []
    r = cotejar_cifras(
        repo=repo,
        valores_de=_valores,
        no_declarados=["anual"],
        publicar=eventos.append,
        transaccion=nullcontext,
    )
    return r, eventos


def test_coteja_suma_de_trimestres_omite_persona_y_encuesta_y_publica_una_vez() -> None:
    cerca = (SUMA * Decimal("1.03")).quantize(Decimal("0.01"))
    lejos = SUMA * 2
    repo = RepoFalso(
        [
            _cifra(1, "remesas", cerca),
            _cifra(2, "remesas", lejos, periodo="2024"),
            _cifra(3, "remesas", lejos, origen="persona"),
            _cifra(4, "encuesta", Decimal(30), estado="coincide"),
            _cifra(5, "programa", Decimal(7), estado="inconsistente_consigo_mismo"),
            _cifra(6, "remesas", lejos, periodo="anual"),
        ]
    )
    r, eventos = _correr(repo)
    g = repo.guardado
    assert (g[1].estado, g[1].valor_oficial, g[1].calculado) == ("coincide", SUMA, True)
    assert g[1].rastro["valores"] == [1, 2, 3, 4] and g[1].indicador_valor is None
    assert (g[2].estado, g[2].motivo) == ("sin_fuente_oficial", "periodo_distinto")  # no hay 2024
    assert 3 not in g and 4 not in g
    assert (g[5].estado, g[5].calculado, g[5].motivo) == ("inconsistente_consigo_mismo", False,
                                                           "sin_registro_publico")  # fmt: skip
    assert (g[6].estado, g[6].rastro["marcas"]) == ("difiere", ["periodo_no_declarado"])
    assert (r.revisadas, r.omitidas_persona, r.omitidas_encuesta, r.conservadas_del_paquete) == (4, 1, 1, 1)
    assert [e.nombre for e in eventos] == [EVENTO_CIFRAS_COTEJADAS]
    _, otra_vez = _correr(repo)
    assert otra_vez == []  # idempotente: sin cambios no hay evento


def test_cifras_del_mismo_actor_que_no_cuadran_se_marcan_con_sus_companeras() -> None:
    repo = RepoFalso([_cifra(1, "programa", Decimal(10)), _cifra(2, "programa", Decimal(20))])
    _correr(repo)
    assert {i: (x.estado, x.rastro["inconsistente_con"]) for i, x in repo.guardado.items()} == {
        1: ("inconsistente_consigo_mismo", ["cif-2"]),
        2: ("inconsistente_consigo_mismo", ["cif-1"]),
    }
