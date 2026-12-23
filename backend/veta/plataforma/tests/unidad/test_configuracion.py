"""Unidad: parámetros de cálculo por campaña (RF-G-05, ADR-017, ADR-024) y sus casos de uso.

Los valores esperados salen de los propios datos de prueba (criterio de E4): los pesos por defecto se
comprueban contra la suma que exige la regla, no contra números escritos a mano.
"""

from collections.abc import Iterator
from dataclasses import fields
from decimal import Decimal

import pytest

from veta.plataforma.aplicacion import configuracion, operacion
from veta.plataforma.dominio.configuracion import (
    COBERTURAS,
    COLOR_POR_OMISION,
    CONTRASTE_MINIMO,
    PESOS,
    SEGMENTOS,
    Parametros,
    ParametrosInvalidos,
    contraste_con_blanco,
    desde_valores,
)
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso


class RepoFalso:
    def __init__(self) -> None:
        self.filas: list[tuple[int, int, Parametros]] = []

    def vigentes(self, campana_id: int) -> tuple[int, Parametros] | None:
        propias = [(i, p) for i, c, p in self.filas if c == campana_id]
        return max(propias, key=lambda x: x[0]) if propias else None

    def guardar(self, campana_id: int, parametros: Parametros, usuario_id: int | None) -> int:
        nuevo = len(self.filas) + 1
        self.filas.append((nuevo, campana_id, parametros))
        return nuevo

    def campana(self, campana_id: int) -> None:
        return None


@pytest.fixture
def servicios() -> Iterator[tuple[OutboxFalso, BitacoraFalsa]]:
    anteriores = operacion.servicios_actuales()
    outbox, bitacora = OutboxFalso(), BitacoraFalsa()
    operacion.configurar(outbox=outbox, bitacora=bitacora, avisos=AvisosFalsos())
    yield outbox, bitacora
    operacion.restaurar(anteriores)


# --- Dominio


def test_los_valores_por_defecto_son_validos_y_los_pesos_suman_100() -> None:
    p = Parametros()
    assert sum(getattr(p, peso) for peso in PESOS) == 100
    assert set(p.valor_segmento) == set(SEGMENTOS)
    assert set(p.valor_atencion) == set(COBERTURAS)
    assert p.color == COLOR_POR_OMISION


@pytest.mark.parametrize("peso", PESOS)
def test_pesos_que_no_suman_100_se_rechazan(peso: str) -> None:
    base = Parametros()
    with pytest.raises(ParametrosInvalidos, match="sumar 100"):
        desde_valores(base, {peso: getattr(base, peso) + 1})


def test_mover_un_punto_de_un_peso_a_otro_es_valido() -> None:
    base = Parametros()
    nuevo = desde_valores(
        base, {"peso_oportunidad": base.peso_oportunidad - 1, "peso_atencion": base.peso_atencion + 1}
    )
    assert sum(getattr(nuevo, p) for p in PESOS) == 100


def test_peso_negativo_se_rechaza() -> None:
    base = Parametros()
    with pytest.raises(ParametrosInvalidos, match="negativo"):
        desde_valores(
            base, {"peso_atencion": -1, "peso_oportunidad": base.peso_oportunidad + base.peso_atencion + 1}
        )


@pytest.mark.parametrize(
    "cambios",
    [
        {"margen_disputa": -1},
        {"margen_disputa": 101},
        {"valor_segmento": {"base": 1}},
        {"valor_segmento": {s: 2 for s in SEGMENTOS}},
        {"valor_atencion": {c: -1 for c in COBERTURAS}},
        {"reparto_combinaciones": "mitades"},
        {"ventana_atencion_dias": 0},
        {"temas_afinidad": 0},
        {"umbral_debilidad": 3},
        {"lugares_extremos": 0},
        {"percentil_cambio": 100},
        {"color_marca": "rojo"},
        {"color_marca": "#FFFFFF"},
        {"campo_que_no_existe": 1},
        {"margen_disputa": "cinco"},
    ],
)
def test_valores_fuera_de_regla_se_rechazan(cambios: dict[str, object]) -> None:
    with pytest.raises(ParametrosInvalidos):
        desde_valores(Parametros(), cambios)


def test_contraste_del_color_por_omision_cumple_y_el_blanco_no() -> None:
    assert contraste_con_blanco(COLOR_POR_OMISION) >= CONTRASTE_MINIMO
    assert contraste_con_blanco("#FFFFFF") == pytest.approx(1.0)
    assert contraste_con_blanco("#000000") == pytest.approx(21.0)


def test_color_vacio_es_el_de_veta_y_se_normaliza_a_mayusculas() -> None:
    assert desde_valores(Parametros(), {"color_marca": ""}).color_marca is None
    assert desde_valores(Parametros(), {"color_marca": "#0a3d62"}).color_marca == "#0A3D62"


def test_diferencias_solo_lista_lo_que_cambia() -> None:
    base = Parametros()
    nuevo = desde_valores(base, {"margen_disputa": base.margen_disputa + 1})
    cambios = base.diferencias(nuevo)
    assert list(cambios) == ["margen_disputa"]
    assert Decimal(cambios["margen_disputa"]["despues"]) == base.margen_disputa + 1


def test_como_dict_escribe_los_enteros_sin_notacion_cientifica() -> None:
    base = Parametros()
    nuevo = desde_valores(base, {"margen_disputa": Decimal("10"), "percentil_cambio": Decimal("40.00")})
    datos = nuevo.como_dict()
    assert (datos["margen_disputa"], datos["percentil_cambio"]) == ("10", "40")
    cambios = base.diferencias(nuevo)
    assert "E" not in str(cambios)


def test_como_dict_cubre_todos_los_campos() -> None:
    assert set(Parametros().como_dict()) == {f.name for f in fields(Parametros)}


# --- Casos de uso


def test_sin_configuracion_se_usan_los_valores_por_defecto() -> None:
    version = configuracion.vigentes(1, repo=RepoFalso())
    assert version.id is None
    assert version.parametros == Parametros()


def test_cambiar_crea_version_nueva_con_bitacora_y_evento(
    servicios: tuple[OutboxFalso, BitacoraFalsa],
) -> None:
    outbox, bitacora = servicios
    repo = RepoFalso()
    margen = Parametros().margen_disputa + 2
    nuevo = configuracion.cambiar_parametros(7, {"margen_disputa": margen}, usuario_id=3, repo=repo)
    assert nuevo is not None
    assert configuracion.vigentes(7, repo=repo).parametros.margen_disputa == margen
    [entrada] = bitacora.entradas
    assert (entrada.accion, entrada.objeto_tipo, entrada.objeto_id, entrada.campana_id) == (
        "cambio",
        "campana.parametros",
        nuevo,
        7,
    )
    assert entrada.detalle is not None and "margen_disputa" in entrada.detalle["cambios"]
    [evento] = outbox.eventos
    assert evento.nombre == configuracion.EVENTO_CONFIGURACION
    assert evento.carga == {"campana_id": 7, "parametros_id": nuevo, "motivo": "parametros"}


def test_cambiar_sin_diferencias_no_crea_version(servicios: tuple[OutboxFalso, BitacoraFalsa]) -> None:
    repo = RepoFalso()
    margen = Parametros().margen_disputa + 1
    configuracion.cambiar_parametros(1, {"margen_disputa": margen}, usuario_id=None, repo=repo)
    assert configuracion.cambiar_parametros(1, {"margen_disputa": margen}, usuario_id=None, repo=repo) is None
    assert len(repo.filas) == 1
    assert len(servicios[0].eventos) == 1


def test_la_primera_vez_guarda_aunque_sean_los_valores_por_defecto(
    servicios: tuple[OutboxFalso, BitacoraFalsa],
) -> None:
    repo = RepoFalso()
    assert configuracion.cambiar_parametros(1, {}, usuario_id=None, repo=repo) is not None


def test_un_cambio_invalido_no_guarda_nada(servicios: tuple[OutboxFalso, BitacoraFalsa]) -> None:
    repo = RepoFalso()
    with pytest.raises(ParametrosInvalidos):
        configuracion.cambiar_parametros(1, {"peso_necesidad": 0}, usuario_id=None, repo=repo)
    assert repo.filas == [] and servicios[0].eventos == [] and servicios[1].entradas == []


def test_nueva_version_copia_los_valores_y_cambia_la_version(
    servicios: tuple[OutboxFalso, BitacoraFalsa],
) -> None:
    repo = RepoFalso()
    primera = configuracion.cambiar_parametros(1, {"temas_afinidad": 4}, usuario_id=None, repo=repo)
    segunda = configuracion.nueva_version(1, motivo="elecciones_referencia", usuario_id=None, repo=repo)
    assert segunda != primera
    assert configuracion.vigentes(1, repo=repo).parametros.temas_afinidad == 4
    assert servicios[0].eventos[-1].carga["motivo"] == "elecciones_referencia"


def test_las_versiones_de_una_campana_no_tocan_las_de_otra(
    servicios: tuple[OutboxFalso, BitacoraFalsa],
) -> None:
    repo = RepoFalso()
    configuracion.cambiar_parametros(1, {"margen_disputa": 9}, usuario_id=None, repo=repo)
    assert configuracion.vigentes(2, repo=repo).parametros == Parametros()
