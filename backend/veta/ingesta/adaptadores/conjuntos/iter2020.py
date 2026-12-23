"""Procesador del ITER 2020 (I-004): principales resultados por localidad del Censo de Población y Vivienda.

Del archivo solo se leen las columnas que usa el catálogo de localidades (clave, nombre, coordenadas y
población total). Solo entran localidades: se descartan los totales de entidad y de municipio (LOC 0000) y
los agregados de localidades de una y dos viviendas (9998 y 9999), que no son lugares.

Reglas (RT-18):
- Columnas y formatos de clave: esquema de Pandera.
- Coordenadas: grados, minutos y segundos a decimales; ilegibles o fuera de México detienen el registro.
- Población: «*» es dato reservado por confidencialidad: queda vacía y pasa con la marca `reservado`.
- Localidades sin repetir; el archivo debe traer alguna entidad de `VETA_ENTIDADES`.
El punto se proyecta de EPSG:6365 (geográficas del INEGI) a EPSG:6372, mismo datum: sin transformación.
"""

import io
import re
import zipfile
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa
from django.conf import settings
from django.contrib.gis.geos import Point
from pyproj import Transformer

from veta.ingesta.dominio.coordenadas import CoordenadaIlegible, dms_a_decimal
from veta.ingesta.dominio.reglas import (
    DATO_RESERVADO,
    SUMA_FUERA_TOLERANCIA,
    TERRITORIO,
    VALOR_ILEGIBLE,
    VALOR_IMPOSIBLE,
    Accion,
    Alcance,
    Incidencia,
    regla_columnas_faltantes,
    regla_territorios,
)
from veta.ingesta.dominio.urbana_rural import RenglonIter, urbana_y_rural
from veta.ingesta.dominio.valores import convertir
from veta.ingesta.puertos.plata import FilaPlata, Lote

from ..orm.plata_iter2020 import LocalidadIter2020
from .pandera_rt18 import incidencias_de_pandera

CONJUNTO_ITER2020 = (
    "F-01",
    "Censo de Población y Vivienda 2020, principales resultados por localidad (ITER), Zacatecas",
)
TABLA = "plata.inegi_iter2020_localidad"
# E13, sesión 4: la población urbana y rural de la entidad y de sus municipios va a la plata tabular, de
# donde `consolidar_tabular` la pasa a oro (I-158). Sin fecha en las dimensiones: el periodo es la fecha de
# corte de la versión (el día del censo).
TABLA_TABULAR = "plata.dato_tabular"
COLUMNAS = ["ENTIDAD", "MUN", "LOC", "NOM_LOC", "LONGITUD", "LATITUD", "POBTOT"]
_MIEMBRO = re.compile(r"(?:.*/)?conjunto_de_datos/conjunto_de_datos_iter_\d{2}CSV20\.csv")
_NO_LOCALIDADES = {"0000", "9998", "9999"}
# Caja que contiene al país (grados decimales); una coordenada fuera de ella es imposible.
_LONGITUD = (Decimal("-118.5"), Decimal("-86.5"))
_LATITUD = (Decimal("14.5"), Decimal("32.8"))
_A_6372 = Transformer.from_crs(6365, 6372, always_xy=True)

ESQUEMA = pa.DataFrameSchema(
    {
        "ENTIDAD": pa.Column(str, pa.Check.str_matches(r"^\d{2}$")),
        "MUN": pa.Column(str, pa.Check.str_matches(r"^\d{3}$")),
        "LOC": pa.Column(str, pa.Check.str_matches(r"^\d{4}$")),
        "NOM_LOC": pa.Column(str, pa.Check.str_length(min_value=1)),
    }
)


def _incidencia(
    regla: str,
    accion: Accion,
    alcance: Alcance,
    fila: int | None,
    columna: str | None,
    valor: str | None,
    detalle: str,
    marca: str | None = None,
) -> Incidencia:
    return Incidencia(regla, accion, alcance, fila, columna, valor, detalle, None, marca)


def _leer_csv(ruta: Path) -> pd.DataFrame:
    with zipfile.ZipFile(ruta) as paquete:
        miembros = [n for n in paquete.namelist() if _MIEMBRO.fullmatch(n)]
        if len(miembros) != 1:
            raise ValueError("El paquete no trae exactamente un conjunto de datos del ITER")
        crudo = paquete.read(miembros[0])
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252")
    return pd.read_csv(io.StringIO(texto), dtype=str, keep_default_na=False)


def _en_caja(valor: Decimal, caja: tuple[Decimal, Decimal]) -> bool:
    return caja[0] <= valor <= caja[1]


def _poblacion(texto: str) -> int | None:
    lectura = convertir(texto)
    if not lectura.legible or lectura.marca == "reservado" or lectura.valor is None:
        return None
    return int(lectura.valor)


def _urbana_y_rural(
    tabla: pd.DataFrame, entidades: set[str]
) -> tuple[list[FilaPlata], list[Incidencia], dict[int, dict[str, Any]]]:
    """Filas de la plata tabular con la población urbana y rural (`dominio/urbana_rural.py`). Si el control
    falla no sale ninguna y se avisa sin detener: las localidades se cargan igual."""
    renglones = [
        RenglonIter(int(n), ent, mun, loc, _poblacion(pob))
        for n, ent, mun, loc, pob in zip(
            tabla.index, tabla["ENTIDAD"], tabla["MUN"], tabla["LOC"], tabla["POBTOT"], strict=True
        )
    ]
    agregados, avisos = urbana_y_rural(renglones, entidades)
    incidencias = [
        _incidencia(SUMA_FUERA_TOLERANCIA, Accion.MARCAR, Alcance.ARCHIVO, None, None, None, aviso)
        for aviso in avisos
    ]
    filas = [
        FilaPlata(a.fila, a.cvegeo, {"dimensiones": {}, "valores": a.valores}, tabla=TABLA_TABULAR)
        for a in agregados
    ]
    originales = {a.fila: tabla.loc[a.fila].to_dict() for a in agregados}
    return filas, incidencias, originales


class ProcesadorIter2020:
    tabla = TABLA
    version = "iter2020-2"  # E13, sesión 4: además, población urbana y rural (I-158) en la plata tabular

    def leer(self, ruta: Path) -> Lote:
        entidades = {str(e) for e in settings.VETA_ENTIDADES}
        try:
            tabla = _leer_csv(ruta)
        except ValueError as error:
            return Lote(
                0,
                [],
                [_incidencia(VALOR_ILEGIBLE, Accion.DETENER, Alcance.ARCHIVO, None, None, None, str(error))],
                {},
            )
        tabla.index = pd.RangeIndex(2, 2 + len(tabla))  # fila del original (la 1 es el encabezado)
        leidas = len(tabla)
        faltantes = regla_columnas_faltantes(COLUMNAS, list(tabla.columns))
        if faltantes:
            return Lote(leidas, [], faltantes, {})
        tabla = tabla[COLUMNAS].map(str.strip)

        incidencias = incidencias_de_pandera(ESQUEMA, tabla)
        localidades = tabla[(~tabla["LOC"].isin(_NO_LOCALIDADES)) & tabla["ENTIDAD"].isin(entidades)]
        if localidades.empty:
            configuradas = ", ".join(sorted(entidades))
            detalle = f"El archivo no trae localidades de las entidades configuradas ({configuradas})"
            incidencias.append(
                _incidencia(TERRITORIO, Accion.DETENER, Alcance.ARCHIVO, None, None, None, detalle)
            )
            return Lote(leidas, [], incidencias, {})

        claves = localidades["ENTIDAD"] + localidades["MUN"] + localidades["LOC"]
        incidencias.extend(regla_territorios(list(claves.items()), set(claves)))

        filas: list[FilaPlata] = []
        originales: dict[int, dict[str, Any]] = {}
        for numero, registro in localidades.iterrows():
            fila = int(numero)
            originales[fila] = registro.to_dict()
            coordenadas: dict[str, Decimal | None] = {}
            for columna, caja in (("LONGITUD", _LONGITUD), ("LATITUD", _LATITUD)):
                try:
                    valor = dms_a_decimal(registro[columna])
                except CoordenadaIlegible as error:
                    incidencias.append(
                        _incidencia(
                            VALOR_ILEGIBLE,
                            Accion.DETENER,
                            Alcance.REGISTRO,
                            fila,
                            columna,
                            registro[columna],
                            str(error),
                        )
                    )
                    continue
                if valor is not None and not _en_caja(valor, caja):
                    incidencias.append(
                        _incidencia(
                            VALOR_IMPOSIBLE,
                            Accion.DETENER,
                            Alcance.REGISTRO,
                            fila,
                            columna,
                            registro[columna],
                            f"«{columna}» cae fuera de México",
                        )
                    )
                    continue
                coordenadas[columna] = valor
            lectura = convertir(registro["POBTOT"])
            if not lectura.legible:
                incidencias.append(
                    _incidencia(
                        VALOR_ILEGIBLE,
                        Accion.DETENER,
                        Alcance.REGISTRO,
                        fila,
                        "POBTOT",
                        registro["POBTOT"],
                        "Población ilegible",
                    )
                )
            elif lectura.marca == "reservado":
                incidencias.append(
                    _incidencia(
                        DATO_RESERVADO,
                        Accion.MARCAR,
                        Alcance.VALOR,
                        fila,
                        "POBTOT",
                        registro["POBTOT"],
                        "Población reservada por confidencialidad",
                        marca="reservado",
                    )
                )
            longitud, latitud = coordenadas.get("LONGITUD"), coordenadas.get("LATITUD")
            punto = None
            if longitud is not None and latitud is not None:
                x, y = _A_6372.transform(float(longitud), float(latitud))
                punto = (x, y)
            filas.append(
                FilaPlata(
                    fila_origen=fila,
                    cvegeo=str(claves[numero]),
                    valores={
                        "cve_ent": registro["ENTIDAD"],
                        "cve_mun": registro["MUN"],
                        "cve_loc": registro["LOC"],
                        "nom_loc": registro["NOM_LOC"],
                        "longitud": longitud,
                        "latitud": latitud,
                        "pobtot": int(lectura.valor) if lectura.valor is not None else None,
                        "punto": punto,
                    },
                    tabla=TABLA,
                )
            )
        ambito, avisos, de_ambito = _urbana_y_rural(tabla, entidades)
        return Lote(leidas, filas + ambito, incidencias + avisos, originales | de_ambito)

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        from ..orm.plata_tabular import DatoTabular

        tabulares = [f for f in filas if f.tabla == TABLA_TABULAR]
        datos = [
            DatoTabular(
                version_id=version_id,
                carga_id=carga_id,
                cvegeo=str(f.cvegeo),
                fila_origen=f.fila_origen,
                variable=variable,
                valor=valor,
                texto=None,
                dimensiones=f.valores["dimensiones"],
            )
            for f in tabulares
            for variable, valor in f.valores["valores"].items()
        ]
        ids = {d.fila_origen: d.pk for d in DatoTabular.objects.bulk_create(datos, batch_size=5000)}
        return ids | self._guardar_localidades(
            version_id, carga_id, [f for f in filas if f.tabla != TABLA_TABULAR]
        )

    def _guardar_localidades(
        self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]
    ) -> dict[int, int]:
        objetos = []
        for f in filas:
            punto = f.valores["punto"]
            objetos.append(
                LocalidadIter2020(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    cve_ent=f.valores["cve_ent"],
                    cve_mun=f.valores["cve_mun"],
                    cve_loc=f.valores["cve_loc"],
                    nom_loc=f.valores["nom_loc"],
                    longitud=f.valores["longitud"],
                    latitud=f.valores["latitud"],
                    pobtot=f.valores["pobtot"],
                    punto=Point(punto[0], punto[1], srid=6372) if punto else None,
                )
            )
        guardadas = LocalidadIter2020.objects.bulk_create(objetos, batch_size=1000)
        return {f.fila_origen: o.pk for f, o in zip(filas, guardadas, strict=True)}
