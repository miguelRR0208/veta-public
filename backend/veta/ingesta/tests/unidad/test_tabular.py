"""Unidad: procesador tabular genérico, esquema y filas (E6, sesión 3, RF-G-11, RT-18)."""

from decimal import Decimal
from typing import Any

from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.reglas import Accion
from veta.ingesta.dominio.tabular import (
    celdas_de_clave,
    clave_comparable,
    leer_esquema,
    procesar_filas,
    validar_esquema,
    variable_de,
)

ESQUEMA: dict[str, Any] = {
    "procesador": "tabular",
    "clave": {"columna": "CVE_MUN", "nivel": "municipio", "prefijo": "32", "digitos": 3},
    "dimensiones": ["Año"],
    "columnas": [
        {"nombre": "Población total", "tipo": "numero", "min": 0},
        {"nombre": "Porcentaje", "variable": "pct", "min": 0, "max": 100},
        {"nombre": "Nota", "tipo": "texto", "obligatoria": False},
    ],
    "nulos": ["-"],
}
ENCABEZADO = ["CVE_MUN", "Año", "Población total", "Porcentaje", "Nota"]


def _esquema() -> Any:
    esquema, errores = leer_esquema(ESQUEMA)
    assert errores == []
    assert esquema is not None
    return esquema


def test_sin_procesador_tabular_no_hay_esquema_ni_errores() -> None:
    assert leer_esquema(None) == (None, [])
    assert leer_esquema({"columnas": []}) == (None, [])


def test_esquema_valido_y_variables() -> None:
    esquema = _esquema()
    assert [c.variable for c in esquema.columnas] == [
        variable_de("Población total"),
        "pct",
        variable_de("Nota"),
    ]
    assert variable_de("Población total") == "poblacion_total"
    assert variable_de("2024") == "v_2024"
    assert esquema.columnas_leidas == ("CVE_MUN", "Año", "Población total", "Porcentaje", "Nota")


def test_esquema_con_errores() -> None:
    malos: list[dict[str, Any]] = [
        {**ESQUEMA, "clave": {"columna": "X", "nivel": "seccion"}},
        {**ESQUEMA, "clave": {"columna": "X", "nivel": "municipio", "prefijo": "32", "columna_entidad": "E"}},
        {**ESQUEMA, "columnas": []},
        {**ESQUEMA, "columnas": [{"nombre": "A", "tipo": "fecha"}]},
        {**ESQUEMA, "columnas": [{"nombre": "A", "min": 5, "max": 1}]},
        {**ESQUEMA, "columnas": [{"nombre": "A"}, {"nombre": "a"}]},
        {**ESQUEMA, "columnas": [{"nombre": "A", "variable": "Mal Nombre"}]},
        {**ESQUEMA, "nulos": "N/D"},
    ]
    for esquema in malos:
        assert validar_esquema(esquema), esquema


def test_filas_validas_otras_entidades_y_sin_clave() -> None:
    filas = [
        (2, ["10", "2025", "1,234,567", "45.6%", "ok"]),
        (3, ["10", "2024", "1 200", "-", ""]),
        (4, ["", "", "Total", "", ""]),  # totales: sin clave, se omiten y se cuentan
        (5, ["", "", "", "", ""]),  # vacía: no cuenta
    ]
    resultado = procesar_filas(_esquema(), ENCABEZADO, filas, ["32"])
    assert resultado.incidencias == []
    assert resultado.omitidas_sin_clave == 1
    assert resultado.leidas == 3
    assert [f.cvegeo for f in resultado.filas] == ["32010", "32010"]
    primera = resultado.filas[0]
    assert primera.valores["poblacion_total"] == Decimal("1234567")
    assert primera.valores["pct"] == Decimal("45.6")
    assert resultado.filas[1].valores["pct"] is None
    assert clave_comparable(primera, "pct") == ("32010", "pct|Año=2025")


def test_otra_entidad_se_descarta_sin_incidencia() -> None:
    esquema, _ = leer_esquema({**ESQUEMA, "clave": {"columna": "CVE", "nivel": "municipio"}})
    assert esquema is not None
    encabezado = ["CVE", "Año", "Población total", "Porcentaje"]
    resultado = procesar_filas(esquema, encabezado, [(2, ["14025", "2025", "5", "1"])], ["32"])
    assert resultado.filas == [] and resultado.incidencias == [] and resultado.leidas == 0


def test_clave_ilegible_valor_ilegible_imposible_y_duplicado() -> None:
    filas = [
        (2, ["1x", "2025", "1", "1", ""]),
        (3, ["11", "2025", "1,234.5.6", "1", ""]),
        (4, ["12", "2025", "1", "150", ""]),
        (5, ["13", "2025", "1", "1", ""]),
        (6, ["13.0", "2025", "1", "1", ""]),  # Excel guarda 13 como 13.0: la misma clave
    ]
    resultado = procesar_filas(_esquema(), ENCABEZADO, filas, ["32"])
    por_regla = {(i.regla, i.fila) for i in resultado.incidencias}
    assert (reglas.CLAVE_INEXISTENTE, 2) in por_regla
    assert (reglas.VALOR_ILEGIBLE, 3) in por_regla
    assert (reglas.VALOR_IMPOSIBLE, 4) in por_regla
    assert {(reglas.REGISTRO_DUPLICADO, 5), (reglas.REGISTRO_DUPLICADO, 6)} <= por_regla
    assert all(i.accion is Accion.DETENER for i in resultado.incidencias)
    assert set(resultado.originales) == {2, 3, 4, 5, 6}
    assert [f.fila_origen for f in resultado.filas if f.cvegeo is None] == [2]  # viaja a la cuarentena


def test_columna_obligatoria_faltante_detiene_el_archivo() -> None:
    resultado = procesar_filas(_esquema(), ["CVE_MUN", "Año", "Porcentaje"], [], ["32"])
    assert [(i.regla, i.columna) for i in resultado.incidencias] == [
        (reglas.COLUMNA_FALTANTE, "Población total")
    ]
    assert reglas.resumir(resultado.incidencias).archivo_detenido


def test_clave_con_columna_de_entidad() -> None:
    esquema, _ = leer_esquema(
        {
            **ESQUEMA,
            "dimensiones": [],
            "clave": {"columna": "MUN", "columna_entidad": "ENT", "nivel": "municipio", "digitos": 3},
        }
    )
    assert esquema is not None
    encabezado = ["ENT", "MUN", "Población total", "Porcentaje"]
    resultado = procesar_filas(
        esquema, encabezado, [(2, ["32", "56", "10", "1"]), (3, ["1", "1", "10", "1"])], ["32"]
    )
    assert [f.cvegeo for f in resultado.filas] == ["32056"]


def test_fila_entidad_lee_el_total_del_estado_en_un_archivo_municipal() -> None:
    """C-28: el extracto del SIAP trae los 58 municipios y una fila «000» con el total del estado."""
    esquema, errores = leer_esquema(
        {
            **ESQUEMA,
            "clave": {
                "columna": "CVE_MUN",
                "nivel": "municipio",
                "prefijo": "32",
                "digitos": 3,
                "fila_entidad": "000",
            },
        }
    )
    assert errores == []
    assert esquema is not None
    filas = [(2, ["010", "2025", "10", "5", ""]), (3, ["000", "2025", "580", "6", ""])]
    resultado = procesar_filas(esquema, ENCABEZADO, filas, ["32"])
    assert [f.cvegeo for f in resultado.filas] == ["32010", "32"]
    assert resultado.incidencias == []
    # Excel deja «000» como «0»: también es el estado.
    otra = procesar_filas(esquema, ENCABEZADO, [(2, ["0", "2025", "1", "1", ""])], ["32"])
    assert [f.cvegeo for f in otra.filas] == ["32"]
    assert celdas_de_clave(esquema, "32") == {"CVE_MUN": "000"}
    assert celdas_de_clave(esquema, "32010") == {"CVE_MUN": "010"}


def test_fila_entidad_mal_configurada_se_rechaza() -> None:
    for clave in (
        {"columna": "X", "nivel": "municipio", "prefijo": "32", "fila_entidad": 0},
        {"columna": "X", "nivel": "entidad", "prefijo": "32", "fila_entidad": "000"},
        {"columna": "X", "nivel": "municipio", "fila_entidad": "000"},
        {"columna": "X", "nivel": "municipio", "prefijo": "3", "fila_entidad": "000"},
    ):
        assert validar_esquema({**ESQUEMA, "clave": clave}), clave
