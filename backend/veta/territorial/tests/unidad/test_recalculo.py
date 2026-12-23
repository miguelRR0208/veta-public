"""Unidad: bloques de la campaña, recálculo por campaña y escenarios guardados (E4, commit 2).

Los valores esperados se calculan con las funciones del dominio sobre los mismos datos de prueba.
"""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from veta.plataforma.aplicacion import alianzas, configuracion, operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso
from veta.territorial.aplicacion.actualizar_resultados import EleccionLeida
from veta.territorial.aplicacion.escenarios_campana import NuevoEscenario, guardar_escenario
from veta.territorial.aplicacion.recalcular_campana import recalcular
from veta.territorial.aplicacion.totales_electorales import CasillaConVotos
from veta.territorial.dominio import prioridad as dp
from veta.territorial.dominio.bloques import coaliciones_en_siglas, contendientes, partidos_de_campana
from veta.territorial.dominio.escenarios import Escenario, EscenarioInvalido, evaluar
from veta.territorial.dominio.segmentacion import Referencia, ResultadoReferencia, combinar, segmentar
from veta.territorial.puertos.recalculo import (
    CoberturaLeida,
    EscenarioGuardado,
    FilaEscenario,
    FilaPrioridad,
    FilaSegmento,
    IndicadorDeNecesidad,
    ListasNominales,
    ResultadoTerritorial,
)

HOY = date(2026, 11, 4)
# actores: 1 = partido A, 2 = partido B, 3 = partido C; 10 = coalición de la campaña (A+B); 20 = rivales (C+D)
POR_ACTOR = {1: frozenset({"a"}), 2: frozenset({"b"}), 3: frozenset({"c"}), 4: frozenset({"d"})}
COALICIONES = {10: frozenset({1, 2}), 20: frozenset({3, 4})}


def test_partidos_de_la_campana_incluyen_los_de_su_coalicion() -> None:
    assert partidos_de_campana(10, COALICIONES, POR_ACTOR) == {"a", "b"}
    assert partidos_de_campana(1, COALICIONES, POR_ACTOR) == {"a"}
    assert partidos_de_campana(None, COALICIONES, POR_ACTOR) == frozenset()


def test_coaliciones_en_siglas_sin_vacias() -> None:
    assert coaliciones_en_siglas({**COALICIONES, 30: frozenset({99})}, POR_ACTOR) == (
        frozenset({"a", "b"}),
        frozenset({"c", "d"}),
    )


def test_contendientes_sin_nulos_ni_no_registrados() -> None:
    votos = {"a": Fraction(3), "CAND_IND_1": Fraction(2), "NULOS": Fraction(1), "NOREG": Fraction(1)}
    assert contendientes(votos, {"a", "b"}) == {"a": Fraction(3), "CAND_IND_1": Fraction(2)}


# ------------------------------------------------------------------------------------------- recálculo

VOTOS = {
    # elección 1: la campaña (a+b) gana en 32010; elección 2 no tiene dato en 32017 (incompleto)
    1: {
        ("municipio", "32010"): {"a": 50, "b": 10, "c": 30, "NULOS": 10},
        ("municipio", "32017"): {"a": 20, "c": 40, "d": 30, "NULOS": 10},
        ("seccion", "100"): {"a": 25, "b": 5, "c": 15, "NULOS": 5},
    },
    2: {
        ("municipio", "32010"): {"a": 30, "c": 60, "NULOS": 10},
        ("seccion", "100"): {"a": 15, "c": 30, "NULOS": 5},
    },
}
REFERENCIAS = [(1, Fraction(60)), (2, Fraction(40))]
LISTAS = ListasNominales({"100": 400}, {"32010": 1000, "32017": 500})


def _referencia(votos: dict[str, int]) -> ResultadoReferencia:
    return ResultadoReferencia(
        {k: Fraction(v) for k, v in votos.items()}, Fraction(sum(votos.values())), Fraction(1, 2)
    )


class ParametrosFalso:
    def __init__(self) -> None:
        self.versiones = [(1, configuracion.Parametros())]

    def vigentes(self, campana_id: int) -> tuple[int, configuracion.Parametros] | None:
        return self.versiones[-1]

    def guardar(self, campana_id: int, parametros: configuracion.Parametros, usuario_id: int | None) -> int:
        self.versiones.append((len(self.versiones) + 1, parametros))
        return self.versiones[-1][0]

    def campana(self, campana_id: int) -> configuracion.CampanaParaCalculo:
        return configuracion.CampanaParaCalculo(campana_id, "32", "gubernatura", 10, 7, ())


class RepoFalso:
    def __init__(self) -> None:
        self.guardado: tuple[str, list[FilaSegmento], list[FilaPrioridad]] | None = None
        self.escenarios_guardados: list[EscenarioGuardado] = []
        self.resultados_escenario: dict[int, tuple[list[str], list[FilaEscenario]]] = {}
        self.cobertura_por_municipio = {
            "32010": CoberturaLeida("atendido", frozenset({"salud"}), 3, 20, False, HOY, HOY),
            "32017": CoberturaLeida("ignorado", frozenset(), 3, 20, False, HOY, HOY),
        }

    # RepositorioResultados (solo se usa con `iguales`)
    def elecciones(self) -> list[EleccionLeida]:
        return []

    def casillas_de_eleccion(self, eleccion_id: int) -> list[CasillaConVotos]:
        return []

    def reemplazar_resultados_lectura(self, eleccion_id: int, filas: Sequence[object]) -> int:
        return 0

    def partidos_sin_liga(self) -> frozenset[str]:
        return frozenset()

    def actores_partido(self) -> dict[str, int]:
        return {}

    def ligar(self, ligas: Mapping[str, int]) -> None:
        raise AssertionError("con todo ligado el recálculo no escribe ligas")

    def partidos_por_actor(self) -> dict[int, frozenset[str]]:
        return POR_ACTOR

    def claves_de_partidos(self) -> frozenset[str]:
        return frozenset({"a", "b", "c", "d"})

    def referencias(self, campana_id: int) -> list[tuple[int, Fraction]]:
        return REFERENCIAS

    def resultados_publicados(self, eleccion_id: int) -> list[ResultadoTerritorial]:
        return [
            ResultadoTerritorial(nivel, clave, "32010" if nivel == "seccion" else None, _referencia(v))
            for (nivel, clave), v in VOTOS[eleccion_id].items()
        ]

    def listas_nominales(self, cve_ent: str) -> ListasNominales:
        return LISTAS

    def municipios(self, cve_ent: str) -> list[str]:
        return ["32010", "32017"]

    def indicadores_de_necesidad(self, campana_id: int) -> list[IndicadorDeNecesidad]:
        return [IndicadorDeNecesidad("I-050", "mas_es_peor", "salud")]

    def valores_municipales(self, indicador: str) -> dict[str, Fraction | None]:
        return {"32010": Fraction(10), "32017": Fraction(30)}

    def quejas(self, cve_ent: str, desde: object) -> dict[str, int]:
        return {}

    def cobertura(self, campana_id: int) -> dict[str, CoberturaLeida]:
        return self.cobertura_por_municipio

    def versiones_de_datos(self, campana_id: int, elecciones: Sequence[int]) -> str:
        return f"{list(elecciones)}|v1"

    def clave_guardada(self, campana_id: int) -> str | None:
        return self.guardado[0] if self.guardado else None

    def guardar(
        self,
        campana_id: int,
        parametros_id: int | None,
        clave: str,
        segmentos: Sequence[FilaSegmento],
        prioridades: Sequence[FilaPrioridad],
    ) -> None:
        self.guardado = (clave, list(segmentos), list(prioridades))

    def escenarios(self, campana_id: int) -> list[EscenarioGuardado]:
        return self.escenarios_guardados

    def guardar_resultado_escenario(
        self,
        campana_id: int,
        escenario_id: int,
        parametros_id: int | None,
        rivales: Sequence[str],
        filas: Sequence[FilaEscenario],
    ) -> None:
        self.resultados_escenario[escenario_id] = (list(rivales), list(filas))

    # RepositorioEscenarios
    def existe_eleccion(self, eleccion_id: int) -> bool:
        return eleccion_id in VOTOS

    def existe_nombre(self, campana_id: int, nombre: str) -> bool:
        return any(e.nombre == nombre for e in self.escenarios_guardados)

    def insertar_escenario(
        self,
        campana_id: int,
        escenario: Escenario,
        nombre: str,
        eleccion_id: int,
        supuestos: str,
        usuario_id: int | None,
    ) -> int:
        nuevo = len(self.escenarios_guardados) + 1
        self.escenarios_guardados.append(
            EscenarioGuardado(
                nuevo,
                nombre,
                eleccion_id,
                tuple(sorted(escenario.partidos)),
                dict(escenario.transferencias),
                escenario.reparto,
                supuestos,
            )
        )
        return nuevo


@pytest.fixture
def entorno() -> Iterator[tuple[ParametrosFalso, BitacoraFalsa]]:
    anteriores, repo_anterior = operacion.servicios_actuales(), configuracion.repositorio()
    consulta_anterior = alianzas.consulta_actual()
    parametros, bitacora = ParametrosFalso(), BitacoraFalsa()
    operacion.configurar(outbox=OutboxFalso(), bitacora=bitacora, avisos=AvisosFalsos())
    configuracion.configurar(parametros)
    alianzas.configurar(lambda fecha: sorted((c, a) for c, ints in COALICIONES.items() for a in ints))
    yield parametros, bitacora
    operacion.restaurar(anteriores)
    configuracion.configurar(repo_anterior)
    alianzas.configurar(consulta_anterior)


def _esperado(nivel: str, clave: str, margen: Fraction, lista: int | None) -> str:
    combinado = combinar(
        [
            Referencia(peso, _referencia(VOTOS[e][(nivel, clave)]) if (nivel, clave) in VOTOS[e] else None)
            for e, peso in REFERENCIAS
        ],
        frozenset({"a", "b"}),
        [frozenset({"a", "b"}), frozenset({"c", "d"})],
    )
    assert combinado is not None
    return segmentar(combinado, margen, lista).segmento


def test_recalcula_segmentos_y_prioridad_con_el_dominio(
    entorno: tuple[ParametrosFalso, BitacoraFalsa],
) -> None:
    repo = RepoFalso()
    r = recalcular(1, repo=repo, hoy=HOY)
    assert r is not None and r.recalculado and repo.guardado is not None
    _, segmentos, prioridades = repo.guardado
    margen = Fraction(configuracion.Parametros().margen_disputa)
    obtenidos = {(s.nivel, s.clave): s.segmentacion.segmento for s in segmentos}
    assert obtenidos == {
        ("municipio", "32010"): _esperado("municipio", "32010", margen, 1000),
        ("municipio", "32017"): _esperado("municipio", "32017", margen, 500),
        ("seccion", "100"): _esperado("seccion", "100", margen, 400),
    }
    incompleto = {s.clave: s.segmentacion.combinado.incompleto for s in segmentos if s.nivel == "municipio"}
    assert incompleto == {"32010": False, "32017": True}

    p = configuracion.Parametros()
    pesos = {
        "oportunidad": Fraction(p.peso_oportunidad),
        "peso_electoral": Fraction(p.peso_electoral),
        "necesidad": Fraction(p.peso_necesidad),
        "deficit_atencion": Fraction(p.peso_atencion),
    }
    percentil = dp.percentiles({"32010": Fraction(10), "32017": Fraction(30)}, "mas_es_peor")
    peso = dp.peso_electoral({"32010": 1000, "32017": 500})
    por_municipio = {f.cvegeo: f for f in prioridades}
    for m, cobertura in (("32010", "atendido"), ("32017", "ignorado")):
        componentes = dp.Componentes(
            Fraction(p.valor_segmento[obtenidos[("municipio", m)]]),
            peso[m],
            percentil[m],
            Fraction(p.valor_atencion[cobertura]),
        )
        assert por_municipio[m].componentes == componentes
        assert por_municipio[m].indice == dp.indice(componentes, pesos)
    afinidad = por_municipio["32010"].afinidad
    assert afinidad is not None and (afinidad.temas, afinidad.cubiertos) == (("salud",), ("salud",))
    assert por_municipio["32017"].afinidad is not None and por_municipio["32017"].afinidad.debilidad


def test_la_misma_clave_no_recalcula_y_otra_configuracion_si(
    entorno: tuple[ParametrosFalso, BitacoraFalsa],
) -> None:
    repo = RepoFalso()
    primera = recalcular(1, repo=repo, hoy=HOY)
    otra = recalcular(1, repo=repo, hoy=HOY)
    assert primera is not None and otra is not None and not otra.recalculado
    nueva = configuracion.Parametros(margen_disputa=Decimal("100"))
    entorno[0].guardar(1, nueva, None)
    segunda = recalcular(1, repo=repo, hoy=HOY, parametros_id_evento=2)
    assert segunda is not None and segunda.recalculado and repo.guardado is not None
    assert {s.segmentacion.segmento for s in repo.guardado[1]} == {"disputa"}  # |margen| <= 100 siempre


def test_un_evento_de_una_version_vieja_no_recalcula(entorno: tuple[ParametrosFalso, BitacoraFalsa]) -> None:
    entorno[0].guardar(1, configuracion.Parametros(), None)
    repo = RepoFalso()
    assert recalcular(1, repo=repo, hoy=HOY, parametros_id_evento=1) is None
    assert repo.guardado is None


def test_sin_cobertura_no_hay_indice_y_se_dice_que_falta(
    entorno: tuple[ParametrosFalso, BitacoraFalsa],
) -> None:
    repo = RepoFalso()
    repo.cobertura_por_municipio = {}
    recalcular(1, repo=repo, hoy=HOY)
    assert repo.guardado is not None
    assert {(f.indice, f.componentes.faltantes(), f.afinidad) for f in repo.guardado[2]} == {
        (None, ("deficit_atencion",), None)
    }


def test_guardar_un_escenario_lo_valida_y_lo_evalua(entorno: tuple[ParametrosFalso, BitacoraFalsa]) -> None:
    repo = RepoFalso()
    datos = NuevoEscenario("A con C", 2, ["a", "c"], {"c": Decimal("50")})
    nuevo = guardar_escenario(1, datos, usuario_id=5, repo=repo, hoy=HOY)
    rivales, filas = repo.resultados_escenario[nuevo]
    escenario = Escenario(frozenset({"a", "c"}), {"c": Fraction(50)})
    coaliciones = [frozenset({"a", "b"}), frozenset({"c", "d"})]
    for f in filas:
        votos = contendientes(_referencia(VOTOS[2][(f.nivel, f.clave)]).votos, repo.claves_de_partidos())
        assert f.resultado == evaluar(votos, escenario, coaliciones)
    assert rivales == sorted({f.resultado.primer_rival for f in filas if f.resultado.primer_rival})
    [registro] = entorno[1].entradas
    assert registro.accion == "alta" and registro.objeto_id == nuevo
    assert "no es pronóstico ni encuesta" in repo.escenarios_guardados[0].supuestos


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [
        (NuevoEscenario("x", 2, ["a"], {"a": Decimal("150")}), "0 a 100"),
        (NuevoEscenario("x", 2, ["a", "z"], {}), "no están en el catálogo"),
        (NuevoEscenario("x", 9, ["a"], {}), "No existe la elección"),
        (NuevoEscenario(" ", 2, ["a"], {}), "nombre"),
        (NuevoEscenario("x", 2, ["a"], {"b": Decimal("10")}), "no están en el escenario"),
    ],
)
def test_escenarios_invalidos(
    entorno: tuple[ParametrosFalso, BitacoraFalsa], datos: NuevoEscenario, mensaje: str
) -> None:
    with pytest.raises(EscenarioInvalido, match=mensaje):
        guardar_escenario(1, datos, usuario_id=5, repo=RepoFalso(), hoy=HOY)
