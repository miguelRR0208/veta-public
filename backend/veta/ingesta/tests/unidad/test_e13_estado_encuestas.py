"""E13, sesión 5: las encuestas de «Mi estado» por tabulados del INEGI (ENCIG, ENVIPE y ENOE).

Libros inventados con la misma forma que los del INEGI (ninguna cifra real de apoyo) y, si hay
`VETA_DATOS_PUBLICOS`, los archivos reales con cifras de control leídas de ellos. Pruebas puras (sin base).
"""

import os
import zipfile
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.estado import (
    ProcesadorEncig,
    ProcesadorEncigCorrupcion,
    ProcesadorEnoe,
    ProcesadorEnvipe,
)
from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.estado_encuestas import (
    CONFIANZA,
    ENOE_INDICADORES,
    FRECUENCIA,
    INSTITUCIONES_ENCIG,
    PROBLEMAS_ENCIG,
    SATISFACCION,
    SEGURIDAD,
    SERVICIOS_ENCIG,
    clave_de_tabulado,
    leer_enoe,
    leer_interactivo,
    leer_problemas,
)
from veta.ingesta.dominio.estatales import CLAVE_NACIONAL, ArchivoInvalido
from veta.ingesta.dominio.filtro import filtrar
from veta.ingesta.dominio.reglas import Accion
from veta.ingesta.puertos.plata import Lote

PAIS = "Estados Unidos Mexicanos"
ZAC = "Zacatecas"
DATOS = Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe")) / "inegi"
REAL = pytest.mark.skipif(not DATOS.is_dir(), reason="sin VETA_DATOS_PUBLICOS")


@pytest.fixture(autouse=True)
def _entidad(settings: Any) -> None:
    settings.VETA_ENTIDADES = ["32"]


def _precision(valor: float) -> list[Any]:
    # estimación, CV, error estándar y límites
    return [valor, 1.5, 0.75, round(valor - 2, 2), round(valor + 2, 2)]


def _interactivo(titulo: str, cabecera: list[str], filas: Sequence[Sequence[Any]]) -> list[tuple[Any, ...]]:
    fijas = ["Estimaciones puntuales", "Coeficientes de variación", "Errores estándar", "Límite inferior"]
    encabezado = ["Año", "Entidad federativa", *cabecera, *fijas, "Límite superior"]
    return [
        ("Instituto Nacional de Estadística y Geografía (INEGI)",),
        (titulo,),
        (),
        ("Fecha de consulta: 15/11/2026",),
        ("",),
        ("Porcentaje",),
        tuple(encabezado),
        *[tuple(f) for f in filas],
        (" CV de 30% en adelante",),
        ("Nota 1: sin datos personales",),
    ]


def _libro(ruta: Path, hoja: str, filas: list[tuple[Any, ...]]) -> Path:
    libro = openpyxl.Workbook()
    libro.active.title = hoja
    for fila in filas:
        libro[hoja].append(list(fila))
    libro.save(ruta)
    return ruta


TITULO_CONFIANZA = "Nivel de percepción de confianza de la sociedad en instituciones o diferentes actores."
FILAS_CONFIANZA: list[list[Any]] = [
    ["2025", PAIS, "Familiares", *_precision(84.8)],
    ["2025", ZAC, "Familiares", *_precision(80.25)],
    ["2025", ZAC, "Gobernatura de su estado/ Jefatura de gobierno (CDMX)", *_precision(22.39)],
    ["2023", ZAC, "Gobernatura de su estado/ Jefatura de gobierno (CDMX)", "ND", "ND", "ND", "ND", "ND"],
    ["2025", "Jalisco", "Familiares", *_precision(70.0)],  # otra entidad: no entra
]


def test_el_interactivo_de_confianza_da_cifra_precision_y_pais() -> None:
    tabulado = leer_interactivo(_interactivo(TITULO_CONFIANZA, ["Instituciones"], FILAS_CONFIANZA), "32")
    assert tabulado.clave == CONFIANZA and not tabulado.avisos
    zac = {(d.anio, d.variable): d for d in tabulado.datos["32"]}
    assert set(zac) == {(2025, "conf_familiares"), (2025, "conf_gobernatura")}  # «ND» no es un cero
    gob = zac[(2025, "conf_gobernatura")]
    assert gob.valor == Decimal("22.39")
    assert gob.estimadores == {
        "cv": Decimal("1.5"),
        "error_estandar": Decimal("0.75"),
        "limite_inferior": Decimal("20.39"),
        "limite_superior": Decimal("24.39"),
    }
    assert [d.variable for d in tabulado.datos[CLAVE_NACIONAL]] == ["conf_familiares"]


def test_una_institucion_fuera_del_catalogo_se_avisa_y_no_entra() -> None:
    filas: list[list[Any]] = [*FILAS_CONFIANZA, ["2025", ZAC, "Institución nueva", *_precision(50.0)]]
    tabulado = leer_interactivo(_interactivo(TITULO_CONFIANZA, ["Instituciones"], filas), "32")
    assert any("Institución nueva" in a for a in tabulado.avisos)
    assert len(tabulado.datos["32"]) == 2


def test_las_25_instituciones_y_los_20_servicios_tienen_variable_unica() -> None:
    assert len(INSTITUCIONES_ENCIG) == 25 and len(SERVICIOS_ENCIG) == 20
    variables = [v for v, _ in INSTITUCIONES_ENCIG.values()] + [v for v, _ in SERVICIOS_ENCIG.values()]
    assert len(set(variables)) == 45


def test_el_servicio_con_marca_de_nota_al_pie_se_reconoce_y_na_no_da_fila() -> None:
    titulo = "Nivel de satisfacción general con los servicios públicos básicos y bajo demanda."
    filas = [
        ["2025", ZAC, "Autobús de tránsito rápido\\1", "NA", "NA", "NA", "NA", "NA"],
        ["2025", ZAC, "Agua potable", *_precision(49.8)],
        ["2025", PAIS, "Agua potable", *_precision(51.4)],
    ]
    tabulado = leer_interactivo(_interactivo(titulo, ["Servicios"], filas), "32")
    assert tabulado.clave == SATISFACCION and not tabulado.avisos
    assert [d.variable for d in tabulado.datos["32"]] == ["sat_agua"]


def test_la_frecuencia_de_corrupcion_no_tiene_categoria() -> None:
    titulo = "Percepción sobre la frecuencia de corrupción."
    filas = [
        ["2025", ZAC, *_precision(86.7)],
        ["2013", ZAC, *_precision(80.0)],
        ["2013", PAIS, *_precision(70.0)],
    ]
    tabulado = leer_interactivo(_interactivo(titulo, [], filas), "32")
    assert tabulado.clave == FRECUENCIA
    assert [(d.anio, d.valor) for d in tabulado.datos["32"]] == [
        (2013, Decimal("80.0")),
        (2025, Decimal("86.7")),
    ]


def test_la_percepcion_de_seguridad_solo_guarda_inseguro() -> None:
    titulo = "Percepción de seguridad en su estado por entidad y sexo"
    filas = [
        ["2026", ZAC, "Total", "Seguro", *_precision(15.0)],
        ["2026", ZAC, "Total", "Inseguro", *_precision(83.0)],
        ["2026", ZAC, "Mujeres", "Inseguro", *_precision(85.0)],
    ]
    tabulado = leer_interactivo(_interactivo(titulo, ["Sexo", "Seguridad"], filas), "32")
    assert tabulado.clave == SEGURIDAD
    assert {d.variable: d.valor for d in tabulado.datos["32"]} == {
        "per_inseguro_total": Decimal("83.0"),
        "per_inseguro_mujeres": Decimal("85.0"),
    }


def test_un_tabulado_desconocido_o_sin_columnas_de_precision_se_rechaza() -> None:
    with pytest.raises(ArchivoInvalido, match="no es uno de los tabulados"):
        clave_de_tabulado([("Otro título",)])
    sin_cv = _interactivo(TITULO_CONFIANZA, ["Instituciones"], FILAS_CONFIANZA)
    sin_cv[6] = ("Año", "Entidad federativa", "Instituciones", "Estimaciones puntuales")
    with pytest.raises(ArchivoInvalido, match="coeficientes de variacion"):
        leer_interactivo(sin_cv, "32")


def test_la_misma_cifra_dos_veces_se_rechaza() -> None:
    filas = [FILAS_CONFIANZA[1], FILAS_CONFIANZA[1]]
    with pytest.raises(ArchivoInvalido, match="dos veces"):
        leer_interactivo(_interactivo(TITULO_CONFIANZA, ["Instituciones"], filas), "32")


# --------------------------------------------------------------------------------------------- ENCIG IV


def _cuadro(tipo: str, anio: int, valores: dict[str, dict[str, list[Any]]]) -> list[tuple[Any, ...]]:
    """Un cuadro 4.1 inventado. `valores`: entidad → problema → celdas (una; dos en el de intervalos)."""
    rotulo = {"est": "Población de 18 años y más", "cv": "Coeficientes de variación (%)"}.get(
        tipo, "Intervalos de confianza al 90%"
    )
    filas: list[tuple[Any, ...]] = [
        ("INEGI. ENCIG (inventada)",),
        (),
        (rotulo, None, None, None, "Cuadro 4.1"),
        ("Población de 18 años y más que reside en áreas urbanas de cien mil habitantes o más por",),
        ("problemas más importantes según percepción sobre la existencia de estos",),
        (anio,),
        (),
        ("Entidad federativa", "Población de 18 años y más", None, "Percepción sobre los problemas"),
        (None, None, None, "Absolutos", "Relativos")
        if tipo != "int"
        else (None, None, None, None, "Absolutos", None, None, "Relativos"),
        (),
    ]
    for entidad, problemas in valores.items():
        filas.append((entidad, 1000))
        for problema, celdas in problemas.items():
            if tipo == "int":
                filas.append((problema, None, None, None, 1, 2, None, *celdas))
            else:
                filas.append((problema, None, None, 10, *celdas))
        filas.append(("", ""))
    filas.append(("Nota: precisión",))
    return filas


def _bloque(
    est: float, cv: float, inferior: float, superior: float
) -> dict[str, dict[str, dict[str, list[Any]]]]:
    def problemas(celdas: list[Any]) -> dict[str, list[Any]]:
        return {
            "Inseguridad y delincuencia": celdas,
            "Corrupción": celdas,
            "Ninguno": ["0*" if len(celdas) == 1 else "0.0*"] * len(celdas),
        }

    return {
        "est": {PAIS: problemas([round(est - 10, 2)]), ZAC: problemas([est])},
        "cv": {PAIS: problemas([round(cv / 2, 3)]), ZAC: problemas([cv])},
        "int": {PAIS: problemas([inferior, superior]), ZAC: problemas([inferior, superior])},
    }


def _cuadros(anio: int = 2025) -> dict[str, list[tuple[Any, ...]]]:
    bloque = _bloque(55.8, 3.5, 52.9, 58.7)
    return {tipo: _cuadro(tipo, anio, bloque[tipo]) for tipo in ("est", "cv", "int")}


def test_la_seccion_iv_junta_estimacion_cv_y_limites() -> None:
    c = _cuadros()
    anio, datos, avisos = leer_problemas(c["est"], c["cv"], c["int"], "32")
    assert anio == 2025 and not avisos
    por = {d.variable: d for d in datos["32"]}
    assert set(por) == {"prob_inseguridad", "prob_corrupcion"}  # «Ninguno» no es un problema
    d = por["prob_corrupcion"]
    assert d.valor == Decimal("55.8")
    assert d.estimadores == {
        "error_estandar": None,
        "cv": Decimal("3.5"),
        "limite_inferior": Decimal("52.9"),
        "limite_superior": Decimal("58.7"),
    }
    assert {x.variable: x.valor for x in datos[CLAVE_NACIONAL]}["prob_corrupcion"] == Decimal("45.8")


def test_un_problema_con_otro_nombre_se_avisa_y_los_12_renglones_estan_armonizados() -> None:
    assert len(PROBLEMAS_ENCIG) == 11  # los 12 del cuadro menos «Ninguno»
    c = _cuadros()
    c["est"].insert(-2, ("Problema nuevo", None, None, 1, 2.0))
    _, datos, avisos = leer_problemas(c["est"], None, None, "32")
    assert avisos == ["El problema «problema nuevo» no está en el catálogo: no entra"]
    assert len(datos["32"]) == 2
    assert all(
        not any((d.estimadores or {}).values()) for d in datos["32"]
    )  # sin `cv` ni `int`: sin precisión


def test_los_archivos_de_la_seccion_iv_deben_ser_del_mismo_anio() -> None:
    c = _cuadros()
    otro = _cuadros(2023)
    with pytest.raises(ArchivoInvalido, match="mismo año"):
        leer_problemas(c["est"], otro["cv"], c["int"], "32")


def _zip_iv(
    ruta: Path, cuadros: dict[str, list[tuple[Any, ...]]], solo: tuple[str, ...] = ("est", "cv", "int")
) -> Path:
    with zipfile.ZipFile(ruta, "w") as z:
        for tipo in solo:
            libro = _libro(ruta.parent / f"{tipo}.xlsx", "4.1", cuadros[tipo])
            indice = openpyxl.load_workbook(libro)
            indice.create_sheet("Índice", 0).append(["Índice del libro", "sin encabezado"])
            indice.save(libro)
            z.write(libro, f"IV_corrupcion_encig2025_{tipo}.xlsx")
    return ruta


def test_el_procesador_de_la_seccion_iv_lee_el_zip_de_tres_archivos(tmp_path: Path) -> None:
    lote = ProcesadorEncigCorrupcion().leer(_zip_iv(tmp_path / "iv.zip", _cuadros()))
    assert not lote.incidencias
    assert {f.cvegeo for f in lote.filas} == {CLAVE_NACIONAL, "32"}
    fila = next(f for f in lote.filas if f.cvegeo == "32" and "prob_corrupcion" in f.valores["valores"])
    assert fila.valores["dimensiones"] == {"fecha": "2025-12-31", "inicio": "2025-01-01"}
    assert fila.valores["estimadores"]["prob_corrupcion"]["cv"] == Decimal("3.5")


def test_el_est_solo_pasa_sin_precision_y_con_aviso_que_marca(tmp_path: Path) -> None:
    c = _cuadros()
    lote = ProcesadorEncigCorrupcion().leer(_zip_iv(tmp_path / "iv.zip", c, ("est",)))
    assert len(lote.filas) == 4
    assert not any(
        x for f in lote.filas for e in f.valores["estimadores"].values() for x in (e or {}).values()
    )
    assert [i.regla for i in lote.incidencias] == [reglas.COLUMNA_FALTANTE] * 2
    assert {i.accion for i in lote.incidencias} == {Accion.MARCAR}
    suelto = _libro(tmp_path / "solo.xlsx", "4.1", c["est"])
    assert len(ProcesadorEncigCorrupcion().leer(suelto).filas) == 4


def test_un_zip_sin_el_archivo_est_se_detiene(tmp_path: Path) -> None:
    lote = ProcesadorEncigCorrupcion().leer(_zip_iv(tmp_path / "iv.zip", _cuadros(), ("cv", "int")))
    assert _detenido(lote) and "est" in lote.incidencias[0].detalle


def _detenido(lote: Lote) -> bool:
    return not lote.filas and any(i.accion is Accion.DETENER for i in lote.incidencias)


def test_el_filtro_rt13_deja_pasar_el_zip_de_la_seccion_iv_con_sus_hojas_declaradas(tmp_path: Path) -> None:
    ruta = _zip_iv(tmp_path / "iv.zip", _cuadros())
    lector = LectorEncabezadosArchivo()
    with pytest.raises(Exception, match="encabezado"):  # sin declarar la hoja, el índice detiene el libro
        lector.encabezados(ruta)
    tablas = lector.encabezados(ruta, ("4.1",))
    assert len(tablas) == 3 and all(k.endswith("/4.1") for k in tablas)
    assert not any(filtrar(c, permitido=True, campos_permitidos=None).motivos for c in tablas.values())


# ------------------------------------------------------------------------------------------------ ENOE


def _matriz_enoe(trimestres: list[str]) -> list[tuple[Any, ...]]:
    columnas = [
        (t, area, tipo, sexo)
        for t in trimestres
        for area in ("Nacional", "Zacatecas")
        for tipo in ("Valores absolutos", "Porcentajes")
        for sexo in ("Total", "Hombres", "Mujeres")
    ]
    filas: list[tuple[Any, ...]] = [("INEGI",), ("Tabulados Interactivos",), ("Fecha de consulta",), ()]
    for k in range(4):
        filas.append(("Indicador", *[c[k] for c in columnas]))
    for n, ind in enumerate(ENOE_INDICADORES, start=1):
        valores = [
            (n * 100 + i + (1000 if c[1] == "Zacatecas" else 0)) + (0.5 if c[2] == "Porcentajes" else 0)
            for i, c in enumerate(columnas)
        ]
        filas.append((f"{ind.numero}. {ind.etiqueta.capitalize()}", *valores))
    filas.append(("Estadísticos",))
    return filas


def test_enoe_da_una_fila_por_trimestre_y_nunca_suma() -> None:
    datos, _ = leer_enoe(_matriz_enoe(["2026 1T", "2026 2T"]), "32")
    desoc = [d for d in datos["32"] if d.variable == "desocupacion_total"]
    assert [(d.anio, d.trimestre) for d in desoc] == [(2026, 1), (2026, 2)]
    assert desoc[0].valor != desoc[1].valor  # cada trimestre trae su propia cifra, sin acumular
    assert (desoc[0].inicio.isoformat(), desoc[0].fin.isoformat()) == ("2026-01-01", "2026-03-31")
    assert (desoc[1].inicio.isoformat(), desoc[1].fin.isoformat()) == ("2026-04-01", "2026-06-30")
    # cada variable sale una vez por trimestre
    claves = [(d.trimestre, d.variable) for d in datos["32"]]
    assert len(claves) == len(set(claves))
    assert {d.variable for d in datos["32"]} >= {
        "pea_hombres",
        "sector_agropecuario_mujeres",
        "ingreso_sin_hombres",
    }


def test_enoe_lee_tasas_de_porcentajes_y_cantidades_de_valores_absolutos() -> None:
    datos, _ = leer_enoe(_matriz_enoe(["2026 2T"]), "32")
    por = {d.variable: d.valor for d in datos["32"]}
    assert por["desocupacion_total"] % 1 == Decimal("0.5")  # columna «Porcentajes»
    assert por["pea_hombres"] % 1 == 0  # columna «Valores absolutos»


def test_enoe_con_la_numeracion_cambiada_se_rechaza() -> None:
    filas = _matriz_enoe(["2026 2T"])
    filas[8] = ("10.2. Otra cosa", *filas[8][1:])
    # el renglón 8 es el 1.º indicador (10.2) de la matriz inventada
    with pytest.raises(ArchivoInvalido, match="la numeración cambió"):
        leer_enoe(filas, "32")


def test_el_procesador_enoe_lee_el_libro_y_guarda_el_pais_una_vez(tmp_path: Path) -> None:
    ruta = _libro(tmp_path / "enoe.xlsx", "Página 1", _matriz_enoe(["2026 1T", "2026 2T"]))
    lote = ProcesadorEnoe().leer(ruta)
    assert not lote.incidencias
    assert {f.cvegeo for f in lote.filas} == {CLAVE_NACIONAL, "32"}
    f = next(f for f in lote.filas if f.cvegeo == "32")
    assert set(f.valores["dimensiones"]) == {"inicio", "fecha"} and "estimadores" not in f.valores


def test_el_procesador_interactivo_rechaza_el_tabulado_de_otra_encuesta(tmp_path: Path) -> None:
    ruta = _libro(
        tmp_path / "t.xlsx", "Tabulado", _interactivo(TITULO_CONFIANZA, ["Instituciones"], FILAS_CONFIANZA)
    )
    assert len(ProcesadorEncig().leer(ruta).filas) == 3
    assert _detenido(ProcesadorEnvipe().leer(ruta))


# ----------------------------------------------------------------------------------- archivos reales


def _r(valor: Decimal | None, cifras: int) -> Decimal:
    assert valor is not None
    return round(valor, cifras)


def _valor(lote: Lote, cve: str, variable: str, anio: str) -> tuple[Decimal, dict[str, Decimal | None]]:
    for f in lote.filas:
        if (
            f.cvegeo == cve
            and f.valores["dimensiones"]["fecha"].startswith(anio)
            and variable in f.valores["valores"]
        ):
            return f.valores["valores"][variable], f.valores["estimadores"][variable]
    raise AssertionError(f"sin {cve} {variable} {anio}")


@REAL
def test_encig_real_cifras_de_control() -> None:
    lote = ProcesadorEncig().leer(DATOS / "encig/tabulados/encig_confianza_instituciones.xlsx")
    assert not lote.incidencias
    valor, precision = _valor(lote, "32", "conf_gobernatura", "2025")
    assert round(valor, 2) == Decimal("22.39") and _r(precision["cv"], 3) == Decimal("7.377")
    assert _r(precision["limite_inferior"], 2) == Decimal("19.67")
    assert round(_valor(lote, CLAVE_NACIONAL, "conf_gobernatura", "2025")[0], 2) == Decimal("40.43")
    lote = ProcesadorEncig().leer(DATOS / "encig/tabulados/encig_frecuencia_corrupcion.xlsx")
    assert round(_valor(lote, "32", "frecuencia_corrupcion", "2025")[0], 2) == Decimal("86.69")
    assert round(_valor(lote, CLAVE_NACIONAL, "frecuencia_corrupcion", "2025")[0], 2) == Decimal("84.10")
    lote = ProcesadorEncig().leer(DATOS / "encig/tabulados/encig_satisfaccion_servicios.xlsx")
    assert not lote.incidencias
    assert round(_valor(lote, "32", "sat_agua", "2025")[0], 2) == Decimal("49.84")


@REAL
def test_envipe_real_cifras_de_control() -> None:
    lote = ProcesadorEnvipe().leer(DATOS / "envipe/tabulados/envipe_prevalencia_entidad.xlsx")
    valor, precision = _valor(lote, "32", "prev_total", "2025")
    assert round(valor, 1) == Decimal("15733.2") and _r(precision["cv"], 2) == Decimal("6.19")
    assert round(_valor(lote, CLAVE_NACIONAL, "prev_total", "2025")[0], 1) == Decimal("23472.5")
    lote = ProcesadorEnvipe().leer(DATOS / "envipe/tabulados/envipe_seguridad_estado.xlsx")
    assert round(_valor(lote, "32", "per_inseguro_total", "2026")[0], 2) == Decimal("83.34")


@REAL
@pytest.mark.parametrize(
    ("anio", "corrupcion", "cv", "inferior"),
    [
        (2021, "54.84", "3.534", "51.66"),
        (2023, "45.85", "3.882", "42.92"),
        (2025, "55.80", "3.138", "52.92"),
    ],
)
def test_encig_seccion_iv_real_cifras_de_control(
    tmp_path: Path, anio: int, corrupcion: str, cv: str, inferior: str
) -> None:
    carpeta = DATOS / f"encig/tabulados/{anio}"
    ruta = tmp_path / f"iv{anio}.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        for tipo in ("est", "cv", "int"):
            z.write(
                carpeta / f"IV_corrupcion_encig{anio}_{tipo}.xlsx", f"IV_corrupcion_encig{anio}_{tipo}.xlsx"
            )
    lote = ProcesadorEncigCorrupcion().leer(ruta)
    assert not lote.incidencias and len(lote.filas) == 22  # 11 problemas en la entidad y 11 en el país
    valor, precision = _valor(lote, "32", "prob_corrupcion", str(anio))
    assert round(valor, 2) == Decimal(corrupcion)
    assert _r(precision["cv"], 3) == Decimal(cv) and _r(precision["limite_inferior"], 2) == Decimal(inferior)
    # RT-13: el ZIP real entra por el filtro con la hoja declarada.
    tablas = LectorEncabezadosArchivo().encabezados(ruta, ("4.1",))
    assert not any(filtrar(c, permitido=True, campos_permitidos=None).motivos for c in tablas.values())


@REAL
def test_los_tabulados_interactivos_reales_pasan_el_filtro_rt13() -> None:
    for relativa in (
        "encig/tabulados/encig_confianza_instituciones.xlsx",
        "encig/tabulados/encig_frecuencia_corrupcion.xlsx",
        "encig/tabulados/encig_satisfaccion_servicios.xlsx",
        "envipe/tabulados/envipe_prevalencia_entidad.xlsx",
        "envipe/tabulados/envipe_seguridad_estado.xlsx",
        "enoe/tabulados/enoe_indicadores_estrategicos_zac.xlsx",
    ):
        for columnas in LectorEncabezadosArchivo().encabezados(DATOS / relativa).values():
            assert not filtrar(columnas, permitido=True, campos_permitidos=None).motivos, relativa


@REAL
def test_enoe_real_ultimo_trimestre_y_sin_sumar_trimestres() -> None:
    lote = ProcesadorEnoe().leer(DATOS / "enoe/tabulados/enoe_indicadores_estrategicos_zac.xlsx")
    assert not lote.incidencias
    por = {
        (f.cvegeo, f.valores["dimensiones"]["fecha"], v): x
        for f in lote.filas
        for v, x in f.valores["valores"].items()
    }
    assert por[("32", "2026-06-30", "desocupacion_total")] == Decimal("2.441056")
    assert por[("32", "2026-06-30", "informalidad_total")] == Decimal("61.245204")
    assert por[("32", "2026-03-31", "desocupacion_total")] == Decimal("2.962025")
    assert por[(CLAVE_NACIONAL, "2026-06-30", "desocupacion_total")] == Decimal("2.653521")
    # 10 trimestres (2024-T1 a 2026-T2): una fila por trimestre y variable, nunca acumulada.
    trimestres = {f for (c, f, v) in por if c == "32" and v == "desocupacion_total"}
    assert len(trimestres) == 10
