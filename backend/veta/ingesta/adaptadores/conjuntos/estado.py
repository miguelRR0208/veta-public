"""Procesadores de las fuentes estatales de «Mi estado» (E13, sesión 4): EFIPEM, ENVE (tabla 1.4), pobreza
multidimensional e incidencia delictiva estatal. La sesión 5 suma, al final, las encuestas por tabulados del
INEGI (ENCIG, ENVIPE, ENOE), con su precisión y la cifra nacional.

Como el PIBE y el IMSS (`estatales.py`): guardan en `plata.dato_tabular` una fila por año y variable en la
entidad, con la fecha del periodo en las dimensiones. La EFIPEM y la incidencia son flujos del año (1 de enero
a 31 de diciembre); la ENVE y la pobreza se refieren al año completo que miden. La lectura es pura
(`dominio/estado_fuentes.py`); aquí solo se abre el archivo y se guarda. Las entidades salen de
`settings.VETA_ENTIDADES`.

Los avisos del lector (un capítulo o un delito que no está en el catálogo, un año incompleto) pasan como
incidencias que marcan, sin detener: lo demás del archivo sigue siendo válido (RT-18).

CLUES y los centros de trabajo de la SEP (segunda tanda de la sesión 4) no son un flujo anual sino una foto a
la fecha de corte del catálogo: se lee el **extracto agregado** (`herramientas/extractos_estado.py`; el
original, con nombres, domicilios y RFC, nunca entra a VETA) y se guarda una fila por variable **sin fecha en
las dimensiones**, de modo que al consolidar el periodo es la fecha de corte de la versión.
"""

import csv
import io
import re
import zipfile
from collections.abc import Mapping, Sequence
from decimal import Decimal
from itertools import islice
from pathlib import Path
from typing import Any

from django.conf import settings

from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.estado_catalogos import leer_extracto_centros, leer_extracto_clues
from veta.ingesta.dominio.estado_encuestas import (
    CONFIANZA,
    CV,
    EST,
    FILAS_PARA_CABECERA,
    FRECUENCIA,
    INTERVALO,
    PREVALENCIA,
    SATISFACCION,
    SEGURIDAD,
    es_hoja_de_problemas,
    leer_enoe,
    leer_interactivo,
    leer_problemas,
    tipo_de_libro_iv,
)
from veta.ingesta.dominio.estado_fuentes import (
    COLUMNAS_SESNSP,
    EFIPEM_DESDE,
    HOJA_POBREZA,
    anio_de_enve,
    leer_efipem,
    leer_enve,
    leer_incidencia,
    leer_pobreza,
)
from veta.ingesta.dominio.estatales import CLAVE_NACIONAL, ArchivoInvalido, DatoAnual
from veta.ingesta.dominio.reglas import Accion, Alcance, Incidencia
from veta.ingesta.puertos.plata import FilaPlata, Lote

from .estatales import _detener, _filas, _PlataEstatal, _preliminares, con_estimadores

CONJUNTO_EFIPEM = (
    "F-01",
    "Estadística de Finanzas Públicas Estatales y Municipales (EFIPEM), gobiernos estatales, anual",
)
CONJUNTO_ENVE = ("F-01", "Encuesta Nacional de Victimización de Empresas (ENVE), tabulados por entidad")
CONJUNTO_POBREZA = ("F-01", "Pobreza multidimensional, indicadores de pobreza por entidad federativa")
CONJUNTO_INCIDENCIA = ("F-16", "Incidencia delictiva estatal (fuero común), serie mensual")
CONJUNTO_CLUES = (
    "F-30",
    "Catálogo CLUES, establecimientos de salud, extracto agregado por institución y nivel",
)
CONJUNTO_CENTROS = (
    "F-31",
    "Catálogo de centros de trabajo de la SEP, extracto agregado por tipo y subcontrol",
)

CONJUNTO_ENCIG = ("F-01", "ENCIG, tabulados interactivos por entidad")
CONJUNTO_ENCIG_CORRUPCION = ("F-01", "ENCIG, tabulados predefinidos, sección IV (corrupción)")
CONJUNTO_ENVIPE = ("F-01", "ENVIPE, tabulados interactivos por entidad")
CONJUNTO_ENOE = ("F-01", "ENOE, indicadores estratégicos por entidad (Infolaboral)")

_MIEMBRO_EFIPEM = re.compile(r"conjunto_de_datos/efipem_estatal_anual_tr_cifra_(\d{4})\.csv$")
_MIEMBRO_ENVE = re.compile(r"(^|/)t1_4\.csv$")


def _texto(datos: bytes) -> str:
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            return datos.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise ArchivoInvalido("el texto no está en UTF-8 ni en cp1252")


def _avisos(avisos: Sequence[str], regla: str = reglas.VALOR_FUERA_CATALOGO) -> list[Incidencia]:
    return [
        Incidencia(regla, Accion.MARCAR, Alcance.ARCHIVO, None, None, None, a, None, None) for a in avisos
    ]


def _abrir_zip(ruta: Path) -> zipfile.ZipFile | Lote:
    try:
        return zipfile.ZipFile(ruta)
    except (zipfile.BadZipFile, OSError) as error:
        return _detener(f"«{ruta.name}» no es un ZIP legible: {error}")


class ProcesadorEfipem(_PlataEstatal):
    """Un archivo por año dentro del ZIP; se leen los de `EFIPEM_DESDE` en adelante. Las cifras de un año que
    el INEGI publica como preliminar pasan con la marca `preliminar`."""

    version = "efipem-3"  # efipem-2: marca `preliminar`; efipem-3: el total fuera de control lleva su marca

    def leer(self, ruta: Path) -> Lote:
        archivo = _abrir_zip(ruta)
        if isinstance(archivo, Lote):
            return archivo
        filas: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        with archivo:
            miembros = sorted(
                (int(m[1]), nombre) for nombre in archivo.namelist() if (m := _MIEMBRO_EFIPEM.search(nombre))
            )
            vigentes = [(anio, nombre) for anio, nombre in miembros if anio >= EFIPEM_DESDE]
            if not vigentes:
                return _detener(
                    f"«{ruta.name}» no trae archivos anuales de la EFIPEM estatal desde {EFIPEM_DESDE}"
                )
            for cve in settings.VETA_ENTIDADES:
                for anio, nombre in vigentes:
                    try:
                        datos, avisos = leer_efipem(_texto(archivo.read(nombre)), cve)
                    except ArchivoInvalido as error:
                        return _detener(f"{nombre}: {error}")
                    if {d.anio for d in datos} != {anio}:
                        return _detener(f"{nombre}: el año de las filas no es {anio}")
                    nuevas = _filas(datos, cve, anual=True, inicio=len(filas) + 1)
                    marcas += _avisos(avisos)
                    marcas += _fuera_de_control(nuevas, datos)
                    marcas += _preliminares(nuevas, datos)
                    filas += nuevas
        return Lote(len(filas), filas, marcas, {})


def _fuera_de_control(filas: Sequence[FilaPlata], datos: Sequence[DatoAnual]) -> list[Incidencia]:
    """El total de ingresos no es la suma de sus capítulos: la fila pasa con la diferencia para marcarla. La
    marca `suma_fuera_tolerancia` va ligada a la variable (fila y columna), como la de `preliminar`: así viaja
    a oro y a la pantalla."""
    return [
        Incidencia(
            reglas.SUMA_FUERA_TOLERANCIA,
            Accion.MARCAR,
            Alcance.REGISTRO,
            fila.fila_origen,
            dato.variable,
            str(dato.valor),
            f"{dato.anio}: el total publicado no coincide con la suma de sus capítulos (diferencia "
            f"{dato.diferencia_control} millones de pesos); se conserva el total publicado",
            None,
            reglas.SUMA_FUERA_TOLERANCIA,
        )
        for fila, dato in zip(filas, datos, strict=True)
        if dato.diferencia_control is not None
    ]


class ProcesadorEnve(_PlataEstatal):
    """Un ZIP por levantamiento; solo se lee la tabla 1.4 (`t1_4.csv`)."""

    version = "enve-1"

    def leer(self, ruta: Path) -> Lote:
        archivo = _abrir_zip(ruta)
        if isinstance(archivo, Lote):
            return archivo
        filas: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        with archivo:
            miembros = [n for n in archivo.namelist() if _MIEMBRO_ENVE.search(n)]
            if len(miembros) != 1:
                return _detener(f"«{ruta.name}» trae {len(miembros)} tablas t1_4.csv (se espera una)")
            try:
                anio = anio_de_enve(f"{ruta.name}/{miembros[0]}")
                texto = _texto(archivo.read(miembros[0]))
                for cve in settings.VETA_ENTIDADES:
                    datos, avisos = leer_enve(texto, anio, cve)
                    filas += _filas(datos, cve, anual=True, inicio=len(filas) + 1)
                    marcas += _avisos(avisos)
            except ArchivoInvalido as error:
                return _detener(f"{miembros[0]}: {error}")
        return Lote(len(filas), filas, marcas, {})


class ProcesadorPobreza(_PlataEstatal):
    """`pm_ef_<año>.xlsx`: una hoja por entidad con la serie en porcentaje."""

    version = "pobreza-1"

    def leer(self, ruta: Path) -> Lote:
        import openpyxl

        try:
            libro = openpyxl.load_workbook(io.BytesIO(ruta.read_bytes()), read_only=True, data_only=True)
        except Exception as error:  # el archivo puede venir dañado de cualquier forma
            return _detener(f"«{ruta.name}» no es un XLSX legible: {error}")
        filas: list[FilaPlata] = []
        for cve in settings.VETA_ENTIDADES:
            hoja = HOJA_POBREZA.get(cve)
            if hoja is None or hoja not in libro.sheetnames:
                return _detener(f"«{ruta.name}» no trae la hoja de la entidad {cve} ({hoja or 'sin nombre'})")
            try:
                datos = leer_pobreza(libro[hoja].iter_rows(values_only=True), cve)
            except ArchivoInvalido as error:
                return _detener(f"hoja «{hoja}»: {error}")
            filas += _filas(datos, cve, anual=True, inicio=len(filas) + 1)
        return Lote(len(filas), filas, [], {})


class ProcesadorIncidenciaEstatal(_PlataEstatal):
    """CSV mensual por entidad, tipo, subtipo y modalidad; se guarda la suma anual de cinco delitos."""

    version = "incidencia-estatal-1"

    def leer(self, ruta: Path) -> Lote:
        filas: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        try:
            with ruta.open(encoding="utf-8-sig", newline="") as flujo:
                lector = csv.DictReader(flujo)
                faltan = [c for c in COLUMNAS_SESNSP if c not in (lector.fieldnames or ())]
                if faltan:
                    return _detener(f"«{ruta.name}» no trae las columnas {', '.join(faltan)}")
                registros = list(lector) if len(settings.VETA_ENTIDADES) > 1 else lector
                for cve in settings.VETA_ENTIDADES:
                    datos, avisos = leer_incidencia(registros, cve)
                    filas += _filas(datos, cve, anual=True, inicio=len(filas) + 1)
                    marcas += _avisos(avisos, reglas.FUENTE_RETRASADA)
        except (ArchivoInvalido, UnicodeDecodeError, OSError) as error:
            return _detener(f"«{ruta.name}»: {error}")
        return Lote(len(filas), filas, marcas, {})


def _filas_de_corte(datos: Mapping[str, Decimal], cvegeo: str, inicio: int) -> list[FilaPlata]:
    """Una fila por variable, sin fecha en las dimensiones: es una foto a la fecha de corte de la versión, y
    `consolidar_tabular` toma esa fecha como periodo (no se cambia `_filas`, que siempre pone el año)."""
    return [
        FilaPlata(n, cvegeo, {"dimensiones": {}, "valores": {variable: valor}})
        for n, (variable, valor) in enumerate(datos.items(), start=inicio)
    ]


class _ProcesadorExtracto(_PlataEstatal):
    """CSV del extracto agregado (solo conteos). UTF-8 con o sin BOM, o cp1252. Un error del lector (falta una
    columna, un conteo ilegible o no hay filas de la entidad) detiene; los avisos pasan marcando."""

    def _leer_entidad(
        self, registros: list[dict[str, str]], cve: str
    ) -> tuple[Mapping[str, Decimal], list[str]]:
        raise NotImplementedError

    def leer(self, ruta: Path) -> Lote:
        try:
            texto = _texto(ruta.read_bytes())
            registros = list(csv.DictReader(io.StringIO(texto, newline="")))
            filas: list[FilaPlata] = []
            marcas: list[Incidencia] = []
            for cve in settings.VETA_ENTIDADES:
                datos, avisos = self._leer_entidad(registros, cve)
                filas += _filas_de_corte(datos, cve, len(filas) + 1)
                marcas += _avisos(avisos)
        except (ArchivoInvalido, OSError, csv.Error) as error:
            return _detener(f"«{ruta.name}»: {error}")
        return Lote(len(filas), filas, marcas, {})


class ProcesadorClues(_ProcesadorExtracto):
    """Extracto agregado de CLUES: unidades médicas públicas en operación por grupo de institución y nivel de
    atención, a la fecha de corte del catálogo."""

    version = "clues-1"

    def _leer_entidad(
        self, registros: list[dict[str, str]], cve: str
    ) -> tuple[Mapping[str, Decimal], list[str]]:
        return leer_extracto_clues(registros, cve)


class ProcesadorCentrosTrabajo(_ProcesadorExtracto):
    """Extracto agregado del catálogo de centros de trabajo de la SEP: escuelas (todos los niveles) y
    planteles de media superior por subcontrol, a la fecha de corte del catálogo."""

    version = "centros-1"

    def _leer_entidad(
        self, registros: list[dict[str, str]], cve: str
    ) -> tuple[Mapping[str, Decimal], list[str]]:
        return leer_extracto_centros(registros, cve)


# ------------------------------------------------------------------------------------------ encuestas
# E13, sesión 5: ENCIG, ENVIPE y ENOE por tabulados del INEGI. Cada cifra es una estimación de encuesta y
# lleva su precisión (`dominio/estado_encuestas.py`); la cifra nacional se guarda con `CLAVE_NACIONAL` y la
# consolidación la separa a la tabla de referencia. La marca `precision_baja` la pone la consolidación.


def _libro(datos: bytes, nombre: str) -> Any | Lote:
    import openpyxl

    try:
        return openpyxl.load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
    except Exception as error:  # el archivo puede venir dañado de cualquier forma
        return _detener(f"«{nombre}» no es un XLSX legible: {error}")


def _filas_de(libro: Any, hoja: str | None = None) -> list[tuple[Any, ...]]:
    """Las filas de la hoja `hoja` o, si no se llama así, de la primera."""
    abierta = libro[hoja] if hoja in libro.sheetnames else libro.worksheets[0]
    return [tuple(f) for f in abierta.iter_rows(values_only=True)]


class _ProcesadorInteractivo(_PlataEstatal):
    """Un tabulado interactivo por versión (hoja «Tabulado»); el procesador reconoce cuál es por su título."""

    tabulados: frozenset[str] = frozenset()

    def leer(self, ruta: Path) -> Lote:
        libro = _libro(ruta.read_bytes(), ruta.name)
        if isinstance(libro, Lote):
            return libro
        filas = _filas_de(libro, "Tabulado")
        salida: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        try:
            for i, cve in enumerate(settings.VETA_ENTIDADES):
                tabulado = leer_interactivo(filas, cve)
                if tabulado.clave not in self.tabulados:
                    return _detener(
                        f"«{ruta.name}» es el tabulado «{tabulado.clave}», que este conjunto no trae"
                    )
                # El país va una sola vez aunque haya varias entidades.
                for clave in ([CLAVE_NACIONAL] if i == 0 else []) + [cve]:
                    salida += _filas(tabulado.datos[clave], clave, anual=True, inicio=len(salida) + 1)
                marcas += _avisos(tabulado.avisos)
        except ArchivoInvalido as error:
            return _detener(f"«{ruta.name}»: {error}")
        return Lote(len(salida), salida, marcas, {})


class ProcesadorEncig(_ProcesadorInteractivo):
    """Confianza en instituciones, frecuencia percibida de corrupción y satisfacción con servicios (ENCIG)."""

    version = "encig-1"
    tabulados = frozenset({CONFIANZA, FRECUENCIA, SATISFACCION})


class ProcesadorEnvipe(_ProcesadorInteractivo):
    """Prevalencia delictiva (por 100 mil habitantes) y percepción de inseguridad (ENVIPE)."""

    version = "envipe-1"
    tabulados = frozenset({PREVALENCIA, SEGURIDAD})


def _hojas_de_corrupcion(ruta: Path) -> dict[str, list[tuple[Any, ...]]] | Lote:
    """De un ZIP con los tres archivos de la sección IV (o de un solo libro) saca el cuadro 4.1 de cada uno,
    clasificado por su rótulo: `est`, `cv` o `int`."""
    if ruta.suffix.lower() == ".zip":  # un XLSX también es un ZIP: no sirve `is_zipfile`
        with zipfile.ZipFile(ruta) as archivo:
            miembros = [
                (n, archivo.read(n))
                for n in sorted(archivo.namelist())
                if n.lower().endswith(".xlsx") and "__MACOSX" not in n
            ]
    else:
        miembros = [(ruta.name, ruta.read_bytes())]
    hojas: dict[str, list[tuple[Any, ...]]] = {}
    for nombre, datos in miembros:
        libro = _libro(datos, nombre)
        if isinstance(libro, Lote):
            return libro
        candidatas = [
            n
            for n in libro.sheetnames
            if es_hoja_de_problemas(
                [tuple(f) for f in islice(libro[n].iter_rows(values_only=True), FILAS_PARA_CABECERA)]
            )
        ]
        if len(candidatas) != 1:
            return _detener(
                f"«{nombre}» trae {len(candidatas)} cuadros de problemas más importantes (se espera uno)"
            )
        filas = _filas_de(libro, candidatas[0])
        tipo = tipo_de_libro_iv(filas)
        if tipo in hojas:
            return _detener(f"«{ruta.name}» trae dos archivos «{tipo}» de la sección IV")
        hojas[tipo] = filas
    if EST not in hojas:
        return _detener(f"«{ruta.name}» no trae el archivo de estimaciones (`est`) de la sección IV")
    return hojas


class ProcesadorEncigCorrupcion(_PlataEstatal):
    """Sección IV de los tabulados predefinidos de la ENCIG, cuadro 4.1: problemas más importantes de la
    entidad. Una versión es un año: un ZIP con los archivos `est`, `cv` e `int` (el registro de versiones
    recibe un solo archivo), o solo el `est`, que pasa sin precisión y con aviso. Se lee la hoja por su
    rótulo, no por su número."""

    version = "encig-corrupcion-1"

    def leer(self, ruta: Path) -> Lote:
        hojas = _hojas_de_corrupcion(ruta)
        if isinstance(hojas, Lote):
            return hojas
        salida: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        faltantes = {CV: "coeficientes de variación", INTERVALO: "intervalos de confianza"}
        sin_precision = [
            f"«{ruta.name}» no trae los {nombre}: las cifras pasan sin esa precisión"
            for tipo, nombre in faltantes.items()
            if tipo not in hojas
        ]
        marcas += _avisos(sin_precision, reglas.COLUMNA_FALTANTE)
        try:
            for i, cve in enumerate(settings.VETA_ENTIDADES):
                _, datos, avisos = leer_problemas(hojas[EST], hojas.get(CV), hojas.get(INTERVALO), cve)
                for clave in ([CLAVE_NACIONAL] if i == 0 else []) + [cve]:
                    salida += _filas(datos[clave], clave, anual=True, inicio=len(salida) + 1)
                marcas += _avisos(avisos)
        except ArchivoInvalido as error:
            return _detener(f"«{ruta.name}»: {error}")
        return Lote(len(salida), salida, marcas, {})


class ProcesadorEnoe(_PlataEstatal):
    """Indicadores estratégicos de la ENOE (Infolaboral): una fila por trimestre y variable, con `inicio` y
    `fecha` del trimestre. Nunca se suman trimestres."""

    version = "enoe-1"

    def leer(self, ruta: Path) -> Lote:
        libro = _libro(ruta.read_bytes(), ruta.name)
        if isinstance(libro, Lote):
            return libro
        filas = _filas_de(libro)
        salida: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        try:
            for i, cve in enumerate(settings.VETA_ENTIDADES):
                datos, avisos = leer_enoe(filas, cve)
                for clave in ([CLAVE_NACIONAL] if i == 0 else []) + [cve]:
                    for d in datos[clave]:
                        dimensiones = {"inicio": d.inicio.isoformat(), "fecha": d.fin.isoformat()}
                        valores = con_estimadores(dimensiones, d.variable, d.valor, None)
                        salida.append(FilaPlata(len(salida) + 1, clave, valores))
                marcas += _avisos(avisos)
        except ArchivoInvalido as error:
            return _detener(f"«{ruta.name}»: {error}")
        return Lote(len(salida), salida, marcas, {})
