"""Procesador del marco geográfico electoral simplificado del INE (`mgs_32`, I-135), capa de secciones.

El operador sube la carpeta `mgs_32` comprimida en ZIP. Solo se lee `SECCION.shp` (en cualquier carpeta del
ZIP), sin descomprimir a disco, y solo las entidades de `VETA_ENTIDADES`. Los distritos no se leen: sus
polígonos son la unión de sus secciones.

Reglas (RT-18):
- ZIP sin `SECCION.shp` o capa sin proyección declarada: se detiene el archivo.
- Columnas: entidad, distritos, municipio, sección y tipo, enteros positivos (Pandera); un valor que no lo es
  detiene su registro.
- Sección repetida en la misma entidad: se detiene el archivo (la cartografía estaría mal).
- Geometría vacía o inválida: se detiene el registro.
La geometría se reproyecta a EPSG:6372 (el INE publica en UTM 13 norte, EPSG:32613).
"""

import re
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa
import pyogrio

from veta.ingesta.dominio.reglas import (
    FORMATO_NO_ADMITIDO,
    PROYECCION_INESPERADA,
    regla_columnas_faltantes,
    regla_territorios,
)
from veta.ingesta.puertos.plata import FilaPlata, Lote

from ..orm.plata_ine import SeccionIne
from .mg2025 import _archivo, _entidades, _geos, _multipoligono, _registro
from .pandera_rt18 import incidencias_de_pandera

CONJUNTO_MGS_SECCION = (
    "F-18",
    "Marco geográfico electoral simplificado de Zacatecas (mgs_32), capa de secciones",
)
TABLA = "plata.ine_seccion"
COLUMNAS = ("entidad", "distrito_f", "distrito_l", "municipio", "seccion", "tipo")
_ENTERO_POSITIVO = pa.Column(str, pa.Check.str_matches(r"^[1-9]\d*$"))
ESQUEMA = pa.DataFrameSchema({c: _ENTERO_POSITIVO for c in COLUMNAS})
_CAPA = re.compile(r"(^|/)seccion\.shp$", re.IGNORECASE)


def _miembro(ruta: Path) -> str | None:
    with zipfile.ZipFile(ruta) as archivo:
        return next((n for n in archivo.namelist() if _CAPA.search(n)), None)


def _detenido(regla: str, detalle: str) -> Lote:
    return Lote(filas_leidas=0, filas=[], incidencias=[_archivo(regla, detalle)], originales={})


class ProcesadorSeccionesIne:
    tabla = TABLA

    def leer(self, ruta: Path) -> Lote:
        entidades = {e.zfill(2) for e in _entidades()}
        miembro = _miembro(ruta)
        if miembro is None:
            return _detenido(FORMATO_NO_ADMITIDO, "El ZIP no trae la capa de secciones (SECCION.shp)")
        fuente = f"/vsizip/{ruta}/{miembro}"
        info = pyogrio.read_info(fuente)
        if not info["crs"]:
            return _detenido(PROYECCION_INESPERADA, "La capa de secciones no declara su proyección")
        faltantes = regla_columnas_faltantes(COLUMNAS, list(info["fields"]))
        if faltantes:
            return Lote(filas_leidas=0, filas=[], incidencias=faltantes, originales={})

        capa = pyogrio.read_dataframe(fuente, columns=list(COLUMNAS))
        capa = capa[capa["entidad"].astype(str).str.zfill(2).isin(entidades)]
        capa.index = pd.RangeIndex(1, len(capa) + 1)
        capa = capa.to_crs(6372)
        atributos = pd.DataFrame(capa.drop(columns="geometry")).astype(str)

        incidencias = incidencias_de_pandera(ESQUEMA, atributos)
        claves = [(int(f), f"{r['entidad'].zfill(2)}-{r['seccion']}") for f, r in atributos.iterrows()]
        incidencias.extend(regla_territorios(claves, set()))
        con_falla = {i.fila for i in incidencias if i.fila is not None}

        filas: list[FilaPlata] = []
        originales: dict[int, dict[str, Any]] = {}
        for fila, geometria in capa.geometry.items():
            numero = int(fila)
            registro = atributos.loc[fila]
            originales[numero] = {**registro.to_dict(), "geometria": "omitida"}
            if geometria is None or geometria.is_empty or not geometria.is_valid:
                incidencias.append(_registro(numero, "geometry", "Geometría vacía o inválida"))
                continue
            if numero in con_falla:
                continue
            cve_ent, cve_mun = registro["entidad"].zfill(2), registro["municipio"].zfill(3)
            filas.append(
                FilaPlata(
                    fila_origen=numero,
                    cvegeo=cve_ent + cve_mun,
                    valores={
                        "cve_ent": cve_ent,
                        "cve_mun": cve_mun,
                        "seccion": int(registro["seccion"]),
                        "distrito_federal": int(registro["distrito_f"]),
                        "distrito_local": int(registro["distrito_l"]),
                        "tipo_ine": registro["tipo"],
                        "geom": _multipoligono(geometria),
                    },
                    tabla=TABLA,
                )
            )
        return Lote(filas_leidas=len(capa), filas=filas, incidencias=incidencias, originales=originales)

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        guardadas = SeccionIne.objects.bulk_create(
            [
                SeccionIne(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    cve_ent=f.valores["cve_ent"],
                    cve_mun=f.valores["cve_mun"],
                    seccion=f.valores["seccion"],
                    distrito_federal=f.valores["distrito_federal"],
                    distrito_local=f.valores["distrito_local"],
                    tipo_ine=f.valores["tipo_ine"],
                    geom=_geos(f.valores["geom"]),
                )
                for f in filas
            ]
        )
        return {f.fila_origen: o.pk for f, o in zip(filas, guardadas, strict=True)}
