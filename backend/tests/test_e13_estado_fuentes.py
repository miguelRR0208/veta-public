"""E13, sesión 4: las fuentes estatales de «Mi estado» llegan de bronce a oro y a la pantalla (ingesta y
territorial). Archivos sintéticos con la forma de los reales; ninguna cifra es real.

También el filtro RT-13 acotado: un conjunto que declara sus tablas (`configuracion.tablas`) entra aunque el
archivo traiga otras que el filtro no puede leer o rechazaría, y sigue sin entrar si la tabla declarada trae
una columna personal.
"""

import csv
import io
import os
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from django.core.management import call_command
from django.db import connection, transaction
from django.test import Client

from herramientas.extractos_estado import generar
from veta.compartido.eventos import EventoDominio
from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.conjuntos.estado import (
    CONJUNTO_CENTROS,
    CONJUNTO_CLUES,
    CONJUNTO_EFIPEM,
    CONJUNTO_ENVE,
    CONJUNTO_INCIDENCIA,
    CONJUNTO_POBREZA,
)
from veta.ingesta.adaptadores.conjuntos.estatales import CONJUNTO_IMSS
from veta.ingesta.adaptadores.orm.bronce import Conjunto
from veta.ingesta.adaptadores.orm.plata import MarcaCalidad
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.registrar_version import ResultadoRegistro, registrar_version
from veta.ingesta.puertos.bronce import FormatoNoAdmitido
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.adaptadores.tareas.consolidacion import al_validar_plata

pytestmark = pytest.mark.django_db(transaction=True)

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre",
         "Noviembre", "Diciembre"]  # fmt: skip


@pytest.fixture
def base(catalogos: None, settings: Any, tmp_path: Path) -> Path:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    return tmp_path


def _registrar(archivo: Path, conjunto: tuple[str, str], corte: str, bronce: Path) -> ResultadoRegistro:
    ficha = {
        "fuente": conjunto[0],
        "conjunto": conjunto[1],
        "version": "1",
        "licencia": "Términos de la fuente",
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-11-15",
        "fecha_corte": corte,
    }
    return registrar_version(
        archivo, ficha, obtenido_por="sistema", repo=RepositorioBronceOrm(), almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(), transaccion=transaction.atomic,
    )  # fmt: skip


def _cargar(archivo: Path, conjunto: tuple[str, str], corte: str, bronce: Path) -> int:
    r = _registrar(archivo, conjunto, corte, bronce)
    assert r.version_id is not None, [i.detalle for i in r.incidencias]
    assert procesar(r.version_id).estado == "completa"
    carga = {"version_id": r.version_id, "estado": "completa"}
    al_validar_plata(EventoDominio("plata.conjunto_validado", carga, f"prueba:{r.version_id}"))
    return r.version_id


def _valores(clave: str) -> dict[str, Decimal | None]:
    return {
        v.periodo_etiqueta: v.valor
        for v in IndicadorValor.objects.filter(indicador__clave=clave, territorio__cvegeo="32")
    }


# ------------------------------------------------------------------------------------------- EFIPEM


def _efipem(anio: int, total: int, financiamiento: int | None) -> str:
    salida = io.StringIO()
    w = csv.writer(salida, lineterminator="\n")
    w.writerow(
        ["ANIO", "CVEGEO", "CVE_ENT", "TEMA", "CATEGORIA", "DESCRIPCION_CATEGORIA", "VALOR", "ESTATUS"]
    )
    resto = total - (financiamiento or 0)
    filas = [
        ("Ingresos", "Tema", "Total de ingresos", total),
        ("Ingresos", "Capítulo", "Impuestos", resto // 10),
        ("Ingresos", "Capítulo", "Derechos", resto // 10),
        ("Ingresos", "Capítulo", "Participaciones federales", resto * 3 // 10),
        ("Ingresos", "Capítulo", "Aportaciones federales", resto - resto // 10 * 2 - resto * 3 // 10),
        ("Egresos", "Tema", "Total de egresos", total),
        ("Egresos", "Capítulo", "Servicios personales", total // 4),
        ("Egresos", "Capítulo", "Deuda pública", total - total // 4),
    ]
    if financiamiento is not None:
        filas.append(("Ingresos", "Capítulo", "Financiamiento", financiamiento))
    estatus = "Cifras Preliminares" if anio == 2025 else "Cifras Definitivas"
    for ent in ("01", "32"):
        for tema, categoria, descripcion, valor in filas:
            w.writerow([anio, ent, ent, tema, categoria, descripcion, valor if ent == "32" else 1, estatus])
    return salida.getvalue()


def test_efipem_llega_a_oro_desde_2015_en_millones_de_pesos(base: Path, settings: Any) -> None:
    ruta = base / "efipem.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("conjunto_de_datos/efipem_estatal_anual_tr_cifra_2014.csv", _efipem(2014, 900_000_000, 0))
        z.writestr(
            "conjunto_de_datos/efipem_estatal_anual_tr_cifra_2024.csv",
            _efipem(2024, 1_000_000_000, 200_000_000),
        )
        z.writestr(
            "conjunto_de_datos/efipem_estatal_anual_tr_cifra_2025.csv", _efipem(2025, 2_000_000_005, None)
        )
        z.writestr("catalogos/tc_entidad.csv", "CVE_ENT,NOM_ENT\n32,Zacatecas\n")
    _cargar(ruta, CONJUNTO_EFIPEM, "2025-12-31", Path(settings.VETA_BRONCE_DIR))

    assert _valores("I-150.ING_TOTAL") == {
        "2024": Decimal(1000),
        "2025": Decimal("2000.000005"),
    }  # 2014 no entra
    assert _valores("I-150.ING_FINANCIAMIENTO") == {"2024": Decimal(200)}  # 2025 sin capítulo: sin dato
    assert _valores("I-150.ING_PARTICIPACIONES")["2024"] == Decimal(240)
    assert _valores("I-150.ING_PCT_FEDERAL")["2024"] == Decimal("64.000000")
    assert _valores("I-151.EGR_PCT_SERVICIOS_PERSONALES")["2024"] == Decimal("25.000000")
    assert _valores("I-151.EGR_PCT_DEUDA")["2024"] == Decimal("75.000000")
    anual = IndicadorValor.objects.get(indicador__clave="I-150.ING_TOTAL", periodo_etiqueta="2024")
    assert (anual.periodo_inicio, anual.periodo_fin) == (date(2024, 1, 1), date(2024, 12, 31))
    # 2025 es «Cifras Preliminares»: todas sus cifras llevan la marca, también las calculadas; 2024 no.
    todas = _marcas("I-15")  # en esta prueba solo hay EFIPEM (I-150 e I-151)
    assert {e for _, e, m in todas if "preliminar" in m} == {"2025"}
    assert all("preliminar" in m for _, e, m in todas if e == "2025")
    assert _marcas("I-150.ING_TOTAL") == {
        ("I-150.ING_TOTAL", "2024", ("censo_completo",)),
        ("I-150.ING_TOTAL", "2025", ("preliminar", "censo_completo")),
    }
    assert ("I-150.ING_PCT_FEDERAL", "2025", ("preliminar", "censo_completo")) in _marcas("I-150")
    # En la marca de plata queda de qué año es y por qué.
    assert MarcaCalidad.objects.filter(tipo_id="preliminar", detalle__startswith="2025").exists()
    assert not MarcaCalidad.objects.filter(tipo_id="preliminar", detalle__startswith="2024").exists()


def _marcas(prefijo: str) -> set[tuple[str, str, tuple[str, ...]]]:
    return {
        (v.indicador.clave, v.periodo_etiqueta, tuple(v.marcas or ()))
        for v in IndicadorValor.objects.filter(
            indicador__clave__startswith=prefijo, territorio__cvegeo="32"
        ).select_related("indicador")
    }


def test_la_tarjeta_de_finanzas_dice_que_hay_cifras_preliminares(
    base: Path, settings: Any, cliente_verificado: Client
) -> None:
    """El criterio de aceptación «EFIPEM 2025 sale con la marca `preliminar`», visto desde la API."""
    ruta = base / "efipem.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        for anio, total, financiamiento in ((2024, 1_000_000_000, 200_000_000), (2025, 2_000_000_000, None)):
            z.writestr(
                f"conjunto_de_datos/efipem_estatal_anual_tr_cifra_{anio}.csv",
                _efipem(anio, total, financiamiento),
            )
    _cargar(ruta, CONJUNTO_EFIPEM, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    refrescar_lectura()
    cargar_estado()
    respuesta = cliente_verificado.get("/api/estado/secciones/finanzas")
    assert respuesta.status_code == 200, respuesta.content[:300]
    tarjetas = {t["clave"]: t for t in respuesta.json()["tarjetas"]}
    ingresos = tarjetas["ingresos"]
    assert ingresos["motivo_sin_dato"] is None
    assert "preliminar" in ingresos["marcas"]
    # La marca sale de las cifras de 2025 en la vista de lectura, no de la tarjeta.
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT DISTINCT it.periodo_etiqueta FROM lectura.indicador_territorio it
               JOIN oro.indicador i ON i.id = it.indicador_id
               WHERE i.clave LIKE 'I-150.%%' AND it.cvegeo = '32' AND 'preliminar' = ANY(it.marcas)"""
        )
        assert [f[0] for f in cursor.fetchall()] == ["2025"]


# --------------------------------------------------------------------------------------------- ENVE

T1_4 = (
    "Entidad federativa_Tipo de delito,Tasa de prevalencia1\n"
    "Estados Unidos Mexicanos,2500\nRobo hormiga,900\n"
    "Zacatecas,2683.5\nRobo hormiga,1240.5\nExtorsión,762.5\nRobo/asalto de bienes o dinero2,675.5\n"
    "Robo de mercancía en tránsito,331.5\nFraude3,300.5\nRobo total o parcial de vehículo4,256.5\n"
    "Actos de corrupción,139.5\nDelito informático,95.5\n"
)
# Una tabla que el procesador no lee y cuyo título el filtro tomaría por un dato personal.
T2_40 = '"Porcentaje de extorsiones telefónicas, en internet o correo electrónico",Valor\nZacatecas,1\n'


def _zip_enve(ruta: Path, tabla: str = T1_4) -> Path:
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr(
            "conjunto_de_datos/enve2026_est_I_nivel_victimizacion_delincuencia/t1_4.csv",
            tabla.encode("cp1252"),
        )
        z.writestr("conjunto_de_datos/enve2026_est_II_caracteristicas/t2_40.csv", T2_40.encode("cp1252"))
    return ruta


def test_enve_entra_por_su_tabla_declarada_y_llega_a_oro_con_el_anio_de_referencia(
    base: Path, settings: Any
) -> None:
    _cargar(_zip_enve(base / "enve_2026.zip"), CONJUNTO_ENVE, "2026-10-01", Path(settings.VETA_BRONCE_DIR))
    assert _valores("I-152.ENVE_PREVALENCIA") == {"2025": Decimal("2683.500000")}
    assert _valores("I-152.ENVE_ROBO_HORMIGA") == {"2025": Decimal("1240.500000")}  # el de Zacatecas
    assert _valores("I-152.ENVE_DELITO_INFORMATICO") == {"2025": Decimal("95.500000")}
    assert _valores("I-152.ENVE_DANOS") == {}  # no está entre los ocho de ese año: sin dato


def test_sin_tablas_declaradas_el_mismo_zip_se_rechaza_por_el_titulo_de_otra_tabla(
    base: Path, settings: Any
) -> None:
    Conjunto.objects.filter(nombre=CONJUNTO_ENVE[1]).update(configuracion={})
    r = _registrar(
        _zip_enve(base / "enve_2026.zip"), CONJUNTO_ENVE, "2026-10-01", Path(settings.VETA_BRONCE_DIR)
    )
    assert r.estado == "rechazada" and "correo" in r.incidencias[0].detalle


def test_la_tabla_declarada_con_una_columna_personal_sigue_sin_entrar(base: Path, settings: Any) -> None:
    personal = "Entidad federativa,Tasa de prevalencia1,CURP del informante\nZacatecas,1,X\n"
    r = _registrar(
        _zip_enve(base / "enve_2026.zip", personal),
        CONJUNTO_ENVE,
        "2026-10-01",
        Path(settings.VETA_BRONCE_DIR),
    )
    assert r.estado == "rechazada" and r.incidencias[0].columna == "CURP del informante"


def test_si_falta_la_tabla_declarada_el_archivo_no_entra(base: Path, settings: Any) -> None:
    ruta = base / "enve_2026.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("conjunto_de_datos/otra/t9_9.csv", "A,B\n1,2\n")
    r = _registrar(ruta, CONJUNTO_ENVE, "2026-10-01", Path(settings.VETA_BRONCE_DIR))
    assert r.estado == "rechazada" and "t1_4.csv" in r.incidencias[0].detalle
    with pytest.raises(FormatoNoAdmitido, match="tablas declaradas"):
        LectorEncabezadosArchivo().encabezados(ruta, ("t1_4.csv",))


# ------------------------------------------------------------------------------------------ pobreza


def _libro_pobreza(ruta: Path) -> Path:
    libro = openpyxl.Workbook()
    indice = libro.active
    assert indice is not None
    indice.title = "Índice"
    indice.append(("INEGI. Pobreza Multidimensional (PM) 2024",))  # sin encabezado reconocible
    hoja = libro.create_sheet("Zac.")
    for fila in [
        ("INEGI. Pobreza Multidimensional (PM) 2024",),
        ("Indicadores de pobreza",),
        (
            "Indicador",
            None,
            None,
            None,
            "Población",
            None,
            None,
            "Porcentaje",
            None,
            None,
            "Carencias promedio",
        ),
        (None, None, None, None, "2022", "2024", None, "2022", "2024", None, "2022", "2024"),
        (
            "Población en situación de pobreza",
            None,
            None,
            None,
            700.5,
            600.5,
            None,
            44.25,
            35.5,
            None,
            2.1,
            1.9,
        ),
        (
            None,
            "Población en situación de pobreza moderada",
            None,
            None,
            600.5,
            540.5,
            None,
            39.25,
            32.5,
            None,
            2,
            1.8,
        ),
        (None, "Población en situación de pobreza extrema", None, None, 100, 60, None, 5, 3, None, 3.5, 3.4),
        (
            "Carencia por acceso a los servicios de salud",
            None,
            None,
            None,
            602.5,
            561.5,
            None,
            36.75,
            33.75,
            None,
            2.6,
            2.5,
        ),
    ]:
        hoja.append(fila)
    grafica = libro.create_sheet("Gráfica 1")
    grafica.append((None,))
    libro.save(ruta)
    return ruta


def test_pobreza_entra_por_la_hoja_de_la_entidad_y_llega_a_oro_en_porcentaje(
    base: Path, settings: Any
) -> None:
    _cargar(
        _libro_pobreza(base / "pm_ef_2024.xlsx"),
        CONJUNTO_POBREZA,
        "2024-12-31",
        Path(settings.VETA_BRONCE_DIR),
    )
    assert _valores("I-153.POB_POBREZA") == {"2022": Decimal("44.250000"), "2024": Decimal("35.500000")}
    assert _valores("I-153.POB_EXTREMA") == {"2022": Decimal(5), "2024": Decimal(3)}
    assert _valores("I-154") == {"2022": Decimal("36.750000"), "2024": Decimal("33.750000")}


def test_el_libro_con_hojas_sin_encabezado_no_entra_si_no_se_declaran_sus_hojas(base: Path) -> None:
    ruta = _libro_pobreza(base / "pm_ef_2024.xlsx")
    with pytest.raises(FormatoNoAdmitido, match="encabezado reconocible"):
        LectorEncabezadosArchivo().encabezados(ruta)
    assert list(LectorEncabezadosArchivo().encabezados(ruta, ("Zac.",))) == ["Zac."]
    with pytest.raises(FormatoNoAdmitido, match="hojas declaradas"):
        LectorEncabezadosArchivo().encabezados(ruta, ("Ags.",))


# --------------------------------------------------------------------------------------- incidencia


def test_incidencia_estatal_llega_a_oro_por_anio_completo(base: Path, settings: Any) -> None:
    ruta = base / "INM_estatal.csv"
    with ruta.open("w", encoding="utf-8", newline="") as flujo:
        w = csv.writer(flujo, lineterminator="\n")
        w.writerow(["anio", "clave_ent", "entidad", "bien_juridico_afectado", "tipo_delito", "subtipo_delito",
                    "modalidad", "mes", "fecha", "incidencia_delictiva", "entidad_federativa"])  # fmt: skip
        for anio, meses in ((2024, MESES), (2025, MESES), (2026, MESES[:2])):
            for mes in meses:
                for tipo, subtipo, valor in [
                    ("Homicidio", "Homicidio doloso", 2),
                    ("Homicidio", "Homicidio culposo", 9),
                    ("Extorsión", "Extorsión", 1),
                    ("Robo", "Robo a negocio", 10),
                    ("Violencia familiar", "Violencia familiar", 5),
                    ("Daño a la propiedad", "Daño a la propiedad", 4),
                ]:
                    w.writerow(
                        [
                            anio,
                            32,
                            "Zacatecas",
                            "x",
                            tipo,
                            subtipo,
                            "x",
                            mes,
                            f"{anio}-01-01",
                            valor,
                            "Zacatecas",
                        ]
                    )
                    w.writerow(
                        [anio, 1, "Aguascalientes", "x", tipo, subtipo, "x", mes, f"{anio}-01-01", 99, "x"]
                    )
    _cargar(ruta, CONJUNTO_INCIDENCIA, "2026-02-28", Path(settings.VETA_BRONCE_DIR))
    assert _valores("I-155.CARPETAS_HOMICIDIO_DOLOSO") == {"2024": Decimal(24), "2025": Decimal(24)}
    assert _valores("I-155.CARPETAS_ROBO") == {
        "2024": Decimal(120),
        "2025": Decimal(120),
    }  # 2026 incompleto: no entra
    assert _valores("I-155.CARPETAS_DANO_PROPIEDAD")["2025"] == Decimal(48)


# --------------------------------------------------------------------------------------------- IMSS


def test_la_memoria_del_imss_entra_con_sus_dos_cuadros_declarados_aunque_traiga_glosario(
    base: Path, settings: Any
) -> None:
    libro = openpyxl.Workbook()
    glosario = libro.active
    assert glosario is not None
    glosario.title = "Glosario"
    glosario.append(("Asegurado: persona inscrita…",))
    i1 = libro.create_sheet("I.1")
    for fila in [
        ("Cuadro No. I.1",),
        ("OOAD", "2024", None, None, None, None, "2025", None, None, None, None),
        ("Zacatecas", 180000, 150000, 29000, 1000, None, 191155, 159830, 28129, 960, None),
    ]:
        i1.append(fila)
    i2 = libro.create_sheet("I.2")
    i2.append(("OOAD", "2023", "2024", "2025"))
    i2.append(("     Zacatecas", 170000, 180000, 191155))
    ruta = base / "01-Asegurados.xlsx"
    libro.save(ruta)
    _cargar(ruta, CONJUNTO_IMSS, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    assert IndicadorValor.objects.filter(indicador__clave="I-099").count() == 2


# ----------------------------------------------------------- la marca `suma_fuera_tolerancia` llega a oro


def test_efipem_con_el_total_fuera_de_control_lleva_la_marca_hasta_oro(base: Path, settings: Any) -> None:
    ruta = base / "efipem.zip"
    texto = _efipem(2024, 1_000_000_000, 200_000_000).replace(
        "Total de ingresos,1000000000", "Total de ingresos,1100000000"
    )  # el total publicado supera por 100 mdp a la suma de sus capítulos
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("conjunto_de_datos/efipem_estatal_anual_tr_cifra_2024.csv", texto)
    _cargar(ruta, CONJUNTO_EFIPEM, "2024-12-31", Path(settings.VETA_BRONCE_DIR))
    assert _valores("I-150.ING_TOTAL") == {"2024": Decimal(1100)}  # se conserva el total publicado
    con_marca = {c for c, _, m in _marcas("I-15") if "suma_fuera_tolerancia" in m}
    assert con_marca == {"I-150.ING_TOTAL"}  # solo su variable, no las demás cifras del año
    assert MarcaCalidad.objects.filter(tipo_id="suma_fuera_tolerancia", detalle__startswith="2024").exists()


def test_imss_con_el_total_fuera_de_control_lleva_la_marca_hasta_oro(base: Path, settings: Any) -> None:
    libro = openpyxl.Workbook()
    i1 = libro.active
    assert i1 is not None
    i1.title = "I.1"
    for fila in [
        ("Cuadro No. I.1",),
        ("OOAD", "2024", None, None, None, None, "2025", None, None, None, None),
        ("Zacatecas", 180000, 150000, 29000, 1000, None, 191155, 159830, 28129, 960, None),
    ]:
        i1.append(fila)
    i2 = libro.create_sheet("I.2")
    i2.append(("OOAD", "2024", "2025"))
    i2.append(("     Zacatecas", 180000, 191000))
    ruta = base / "01-Asegurados.xlsx"
    libro.save(ruta)
    _cargar(ruta, CONJUNTO_IMSS, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    assert _marcas("I-099") == {
        ("I-099", "2024", ("censo_completo",)),
        ("I-099", "2025", ("suma_fuera_tolerancia", "censo_completo")),
    }


# ------------------------------------------------------------------- CLUES y centros de trabajo (SEP)

COLUMNAS_EXTRACTO_CLUES = ["cve_ent", "cve_institucion", "cve_estatus", "cve_nivel", "establecimientos"]
COLUMNAS_EXTRACTO_CENTROS = ["entidad", "tipo", "control", "subcontrol", "centros"]


def _extracto(ruta: Path, columnas: list[str], filas: list[list[str]]) -> Path:
    with ruta.open("w", encoding="utf-8", newline="") as flujo:
        w = csv.writer(flujo, lineterminator="\n")
        w.writerow(columnas)
        w.writerows(filas)
    return ruta


def _extracto_clues(ruta: Path) -> Path:
    return _extracto(
        ruta,
        COLUMNAS_EXTRACTO_CLUES,
        [
            ["32", "IMB", "1", "1", "40"],
            ["32", "IMB", "1", "2", "5"],
            ["32", "SSA", "1", "1", "30"],
            ["32", "SSA", "1", "3", "1"],
            ["32", "IMS", "1", "1", "12"],
            ["32", "IMS", "1", "2", "2"],
            ["32", "IST", "1", "1", "8"],
            ["32", "SDN", "1", "6", "3"],
            ["32", "SMP", "1", "1", "99"],  # privados: no cuentan
            ["32", "SSA", "3", "1", "50"],  # fuera de operación: no cuentan
            ["01", "SSA", "1", "1", "500"],  # otra entidad
        ],
    )


def _extracto_centros(ruta: Path) -> Path:
    return _extracto(
        ruta,
        COLUMNAS_EXTRACTO_CENTROS,
        [
            ["ZACATECAS", "escuela", "público", "Federal", "7"],
            ["ZACATECAS", "escuela", "público", "Estatal", "11"],
            ["ZACATECAS", "plantel (media superior)", "público", "Autónomo", "2"],
            ["ZACATECAS", "escuela", "privado", "Privado", "5"],
            ["ZACATECAS", "biblioteca", "público", "Federal", "40"],  # otro tipo: no cuenta
            ["DURANGO", "escuela", "público", "Estatal", "100"],
        ],
    )


def test_clues_llega_a_oro_con_la_fecha_de_corte_como_periodo(base: Path, settings: Any) -> None:
    bronce = Path(settings.VETA_BRONCE_DIR)
    _cargar(_extracto_clues(base / "clues.csv"), CONJUNTO_CLUES, "2026-10-31", bronce)
    assert _valores("I-156.UM_TOTAL") == {"2026": Decimal(101)}
    assert _valores("I-156.UM_IMB_N1") == {"2026": Decimal(40)}
    assert _valores("I-156.UM_OTRAS_NA") == {"2026": Decimal(3)}
    assert _valores("I-156.UM_DIF_N1") == {"2026": Decimal(0)}  # cero publicado: la fila existe
    punto = IndicadorValor.objects.get(indicador__clave="I-156.UM_TOTAL")
    assert (punto.periodo_inicio, punto.periodo_fin) == (date(2026, 10, 31), date(2026, 10, 31))
    assert IndicadorValor.objects.filter(indicador__clave__startswith="I-156.").count() == 29


def test_centros_llega_a_oro_con_la_fecha_de_corte_como_periodo(base: Path, settings: Any) -> None:
    bronce = Path(settings.VETA_BRONCE_DIR)
    _cargar(_extracto_centros(base / "centros.csv"), CONJUNTO_CENTROS, "2026-10-31", bronce)
    assert _valores("I-157.ESC_TOTAL") == {"2026": Decimal(25)}
    assert _valores("I-157.ESC_ESTATAL") == {"2026": Decimal(11)}
    assert _valores("I-157.ESC_AUTONOMO") == {"2026": Decimal(2)}
    assert _valores("I-157.ESC_OTROS") == {"2026": Decimal(0)}
    punto = IndicadorValor.objects.get(indicador__clave="I-157.ESC_TOTAL")
    assert (punto.periodo_inicio, punto.periodo_fin) == (date(2026, 10, 31), date(2026, 10, 31))


def test_las_tarjetas_de_salud_y_educacion_traen_sus_datos(
    base: Path, settings: Any, cliente_verificado: Client
) -> None:
    bronce = Path(settings.VETA_BRONCE_DIR)
    _cargar(_extracto_clues(base / "clues.csv"), CONJUNTO_CLUES, "2026-10-31", bronce)
    _cargar(_extracto_centros(base / "centros.csv"), CONJUNTO_CENTROS, "2026-10-31", bronce)
    refrescar_lectura()
    cargar_estado()

    salud = cliente_verificado.get("/api/estado/secciones/salud")
    assert salud.status_code == 200, salud.content[:300]
    unidades = {t["clave"]: t for t in salud.json()["tarjetas"]}["unidades"]
    assert unidades["motivo_sin_dato"] is None and unidades["fuentes"] == ["SSA"]
    assert unidades["categorias"][:2] == ["IMSS-Bienestar", "Secretaría de Salud"]
    assert len(unidades["categorias"]) == 7
    (variante,) = unidades["variantes"]
    assert variante["periodo"] == "2026"
    por_nivel = {s["nombre"]: s["datos"] for s in variante["series"]}
    assert list(por_nivel) == ["Primer nivel", "Segundo nivel", "Tercer nivel", "No aplica"]
    assert por_nivel["Primer nivel"][0] == "40" and por_nivel["Segundo nivel"][2] == "2"
    assert por_nivel["No aplica"][-1] == "3" and por_nivel["Primer nivel"][5] == "0"  # DIF: cero publicado
    assert unidades["fecha_corte"] == "2026-10-31"

    educacion = cliente_verificado.get("/api/estado/secciones/educacion")
    assert educacion.status_code == 200, educacion.content[:300]
    escuelas = {t["clave"]: t for t in educacion.json()["tarjetas"]}["escuelas"]
    assert escuelas["motivo_sin_dato"] is None and escuelas["fuentes"] == ["SEP"]
    assert escuelas["categorias"][:4] == [
        "Federal",
        "Federal transferido",
        "Federal transferido-estatal",
        "Estatal",
    ]
    assert escuelas["categorias"][-1] == "Otros"
    assert escuelas["variantes"][0]["series"][0]["datos"] == ["7", "0", "0", "11", "2", "0", "5", "0"]

    indice = cliente_verificado.get("/api/estado/indice").json()
    salud_tema = next(t for t in indice["temas"] if t["clave"] == "salud")
    assert salud_tema["titular"]["indicador"] == "I-156.UM_TOTAL" and salud_tema["titular"]["valor"] == "101"


DATOS = Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe"))
XLSX_CLUES = DATOS / "dgis/clues/ESTABLECIMIENTO_SALUD_202610.xlsx"
CSV_CENTROS = DATOS / "sep/catalogo_centros_trabajo_2026/cnct2026.csv"


@pytest.mark.skipif(not XLSX_CLUES.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_el_extracto_real_de_clues_pasa_el_filtro_y_da_574_unidades(base: Path, settings: Any) -> None:
    extracto = base / "extracto_clues.csv"
    generar("clues", XLSX_CLUES, extracto)
    # RT-13: ninguna columna del extracto se toma por dato personal.
    assert LectorEncabezadosArchivo().encabezados(extracto) == {extracto.name: COLUMNAS_EXTRACTO_CLUES}
    _cargar(extracto, CONJUNTO_CLUES, "2026-10-31", Path(settings.VETA_BRONCE_DIR))
    assert _valores("I-156.UM_TOTAL") == {"2026": Decimal(574)}
    print(
        {
            v.indicador.clave: v.valor
            for v in IndicadorValor.objects.filter(indicador__clave__startswith="I-156")
        }
    )


@pytest.mark.skipif(not CSV_CENTROS.is_file(), reason="sin VETA_DATOS_PUBLICOS")
def test_el_extracto_real_de_centros_pasa_el_filtro_y_da_5671_escuelas(base: Path, settings: Any) -> None:
    extracto = base / "extracto_centros.csv"
    generar("centros", CSV_CENTROS, extracto)
    assert LectorEncabezadosArchivo().encabezados(extracto) == {extracto.name: COLUMNAS_EXTRACTO_CENTROS}
    _cargar(extracto, CONJUNTO_CENTROS, "2026-10-31", Path(settings.VETA_BRONCE_DIR))
    esperado = {
        "ESC_FEDERAL": 774,
        "ESC_FEDERAL_TRANSFERIDO": 2186,
        "ESC_FEDERAL_TRANSFERIDO_ESTATAL": 887,
        "ESC_ESTATAL": 1166,
        "ESC_AUTONOMO": 63,
        "ESC_SUBSIDIO": 46,
        "ESC_PRIVADO": 549,
        "ESC_OTROS": 0,
        "ESC_TOTAL": 5671,
    }
    for variable, cifra in esperado.items():
        assert _valores(f"I-157.{variable}") == {"2026": Decimal(cifra)}, variable
