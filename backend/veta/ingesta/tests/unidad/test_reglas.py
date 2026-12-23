"""Unidad: primer grupo de reglas RT-18. Cada regla tiene un caso que pasa, uno que se detiene y uno que
pasa con marca (cuando su acción se configura como `marcar`). La regla de datos personales siempre detiene.
"""

import csv
from decimal import Decimal
from pathlib import Path

from veta.ingesta.dominio.filtro import filtrar
from veta.ingesta.dominio.reglas import (
    REGLAS,
    VERSION_REGLAS,
    Accion,
    Alcance,
    Incidencia,
    regla_campos_personales,
    regla_claves_inexistentes,
    regla_columnas_faltantes,
    regla_ficha,
    regla_precision_baja,
    regla_preliminar,
    regla_territorios,
    regla_valor_ilegible,
    regla_valor_imposible,
    resumir,
)
from veta.ingesta.dominio.valores import convertir

DOMINIOS = Path(__file__).resolve().parents[4] / "catalogos" / "dominios.csv"
FICHA = {
    "fuente": "F-01",
    "conjunto": "Prueba",
    "version": "1",
    "licencia": "x",
    "mecanismo": "M-08",
    "fecha_obtencion": "2026-10-30",
}


def _claves_de(catalogo: str) -> set[str]:
    with DOMINIOS.open(encoding="utf-8-sig", newline="") as archivo:
        return {f["clave"] for f in csv.DictReader(archivo) if f["catalogo"] == catalogo}


def test_reglas_acciones_y_alcances_existen_en_los_catalogos() -> None:
    assert set(REGLAS) <= _claves_de("dom_regla_validacion")
    assert {a.value for a in Accion} == _claves_de("dom_accion_validacion")
    assert {a.value for a in Alcance} == _claves_de("dom_alcance_validacion")


def test_hay_version_de_reglas_para_la_idempotencia() -> None:
    assert VERSION_REGLAS.strip()


# --- valor ilegible


def test_valor_ilegible() -> None:
    assert regla_valor_ilegible(3, "POBTOT", "1681468", convertir("1681468")) == []

    (detenida,) = regla_valor_ilegible(3, "POBTOT", "abc", convertir("abc"))
    assert (detenida.regla, detenida.accion, detenida.alcance) == (
        "valor_ilegible",
        Accion.DETENER,
        Alcance.REGISTRO,
    )
    assert (detenida.fila, detenida.columna, detenida.valor_leido) == (3, "POBTOT", "abc")

    (marcada,) = regla_valor_ilegible(3, "POBTOT", "abc", convertir("abc"), accion=Accion.MARCAR)
    assert (marcada.accion, marcada.marca) == (Accion.MARCAR, "cuestionado")


# --- columna faltante


def test_columna_faltante() -> None:
    assert regla_columnas_faltantes(["CVEGEO", "POBTOT"], ["CVEGEO", "POBTOT", "OTRA"]) == []

    (detenida,) = regla_columnas_faltantes(["CVEGEO", "POBTOT"], ["CVEGEO"])
    assert (detenida.regla, detenida.alcance, detenida.columna) == (
        "columna_faltante",
        Alcance.ARCHIVO,
        "POBTOT",
    )

    (avisada,) = regla_columnas_faltantes(["CVEGEO", "POBTOT"], ["CVEGEO"], accion=Accion.AVISAR)
    assert avisada.accion is Accion.AVISAR


# --- clave inexistente


def test_clave_inexistente() -> None:
    catalogo = {"32001", "32002"}
    assert regla_claves_inexistentes([(1, "32001"), (2, "32002")], catalogo) == []

    (detenida,) = regla_claves_inexistentes([(1, "32001"), (2, "32999")], catalogo)
    assert (detenida.regla, detenida.alcance, detenida.fila) == ("clave_inexistente", Alcance.REGISTRO, 2)
    assert detenida.valor_leido == "32999"

    (marcada,) = regla_claves_inexistentes([(2, "32999")], catalogo, accion=Accion.MARCAR)
    assert marcada.marca == "cuestionado"


# --- territorio faltante o duplicado


def test_territorio_completo_pasa() -> None:
    assert regla_territorios([(1, "32001"), (2, "32002")], {"32001", "32002"}) == []


def test_territorio_faltante_detiene_el_archivo() -> None:
    (detenida,) = regla_territorios([(1, "32001")], {"32001", "32002"})
    assert (detenida.regla, detenida.alcance) == ("territorio_faltante_o_duplicado", Alcance.ARCHIVO)
    assert "32002" in detenida.detalle


def test_territorio_duplicado_detiene_el_archivo() -> None:
    (detenida,) = regla_territorios([(1, "32001"), (2, "32002"), (3, "32001")], {"32001", "32002"})
    assert "32001" in detenida.detalle
    assert "duplicad" in detenida.detalle


def test_territorio_faltante_puede_solo_marcarse() -> None:
    (marcada,) = regla_territorios([(1, "32001")], {"32001", "32002"}, accion=Accion.MARCAR)
    assert marcada.accion is Accion.MARCAR


# --- valor imposible


def test_valor_imposible() -> None:
    cero, cien = Decimal(0), Decimal(100)
    assert regla_valor_imposible(1, "PCN_VPH_INTER", Decimal("75.7"), cero, cien) == []
    assert regla_valor_imposible(1, "PCN_VPH_INTER", None, cero, cien) == []

    (detenida,) = regla_valor_imposible(1, "PCN_VPH_INTER", Decimal("130"), cero, cien)
    assert (detenida.regla, detenida.alcance, detenida.umbral) == (
        "valor_imposible",
        Alcance.REGISTRO,
        "0 a 100",
    )

    (marcada,) = regla_valor_imposible(1, "POBTOT", Decimal("-1"), cero, None, accion=Accion.MARCAR)
    assert (marcada.marca, marcada.umbral) == ("cuestionado", "≥ 0")


# --- ficha faltante


def test_ficha() -> None:
    ficha, incidencias = regla_ficha(FICHA)
    assert ficha is not None and incidencias == []

    ficha, incidencias = regla_ficha({k: v for k, v in FICHA.items() if k not in ("licencia", "version")})
    assert ficha is None
    assert [(i.regla, i.alcance, i.columna) for i in incidencias] == [
        ("ficha_faltante", Alcance.ARCHIVO, "version"),
        ("ficha_faltante", Alcance.ARCHIVO, "licencia"),
    ]

    ficha, incidencias = regla_ficha({**FICHA, "mecanismo": "M-99"})
    assert ficha is None
    assert incidencias[0].columna == "mecanismo"

    _, (avisada,) = regla_ficha({**FICHA, "licencia": ""}, accion=Accion.AVISAR)
    assert avisada.accion is Accion.AVISAR


# --- padrón o campo personal: siempre detiene


def test_campos_personales_siempre_detienen() -> None:
    assert regla_campos_personales(filtrar(["CVEGEO"], permitido=True, campos_permitidos=None)) == []

    (detenida,) = regla_campos_personales(filtrar(["CVEGEO", "CURP"], permitido=True, campos_permitidos=None))
    assert (detenida.regla, detenida.accion, detenida.alcance) == (
        "padron_o_campo_personal",
        Accion.DETENER,
        Alcance.ARCHIVO,
    )
    assert detenida.valor_leido is None

    (rechazo,) = regla_campos_personales(filtrar(["CVEGEO"], permitido=False, campos_permitidos=None))
    assert rechazo.regla == "conjunto_no_permitido"


# --- precisión baja


def test_precision_baja() -> None:
    assert regla_precision_baja(1, "PCN_DESP_INSEG", Decimal("29.99")) == []
    assert regla_precision_baja(1, "PCN_DESP_INSEG", None) == []

    (marcada,) = regla_precision_baja(1, "PCN_DESP_INSEG", Decimal("30"))
    assert (marcada.regla, marcada.accion, marcada.alcance) == (
        "precision_baja",
        Accion.MARCAR,
        Alcance.VALOR,
    )
    assert (marcada.marca, marcada.umbral) == ("precision_baja", "30")

    (detenida,) = regla_precision_baja(1, "PCN_DESP_INSEG", Decimal("45"), accion=Accion.DETENER)
    assert detenida.accion is Accion.DETENER


# --- cifra preliminar (E13, sesión 4)


def test_cifra_preliminar_pasa_con_su_marca_en_la_variable() -> None:
    (marcada,) = regla_preliminar(5, "ing_total", "2025: cifra preliminar")
    assert (marcada.regla, marcada.accion, marcada.alcance) == ("preliminar", Accion.MARCAR, Alcance.VALOR)
    assert (marcada.fila, marcada.columna, marcada.marca) == (5, "ing_total", "preliminar")
    assert resumir([marcada]).marcas == {(5, "ing_total"): ("preliminar",)}
    assert "preliminar" in _claves_de("dom_tipo_marca")


# --- veredicto


def _inc(accion: Accion, alcance: Alcance, fila: int | None = None, columna: str | None = None) -> Incidencia:
    return Incidencia(
        regla="valor_ilegible",
        accion=accion,
        alcance=alcance,
        fila=fila,
        columna=columna,
        valor_leido=None,
        detalle="x",
        umbral=None,
        marca="cuestionado" if accion is Accion.MARCAR else None,
    )


def test_sin_incidencias_todo_pasa() -> None:
    v = resumir([])
    assert not v.archivo_detenido
    assert v.filas_detenidas == frozenset()
    assert v.marcas == {}


def test_una_detencion_de_archivo_detiene_todo() -> None:
    assert resumir([_inc(Accion.DETENER, Alcance.ARCHIVO)]).archivo_detenido


def test_las_detenciones_de_registro_o_valor_detienen_su_fila() -> None:
    v = resumir([_inc(Accion.DETENER, Alcance.REGISTRO, fila=4), _inc(Accion.DETENER, Alcance.VALOR, fila=7)])
    assert not v.archivo_detenido
    assert v.filas_detenidas == frozenset({4, 7})


def test_las_marcas_se_juntan_por_fila_y_columna_sin_repetirse() -> None:
    v = resumir(
        [
            _inc(Accion.MARCAR, Alcance.VALOR, fila=2, columna="A"),
            _inc(Accion.MARCAR, Alcance.VALOR, fila=2, columna="A"),
            _inc(Accion.AVISAR, Alcance.ARCHIVO),
        ]
    )
    assert v.marcas == {(2, "A"): ("cuestionado",)}
    assert len(v.avisos) == 1
