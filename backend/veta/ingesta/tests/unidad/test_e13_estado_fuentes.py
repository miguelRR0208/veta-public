"""E13, sesión 4: lectura de las fuentes estatales de «Mi estado» (EFIPEM, ENVE, pobreza e incidencia).
Datos sintéticos con la forma de los archivos reales; con `VETA_DATOS_PUBLICOS`, también los archivos reales
(los esperados se calculan del archivo, no se escriben a mano).
"""

import csv
import io
import os
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from veta.ingesta.dominio.estado_fuentes import (
    CAPITULOS_EGRESO,
    DELITOS_ENVE,
    GRUPOS_INGRESO,
    anio_de_enve,
    leer_efipem,
    leer_enve,
    leer_incidencia,
    leer_pobreza,
)
from veta.ingesta.dominio.estatales import ArchivoInvalido

COLUMNAS_EFIPEM = [
    "ANIO",
    "CVEGEO",
    "CVE_ENT",
    "TEMA",
    "CATEGORIA",
    "DESCRIPCION_CATEGORIA",
    "VALOR",
    "ESTATUS",
]


def _efipem(
    filas: list[tuple[str, str, str, str]], *, ent: str = "32", estatus: str = "Cifras Definitivas"
) -> str:
    salida = io.StringIO()
    w = csv.writer(salida, lineterminator="\n")
    w.writerow(COLUMNAS_EFIPEM)
    for tema, categoria, descripcion, valor in filas:
        w.writerow(["2024", ent, ent, tema, categoria, descripcion, valor, estatus])
    return salida.getvalue()


INGRESOS = [
    ("Ingresos", "Tema", "Total de ingresos", "1000000000"),
    ("Ingresos", "Capítulo", "Impuestos", "100000000"),
    ("Ingresos", "Capítulo", "Contribuciones de Mejoras", "5"),
    ("Ingresos", "Capítulo", "Derechos", "49999995"),
    ("Ingresos", "Capítulo", "Productos", "25000000"),
    ("Ingresos", "Capítulo", "Aprovechamientos", "25000000"),
    ("Ingresos", "Capítulo", "Participaciones federales", "300000000"),
    ("Ingresos", "Capítulo", "Aportaciones federales", "400000000"),
    ("Ingresos", "Capítulo", "Financiamiento", "100000000"),
    ("Ingresos", "Concepto", "Impuesto sobre nóminas", "90000000"),  # un nivel más fino: no se usa
]
EGRESOS = [
    ("Egresos", "Tema", "Total de egresos", "1000000000"),
    ("Egresos", "Capítulo", "Servicios personales", "400000000"),
    ("Egresos", "Capítulo", "Inversión pública", "100000000"),
    ("Egresos", "Capítulo", "Deuda pública", "500000000"),
]


def test_efipem_agrupa_los_ingresos_en_cinco_grupos_en_millones_de_pesos() -> None:
    datos, avisos = leer_efipem(_efipem(INGRESOS + EGRESOS), "32")
    por = {d.variable: d for d in datos}
    assert avisos == []
    assert {d.anio for d in datos} == {2024}
    assert por["ing_total"].valor == Decimal(1000) and por["ing_total"].diferencia_control is None
    assert por["ing_impuestos"].valor == Decimal(100)
    assert por["ing_derechos_productos"].valor == Decimal(
        100
    )  # derechos + productos + aprovechamientos + mejoras
    assert por["ing_participaciones"].valor == Decimal(300)
    assert por["ing_aportaciones"].valor == Decimal(400)
    assert por["ing_financiamiento"].valor == Decimal(100)
    assert por["ing_pct_federal"].valor == Decimal("70.000000")
    assert "ing_otros" not in por
    assert all(d.marca is None for d in datos)


def test_efipem_da_los_egresos_en_porcentaje_del_total() -> None:
    datos, _ = leer_efipem(_efipem(INGRESOS + EGRESOS), "32")
    por = {d.variable: d.valor for d in datos}
    assert por["egr_total"] == Decimal(1000)
    assert por["egr_pct_servicios_personales"] == Decimal("40.000000")
    assert por["egr_pct_inversion_publica"] == Decimal("10.000000")
    assert por["egr_pct_deuda"] == Decimal("50.000000")
    assert "egr_pct_materiales" not in por  # el capítulo no viene: no se inventa un cero


def test_efipem_lo_que_no_cabe_va_a_otros_y_se_avisa_y_la_diferencia_se_conserva() -> None:
    filas = [f for f in INGRESOS if f[2] != "Financiamiento"] + [
        ("Ingresos", "Capítulo", "Disponibilidad inicial", "60000000"),
        *EGRESOS,
        ("Egresos", "Capítulo", "Capítulo nuevo", "1"),
    ]
    datos, avisos = leer_efipem(_efipem(filas, estatus="Cifras Preliminares"), "32")
    por = {d.variable: d for d in datos}
    assert por["ing_otros"].valor == Decimal(60)
    assert "ing_financiamiento" not in por  # sin capítulo ese año: sin dato, no cero
    assert por["ing_total"].diferencia_control == Decimal(40)  # 1000 − 960: pasa con su diferencia
    assert por["egr_pct_otros"].valor == Decimal("0.000000")
    assert len(avisos) == 2 and "disponibilidad inicial" in avisos[0] and "capitulo nuevo" in avisos[1]
    assert {d.marca for d in datos} == {"P"}


@pytest.mark.parametrize(
    ("texto", "mensaje"),
    [
        ("A,B\n1,2\n", "columnas"),
        (_efipem(INGRESOS + EGRESOS, ent="01"), "entidad 32"),
        (_efipem(EGRESOS), "total de ingresos"),
        (_efipem([*INGRESOS, INGRESOS[0], *EGRESOS]), "dos veces"),
        (_efipem([("Ingresos", "Tema", "Total de ingresos", "x"), *EGRESOS]), "no es número"),
    ],
)
def test_efipem_invalida_se_detiene(texto: str, mensaje: str) -> None:
    with pytest.raises(ArchivoInvalido, match=mensaje):
        leer_efipem(texto, "32")


def test_los_catalogos_de_capitulos_estan_sin_acentos_y_en_minusculas() -> None:
    for llave in [*GRUPOS_INGRESO, *CAPITULOS_EGRESO, *DELITOS_ENVE]:
        assert llave == llave.lower() and llave.isascii(), llave


ENVE = "\n".join(
    [
        "Entidad federativa_Tipo de delito,Tasa de prevalencia1",
        "Estados Unidos Mexicanos,2500.5",
        "Robo hormiga,900",
        "Yucatán,1500",
        "Robo hormiga,400",
        "Zacatecas,2683.1853225950399",
        "Robo hormiga,1240.5007738475001",
        "Extorsión,762.5",
        "Robo/asalto de bienes o dinero2,675.6",
        "Robo de mercancía en tránsito,331.8",
        "Fraude3,300.6",
        "Robo total o parcial de vehículo4,256.5",
        "Actos de corrupción,139.5",
        "Delito nuevo,95.4",
        "1 Nota al pie de la tabla.,",
    ]
)


def test_enve_toma_la_entidad_y_sus_ocho_delitos_con_el_anio_de_referencia() -> None:
    datos, avisos = leer_enve(ENVE, 2026, "32")
    por = {d.variable: d.valor for d in datos}
    assert {d.anio for d in datos} == {2025}  # la encuesta mide el año anterior al levantamiento
    assert por["enve_prevalencia"] == Decimal("2683.185323")
    assert por["enve_robo_hormiga"] == Decimal(
        "1240.500774"
    )  # el de Zacatecas, no el nacional ni el de Yucatán
    assert por["enve_robo_asalto"] == Decimal("675.600000")  # sin el número de la nota al pie
    assert por["enve_fraude"] == Decimal("300.600000")
    assert por["enve_robo_vehiculo"] == Decimal("256.500000")
    assert "enve_danos" not in por and "enve_delito_informatico" not in por  # no están ese año: sin dato
    assert avisos == ["ENVE 2026: el delito «Delito nuevo» no está en el catálogo"]
    assert len(datos) == 8


def test_enve_no_lee_mas_alla_de_los_ocho_delitos_de_la_entidad() -> None:
    tabla = ENVE.replace("1 Nota al pie de la tabla.,", "Aguascalientes,999\nExtorsión,111")
    datos, _ = leer_enve(tabla, 2026, "32")
    assert {d.variable: d.valor for d in datos}["enve_extorsion"] == Decimal("762.500000")


def test_enve_invalida_se_detiene_y_el_anio_sale_del_nombre() -> None:
    with pytest.raises(ArchivoInvalido, match=r"1\.4"):
        leer_enve("Entidad,Población\nZacatecas,1\n", 2026, "32")
    with pytest.raises(ArchivoInvalido, match="Zacatecas"):
        leer_enve("Entidad federativa,Tasa de prevalencia1\nYucatán,1\n", 2026, "32")
    assert anio_de_enve("conjunto_de_datos_enve_2022_csv.zip/conjunto_de_datos/x/t1_4.csv") == 2022
    assert (
        anio_de_enve("x.zip/conjunto_de_datos/enve2024_i_nivel_victimizacion_delincuencia/t1_4.csv") == 2024
    )
    with pytest.raises(ArchivoInvalido, match="levantamiento"):
        anio_de_enve("tabla.zip/t1_4.csv")


HOJA = [
    ("INEGI. Pobreza Multidimensional (PM) 2024",),
    ("Indicador", None, None, None, "Población", None, None, None, "Porcentaje", None, None),
    # Tras «Porcentaje» viene otro bloque con los mismos años (carencias promedio): no se mezcla.
    (None, None, None, None, "2022", "2024", None, None, "2022", "2024", None, "2022", "2024"),
    ("Pobreza",),
    (
        "Población en situación de pobreza",
        None,
        None,
        None,
        725.68,
        605.33,
        None,
        None,
        44.2168,
        35.9,
        None,
        2.1,
        1.9,
    ),
    (
        None,
        "Población en situación de pobreza moderada",
        None,
        None,
        641.56,
        546.77,
        None,
        None,
        39.09,
        32.4,
        None,
    ),
    (
        None,
        "Población en situación de pobreza extrema",
        None,
        None,
        84.12,
        58.55,
        None,
        None,
        5.13,
        None,
        None,
    ),
    (
        "Población vulnerable por carencias sociales",
        None,
        None,
        None,
        433.7,
        482.8,
        None,
        None,
        26.4,
        28.6,
        None,
    ),
    (
        "Carencia por acceso a los servicios de salud",
        None,
        None,
        None,
        602.67,
        561.35,
        None,
        None,
        36.72,
        33.78,
        None,
    ),
    ("Nota: ", None, None, "Las estimaciones para 2024…"),
]


def test_pobreza_toma_los_porcentajes_publicados_y_no_las_miles_de_personas() -> None:
    datos = leer_pobreza(HOJA, "32")
    por = {(d.anio, d.variable): d.valor for d in datos}
    assert por[(2022, "pob_pobreza")] == Decimal("44.216800")
    assert por[(2024, "pob_pobreza")] == Decimal("35.900000")
    assert por[(2022, "pob_moderada")] == Decimal("39.090000")
    assert por[(2022, "pob_extrema")] == Decimal("5.130000")
    assert (2024, "pob_extrema") not in por  # celda vacía: sin dato
    assert por[(2024, "car_salud")] == Decimal("33.780000")
    assert len(datos) == 7


def test_pobreza_invalida_se_detiene() -> None:
    with pytest.raises(ArchivoInvalido, match="Porcentaje"):
        leer_pobreza([("Indicador", "Población"), ("Pobreza", 1)], "32")
    with pytest.raises(ArchivoInvalido, match="car_salud"):
        leer_pobreza(HOJA[:8], "32")
    with pytest.raises(ArchivoInvalido, match="dos veces"):
        leer_pobreza([*HOJA, HOJA[4]], "32")
    with pytest.raises(ArchivoInvalido, match="hoja de pobreza"):
        leer_pobreza(HOJA, "99")


MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre"]  # fmt: skip


def _incidencia(anio: int, meses: list[str], ent: str = "32") -> list[dict[str, str]]:
    filas = []
    for mes in meses:
        for tipo, subtipo, valor in [
            ("Homicidio", "Homicidio doloso", 3),
            ("Homicidio", "Homicidio culposo", 5),
            ("Extorsión", "Extorsión", 1),
            ("Robo", "Robo a casa habitación", 10),
            ("Robo", "Robo de vehículo automotor", 20),
            ("Violencia familiar", "Violencia familiar", 7),
            ("Daño a la propiedad", "Daño a la propiedad", 4),
            ("Fraude", "Fraude", 9),
        ]:
            filas.append(
                {
                    "anio": str(anio),
                    "clave_ent": ent,
                    "tipo_delito": tipo,
                    "subtipo_delito": subtipo,
                    "mes": mes,
                    "incidencia_delictiva": str(valor),
                }
            )
    return filas


def test_incidencia_suma_los_doce_meses_y_el_homicidio_es_solo_el_doloso() -> None:
    filas = _incidencia(2024, MESES) + _incidencia(2025, MESES) + _incidencia(2025, MESES, ent="01")
    datos, avisos = leer_incidencia(filas, "32")
    por = {(d.anio, d.variable): d.valor for d in datos}
    assert avisos == []
    assert por[(2025, "carpetas_homicidio_doloso")] == Decimal(36)  # 3 × 12, sin el culposo
    assert por[(2025, "carpetas_robo")] == Decimal(360)  # todas las modalidades del tipo «Robo»
    assert por[(2024, "carpetas_extorsion")] == Decimal(12)
    assert por[(2024, "carpetas_violencia_familiar")] == Decimal(84)
    assert por[(2024, "carpetas_dano_propiedad")] == Decimal(48)
    assert len(datos) == 10  # cinco delitos por año; el fraude no entra


def test_incidencia_un_anio_incompleto_no_se_suma_y_se_avisa() -> None:
    datos, avisos = leer_incidencia(_incidencia(2025, MESES) + _incidencia(2026, MESES[:3]), "32")
    assert {d.anio for d in datos} == {2025}
    assert avisos == ["2026: solo trae 3 meses; no se suma (un acumulado no se compara con años completos)"]


def test_incidencia_invalida_se_detiene() -> None:
    with pytest.raises(ArchivoInvalido, match="entidad 32"):
        leer_incidencia(_incidencia(2025, MESES, ent="01"), "32")
    with pytest.raises(ArchivoInvalido, match="año ilegible"):
        leer_incidencia([{**_incidencia(2025, MESES)[0], "anio": "dos mil"}], "32")
    sin_robo = [f for f in _incidencia(2025, MESES) if f["tipo_delito"] != "Robo"]
    with pytest.raises(ArchivoInvalido, match="carpetas_robo"):
        leer_incidencia(sin_robo, "32")


# ------------------------------------------------------------------------- con los archivos reales

DATOS = Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe"))
ZIP_EFIPEM = DATOS / "inegi/efipem/conjunto_de_datos_efipem_estatal_csv.zip"
ZIPS_ENVE = {a: DATOS / f"inegi/enve/{a}/conjunto_de_datos_enve_{a}_csv.zip" for a in (2022, 2024, 2026)}
XLSX_POBREZA = DATOS / "inegi/pobreza_multidimensional_2024/tabulados/pm_ef_2024.xlsx"
CSV_INCIDENCIA = DATOS / "sesnsp/INM_estatal_dic25.csv"
sin_datos = pytest.mark.skipif(not ZIP_EFIPEM.is_file(), reason="sin VETA_DATOS_PUBLICOS")


@sin_datos
def test_efipem_real_cada_anio_cuadra_con_su_total_y_no_tiene_otros() -> None:
    with zipfile.ZipFile(ZIP_EFIPEM) as z:
        for anio in range(2015, 2026):
            texto = z.read(f"conjunto_de_datos/efipem_estatal_anual_tr_cifra_{anio}.csv").decode("utf-8-sig")
            datos, avisos = leer_efipem(texto, "32")
            por = {d.variable: d for d in datos}
            assert avisos == [], anio
            assert por["ing_total"].diferencia_control is None, anio  # los capítulos suman el total publicado
            grupos = sum(
                d.valor
                for v, d in por.items()
                if v.startswith("ing_") and v not in ("ing_total", "ing_pct_federal")
            )
            assert grupos == por["ing_total"].valor, anio
            porcentajes = sum((d.valor for v, d in por.items() if v.startswith("egr_pct_")), Decimal(0))
            assert abs(porcentajes - 100) < Decimal("0.0001"), anio
            assert [d.marca for d in datos] == [("P" if anio == 2025 else None)] * len(datos), anio
            # El total, de vuelta a pesos, es el del archivo.
            fila = next(
                f for f in csv.DictReader(io.StringIO(texto))
                if f["CVE_ENT"] == "32" and f["TEMA"] == "Ingresos" and f["CATEGORIA"] == "Tema"
            )  # fmt: skip
            assert por["ing_total"].valor * 1_000_000 == Decimal(fila["VALOR"]), anio


@sin_datos
def test_enve_real_ocho_delitos_por_levantamiento_todos_en_el_catalogo() -> None:
    for anio, ruta in ZIPS_ENVE.items():
        with zipfile.ZipFile(ruta) as z:
            miembro = next(n for n in z.namelist() if n.endswith("/t1_4.csv"))
            assert anio_de_enve(f"{ruta.name}/{miembro}") == anio
            crudo = z.read(miembro)
        # Las tablas de la ENVE vienen en cp1252 (no en UTF-8), como otros tabulados del INEGI.
        try:
            texto = crudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = crudo.decode("cp1252")
        datos, avisos = leer_enve(texto, anio, "32")
        assert avisos == [], anio
        assert len(datos) == 9 and {d.anio for d in datos} == {anio - 1}, anio
        prevalencia = next(d.valor for d in datos if d.variable == "enve_prevalencia")
        assert all(d.valor < prevalencia for d in datos if d.variable != "enve_prevalencia"), anio


@pytest.mark.skipif(not XLSX_POBREZA.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_pobreza_real_moderada_mas_extrema_es_la_pobreza_publicada() -> None:
    import openpyxl

    libro = openpyxl.load_workbook(XLSX_POBREZA, read_only=True, data_only=True)
    datos = leer_pobreza(libro["Zac."].iter_rows(values_only=True), "32")
    por = {(d.anio, d.variable): d.valor for d in datos}
    assert sorted({d.anio for d in datos}) == [2016, 2018, 2020, 2022, 2024]
    for anio in (2016, 2018, 2020, 2022, 2024):
        suma = por[(anio, "pob_moderada")] + por[(anio, "pob_extrema")]
        assert abs(suma - por[(anio, "pob_pobreza")]) < Decimal("0.0001"), anio
        assert Decimal(0) < por[(anio, "car_salud")] < Decimal(100)


@pytest.mark.skipif(not CSV_INCIDENCIA.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_incidencia_real_once_anios_completos_y_el_doloso_es_parte_del_homicidio() -> None:
    with CSV_INCIDENCIA.open(encoding="utf-8-sig", newline="") as flujo:
        filas = [f for f in csv.DictReader(flujo) if f["clave_ent"].strip().zfill(2) == "32"]
    datos, avisos = leer_incidencia(filas, "32")
    assert avisos == []
    assert sorted({d.anio for d in datos}) == list(range(2015, 2026))
    assert len(datos) == 55
    for anio in range(2015, 2026):
        del_anio = [f for f in filas if f["anio"] == str(anio)]
        homicidio = sum(int(f["incidencia_delictiva"]) for f in del_anio if f["tipo_delito"] == "Homicidio")
        robo = sum(int(f["incidencia_delictiva"]) for f in del_anio if f["tipo_delito"] == "Robo")
        por = {d.variable: d.valor for d in datos if d.anio == anio}
        assert por["carpetas_robo"] == robo, anio
        assert 0 < por["carpetas_homicidio_doloso"] < homicidio, anio
