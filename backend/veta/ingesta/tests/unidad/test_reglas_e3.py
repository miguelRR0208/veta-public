"""Unidad: reglas RT-18 que agrega E3 (registro duplicado y suma de partes contra el total)."""

from veta.ingesta.dominio.reglas import (
    IDENTIFICADOR_REPETIDO,
    REGISTRO_DUPLICADO,
    SUMA_FUERA_TOLERANCIA,
    Accion,
    Alcance,
    regla_registros_duplicados,
    regla_suma_fuera_tolerancia,
    resumir,
)


def test_un_duplicado_detiene_todas_sus_copias_y_no_el_archivo() -> None:
    incidencias = regla_registros_duplicados([(1, "a"), (2, "b"), (3, "a"), (4, "c"), (5, "a")])
    assert [(i.regla, i.fila) for i in incidencias] == [(REGISTRO_DUPLICADO, f) for f in (1, 3, 5)]
    assert all(i.alcance is Alcance.REGISTRO for i in incidencias)
    assert "filas 1, 3, 5" in incidencias[0].detalle
    veredicto = resumir(incidencias)
    assert not veredicto.archivo_detenido
    assert veredicto.filas_detenidas == {1, 3, 5}


def test_sin_duplicados_no_hay_incidencias() -> None:
    assert regla_registros_duplicados([(1, "a"), (2, "b")]) == []


def test_suma_exacta_no_marca() -> None:
    assert regla_suma_fuera_tolerancia(7, "TOTAL_VOTOS", 120, 120) == []


def test_suma_distinta_pasa_con_marca_en_el_total() -> None:
    (incidencia,) = regla_suma_fuera_tolerancia(7, "TOTAL_VOTOS", 118, 120)
    assert (incidencia.regla, incidencia.accion, incidencia.marca) == (
        SUMA_FUERA_TOLERANCIA,
        Accion.MARCAR,
        SUMA_FUERA_TOLERANCIA,
    )
    assert (incidencia.fila, incidencia.columna, incidencia.valor_leido) == (7, "TOTAL_VOTOS", "120")
    assert "diferencia -2" in incidencia.detalle
    assert resumir([incidencia]).marcas == {(7, "TOTAL_VOTOS"): (SUMA_FUERA_TOLERANCIA,)}


def test_tolerancia_configurable() -> None:
    assert regla_suma_fuera_tolerancia(1, "VTOTAL", 118, 120, tolerancia=2) == []


def test_mismo_identificador_con_contenido_distinto_pasa_con_marca() -> None:
    # Fresnillo 2021, sección 194: la Extraordinaria 1 y sus contiguas vienen con el mismo número; votos y
    # lista nominal distintos dicen que son casillas distintas. Solo las copias idénticas se detienen.
    incidencias = regla_registros_duplicados(
        [
            (1, "a", ("x",)),
            (2, "a", ("y",)),
            (3, "b", ("z",)),
            (4, "b", ("z",)),
            (5, "b", ("w",)),
            (6, "c", ("v",)),
        ]
    )
    por_fila = {i.fila: (i.regla, i.accion, i.marca) for i in incidencias}
    assert por_fila == {
        1: (REGISTRO_DUPLICADO, Accion.MARCAR, IDENTIFICADOR_REPETIDO),
        2: (REGISTRO_DUPLICADO, Accion.MARCAR, IDENTIFICADOR_REPETIDO),
        3: (REGISTRO_DUPLICADO, Accion.DETENER, None),
        4: (REGISTRO_DUPLICADO, Accion.DETENER, None),
        5: (REGISTRO_DUPLICADO, Accion.MARCAR, IDENTIFICADOR_REPETIDO),
    }
    assert resumir(incidencias).filas_detenidas == {3, 4}
