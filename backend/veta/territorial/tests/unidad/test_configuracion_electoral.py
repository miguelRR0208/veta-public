"""Unidad: elecciones de referencia, indicadores de necesidad y configuración por omisión (RF-G-05, ADR-024,
ADR-027; decisiones A, K y L del 4 nov). Los pesos esperados salen de las filas de prueba.
"""

from collections.abc import Iterator, Mapping, Sequence
from decimal import Decimal

import pytest

from veta.plataforma.aplicacion import configuracion, operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso
from veta.territorial.aplicacion.configuracion_electoral import (
    ConfiguracionInvalida,
    aplicar_por_omision,
    guardar_indicadores_necesidad,
    guardar_referencias,
)
from veta.territorial.dominio.configuracion_electoral import FilaOmision, leer_omision, separar_cargo_anio

ELECCIONES = {10: ("gubernatura", 2021), 20: ("diputacion_local", 2024), 30: ("ayuntamiento", 2024)}
SENTIDOS = {1: "mas_es_peor", 2: "mas_es_mejor", 3: "neutro"}
CLAVES = {"I-A": 1, "I-B": 2, "I-N": 3}


class RepoFalso:
    def __init__(self) -> None:
        self.refs: dict[int, dict[int, Decimal]] = {}
        self.necesidad: dict[int, list[int]] = {}

    def referencias(self, campana_id: int) -> dict[int, Decimal]:
        return dict(self.refs.get(campana_id, {}))

    def reemplazar_referencias(
        self, campana_id: int, pesos: Mapping[int, Decimal], usuario_id: int | None
    ) -> None:
        self.refs[campana_id] = dict(pesos)

    def indicadores_necesidad(self, campana_id: int) -> list[int]:
        return list(self.necesidad.get(campana_id, []))

    def reemplazar_indicadores_necesidad(
        self, campana_id: int, ids: Sequence[int], usuario_id: int | None
    ) -> None:
        self.necesidad[campana_id] = list(ids)

    def elecciones(self, ids: Sequence[int]) -> dict[int, str]:
        return {i: f"{ELECCIONES[i][0]} {ELECCIONES[i][1]}" for i in ids if i in ELECCIONES}

    def eleccion_por_cargo_y_anio(self, cve_ent: str, cargo: str, anio: int) -> int | None:
        return next((i for i, e in ELECCIONES.items() if e == (cargo, anio)), None)

    def sentidos(self, ids: Sequence[int]) -> dict[int, str]:
        return {i: SENTIDOS[i] for i in ids if i in SENTIDOS}

    def indicador_por_clave(self, clave: str) -> int | None:
        return CLAVES.get(clave)


class ParametrosFalso:
    def __init__(self) -> None:
        self.versiones: list[int] = []

    def vigentes(self, campana_id: int) -> tuple[int, configuracion.Parametros] | None:
        return (self.versiones[-1], configuracion.Parametros()) if self.versiones else None

    def guardar(self, campana_id: int, parametros: configuracion.Parametros, usuario_id: int | None) -> int:
        self.versiones.append(len(self.versiones) + 1)
        return self.versiones[-1]

    def campana(self, campana_id: int) -> None:
        return None


@pytest.fixture
def entorno() -> Iterator[tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso]]:
    anteriores, repo_anterior = operacion.servicios_actuales(), configuracion.repositorio()
    outbox, bitacora, parametros = OutboxFalso(), BitacoraFalsa(), ParametrosFalso()
    operacion.configurar(outbox=outbox, bitacora=bitacora, avisos=AvisosFalsos())
    configuracion.configurar(parametros)
    yield outbox, bitacora, parametros
    operacion.restaurar(anteriores)
    configuracion.configurar(repo_anterior)


def _pesos(*valores: int) -> dict[int, Decimal]:
    return {e: Decimal(v) for e, v in zip(ELECCIONES, valores, strict=False)}


def test_referencias_que_suman_100_crean_version_y_evento(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    repo = RepoFalso()
    pesos = _pesos(60, 40)
    version = guardar_referencias(1, pesos, usuario_id=5, repo=repo)
    assert version == entorno[2].versiones[-1]
    assert repo.referencias(1) == pesos
    [evento] = entorno[0].eventos
    assert (
        evento.nombre == configuracion.EVENTO_CONFIGURACION
        and evento.carga["motivo"] == "elecciones_referencia"
    )
    assert entorno[1].entradas[0].objeto_tipo == "campana.parametros"


@pytest.mark.parametrize(
    "pesos", [{}, {10: Decimal(60), 20: Decimal(30)}, {10: Decimal(100), 20: Decimal(0)}]
)
def test_referencias_invalidas_no_guardan(
    pesos: dict[int, Decimal], entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso]
) -> None:
    repo = RepoFalso()
    with pytest.raises(ConfiguracionInvalida):
        guardar_referencias(1, pesos, usuario_id=None, repo=repo)
    assert repo.refs == {} and entorno[0].eventos == []


def test_una_eleccion_que_no_existe_se_rechaza(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    with pytest.raises(ConfiguracionInvalida, match="no existen"):
        guardar_referencias(1, {99: Decimal(100)}, usuario_id=None, repo=RepoFalso())


def test_guardar_lo_mismo_no_crea_version(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    repo = RepoFalso()
    guardar_referencias(1, _pesos(60, 40), usuario_id=None, repo=repo)
    assert guardar_referencias(1, _pesos(60, 40), usuario_id=None, repo=repo) is None
    assert len(entorno[0].eventos) == 1


def test_indicadores_de_necesidad_solo_con_sentido(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    repo = RepoFalso()
    con_sentido = [i for i, s in SENTIDOS.items() if s != "neutro"]
    assert guardar_indicadores_necesidad(1, con_sentido, usuario_id=None, repo=repo) is not None
    assert repo.indicadores_necesidad(1) == sorted(con_sentido)
    neutro = next(i for i, s in SENTIDOS.items() if s == "neutro")
    with pytest.raises(ConfiguracionInvalida, match="sin sentido"):
        guardar_indicadores_necesidad(1, [neutro], usuario_id=None, repo=repo)
    with pytest.raises(ConfiguracionInvalida):
        guardar_indicadores_necesidad(1, [], usuario_id=None, repo=repo)
    with pytest.raises(ConfiguracionInvalida, match="no existen"):
        guardar_indicadores_necesidad(1, [999], usuario_id=None, repo=repo)


def test_por_omision_llena_lo_que_falta_en_una_sola_version(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    filas = leer_omision(
        [
            {"tipo": "referencia", "clave": "gubernatura:2021", "peso": "60"},
            {"tipo": "referencia", "clave": "diputacion_local:2024", "peso": "40"},
            {"tipo": "necesidad", "clave": "I-A", "peso": ""},
            {"tipo": "necesidad", "clave": "I-B", "peso": ""},
        ]
    )
    repo = RepoFalso()
    r = aplicar_por_omision(1, "32", filas, usuario_id=None, repo=repo)
    esperadas = {
        repo.eleccion_por_cargo_y_anio("32", *separar_cargo_anio(f.clave)): f.peso
        for f in filas
        if f.tipo == "referencia"
    }
    assert r.referencias == esperadas == repo.referencias(1)
    assert r.indicadores == sorted(CLAVES[f.clave] for f in filas if f.tipo == "necesidad")
    assert r.avisos == [] and len(entorno[0].eventos) == 1


def test_por_omision_avisa_lo_que_no_esta_cargado_y_no_inventa_pesos(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    filas = [
        FilaOmision("referencia", "gubernatura:2021", Decimal(60)),
        FilaOmision("referencia", "gubernatura:1999", Decimal(40)),
        FilaOmision("necesidad", "I-NO", None),
    ]
    repo = RepoFalso()
    r = aplicar_por_omision(1, "32", filas, usuario_id=None, repo=repo)
    # Con una sola elección cargada los pesos suman 60: no se reparte ni se completa, se avisa.
    assert r.referencias == {} and repo.referencias(1) == {}
    assert any("1999" in a for a in r.avisos) and any("sumar 100" in a for a in r.avisos)
    assert any("I-NO" in a for a in r.avisos)
    assert r.version is None and entorno[0].eventos == []


def test_por_omision_no_toca_lo_ya_configurado(
    entorno: tuple[OutboxFalso, BitacoraFalsa, ParametrosFalso],
) -> None:
    repo = RepoFalso()
    propias = _pesos(100)
    repo.refs[1] = propias
    r = aplicar_por_omision(
        1,
        "32",
        [FilaOmision("referencia", "diputacion_local:2024", Decimal(100))],
        usuario_id=None,
        repo=repo,
    )
    assert repo.referencias(1) == propias and r.version is None


def test_la_lista_por_omision_rechaza_filas_mal_formadas() -> None:
    with pytest.raises(ConfiguracionInvalida):
        leer_omision([{"tipo": "otra", "clave": "x", "peso": ""}])
    with pytest.raises(ConfiguracionInvalida):
        leer_omision([{"tipo": "referencia", "clave": "gubernatura", "peso": "60"}])
