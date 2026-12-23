"""Procesador del Marco Geoestadístico 2025 (I-005), paquete nacional del INEGI (producto 794551163061).

Lee las capas `00ent` (entidades), `00mun` (municipios) y `00l` (localidades) del integrado, que viene
como ZIP dentro del paquete, sin descomprimir a disco (GDAL `/vsizip/` anidado). Solo trae las entidades
de `VETA_ENTIDADES`: el archivo nacional se guarda completo en bronce y el recorte ocurre aquí (ADR-013).

Reglas (RT-18):
- Proyección: debe coincidir con EPSG:6372 parámetro por parámetro; si no, se detiene el archivo.
- Columnas, formatos de clave y nombre: esquema de Pandera por capa.
- La clave del municipio debe ser la de su entidad más la suya (CVEGEO = CVE_ENT + CVE_MUN).
- Geometría vacía o inválida: se detiene el registro.
- Territorios: cada entidad configurada debe venir, y ninguna clave puede repetirse.
- La capa `00l` (E7, Sesión 2) no trae geometría a plata: solo el ámbito urbano/rural de cada
  localidad, que se guarda en `plata.dato_tabular` (variable `ambito`, dominio cerrado
  `urbana`/`rural`) para llenar `oro.localidad.ambito` al reprocesar. Un ámbito que no es Urbano ni
  Rural detiene el registro: no se adivina.
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa
import pyogrio
from django.conf import settings
from django.contrib.gis.geos import GEOSGeometry
from shapely import to_wkb
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from veta.ingesta.dominio.marco import ambito_00l
from veta.ingesta.dominio.reglas import (
    PROYECCION_INESPERADA,
    VALOR_IMPOSIBLE,
    Accion,
    Alcance,
    Incidencia,
    regla_columnas_faltantes,
    regla_territorios,
)
from veta.ingesta.puertos.plata import FilaPlata, Lote

from ..orm.plata_mg2025 import EntidadMg2025, MunicipioMg2025
from ..orm.plata_tabular import DatoTabular
from .pandera_rt18 import incidencias_de_pandera
from .proyeccion import coincide_con_6372

CONJUNTO_MG2025 = ("F-01", "Marco Geoestadístico 2025, paquete nacional (producto 794551163061)")
INTEGRADO = "mg_2025_integrado.zip"
TABLA_ENTIDAD = "plata.inegi_mg2025_entidad"
TABLA_MUNICIPIO = "plata.inegi_mg2025_municipio"
TABLA_DATO = "plata.dato_tabular"

_NOMBRE = pa.Column(str, pa.Check.str_length(min_value=1))
ESQUEMAS = {
    "00ent": pa.DataFrameSchema(
        {
            "CVEGEO": pa.Column(str, pa.Check.str_matches(r"^\d{2}$")),
            "CVE_ENT": pa.Column(str, pa.Check.str_matches(r"^\d{2}$")),
            "NOMGEO": _NOMBRE,
        }
    ),
    "00mun": pa.DataFrameSchema(
        {
            "CVEGEO": pa.Column(str, pa.Check.str_matches(r"^\d{5}$")),
            "CVE_ENT": pa.Column(str, pa.Check.str_matches(r"^\d{2}$")),
            "CVE_MUN": pa.Column(str, pa.Check.str_matches(r"^\d{3}$")),
            "NOMGEO": _NOMBRE,
        }
    ),
    "00l": pa.DataFrameSchema(
        {
            "CVEGEO": pa.Column(str, pa.Check.str_matches(r"^\d{9}$")),
            "CVE_ENT": pa.Column(str, pa.Check.str_matches(r"^\d{2}$")),
            "CVE_MUN": pa.Column(str, pa.Check.str_matches(r"^\d{3}$")),
            "CVE_LOC": pa.Column(str, pa.Check.str_matches(r"^\d{4}$")),
            "NOMGEO": _NOMBRE,
            "AMBITO": pa.Column(str, pa.Check.str_length(min_value=1)),
        }
    ),
}
TABLAS = {"00ent": TABLA_ENTIDAD, "00mun": TABLA_MUNICIPIO, "00l": TABLA_DATO}


def _archivo(regla: str, detalle: str, columna: str | None = None) -> Incidencia:
    return Incidencia(regla, Accion.DETENER, Alcance.ARCHIVO, None, columna, None, detalle, None, None)


def _registro(fila: int, columna: str, detalle: str, valor: str | None = None) -> Incidencia:
    return Incidencia(
        VALOR_IMPOSIBLE, Accion.DETENER, Alcance.REGISTRO, fila, columna, valor, detalle, None, None
    )


def _entidades() -> list[str]:
    entidades = [str(e) for e in settings.VETA_ENTIDADES]
    invalidas = [e for e in entidades if not re.fullmatch(r"\d{2}", e)]
    if invalidas or not entidades:
        raise ValueError(f"VETA_ENTIDADES debe traer claves de 2 dígitos: {entidades}")
    return entidades


def _multipoligono(geometria: BaseGeometry) -> MultiPolygon:
    return MultiPolygon([geometria]) if isinstance(geometria, Polygon) else geometria


class ProcesadorMarcoGeoestadistico:
    tabla = TABLA_MUNICIPIO

    def leer(self, ruta: Path) -> Lote:
        entidades = _entidades()
        filas: list[FilaPlata] = []
        incidencias: list[Incidencia] = []
        originales: dict[int, dict[str, Any]] = {}
        contador = 0
        for capa, esquema in ESQUEMAS.items():
            fuente = f"/vsizip/{{/vsizip/{ruta}/{INTEGRADO}}}/conjunto_de_datos/{capa}.shp"
            info = pyogrio.read_info(fuente)
            if not coincide_con_6372(info["crs"]):
                incidencias.append(
                    _archivo(
                        PROYECCION_INESPERADA,
                        f"La capa {capa} no está en la proyección del INEGI (EPSG:6372)",
                    )
                )
                continue
            faltantes = regla_columnas_faltantes(list(esquema.columns), list(info["fields"]))
            if faltantes:
                incidencias.extend(faltantes)
                continue
            filtro = ", ".join(f"'{e}'" for e in entidades)
            capa_leida = pyogrio.read_dataframe(fuente, where=f"CVE_ENT IN ({filtro})")
            capa_leida.index = pd.RangeIndex(contador + 1, contador + 1 + len(capa_leida))
            contador += len(capa_leida)

            atributos = pd.DataFrame(capa_leida.drop(columns="geometry")).astype(str)
            incidencias.extend(incidencias_de_pandera(esquema, atributos))
            claves = list(atributos["CVEGEO"].items())
            if capa == "00l":
                # Localidades: sin geometría a plata y sin catálogo previo que comprobar; solo
                # que la clave no se repita y que sea CVE_ENT + CVE_MUN + CVE_LOC.
                if len({c for _, c in claves}) != len(claves):
                    incidencias.append(
                        _archivo(
                            VALOR_IMPOSIBLE,
                            "La capa 00l trae claves de localidad repetidas",
                        )
                    )
                    continue
                for fila, registro in atributos.iterrows():
                    if registro["CVEGEO"] != (
                        registro["CVE_ENT"] + registro["CVE_MUN"] + registro["CVE_LOC"]
                    ):
                        incidencias.append(
                            _registro(
                                int(fila),
                                "CVEGEO",
                                "La clave no es CVE_ENT + CVE_MUN + CVE_LOC",
                                registro["CVEGEO"],
                            )
                        )
                        continue
                    ambito = ambito_00l(registro["AMBITO"])
                    if ambito is None:
                        incidencias.append(
                            _registro(
                                int(fila),
                                "AMBITO",
                                "El ámbito no es Urbano ni Rural",
                                registro["AMBITO"],
                            )
                        )
                        continue
                    filas.append(
                        FilaPlata(
                            fila_origen=int(fila),
                            cvegeo=registro["CVEGEO"],
                            valores={"dimensiones": {}, "valores": {"ambito": ambito}},
                            tabla=TABLA_DATO,
                        )
                    )
                    originales[int(fila)] = {"capa": capa, **registro.to_dict()}
                continue
            esperadas = set(entidades) if capa == "00ent" else {c for _, c in claves}
            incidencias.extend(regla_territorios(claves, esperadas))
            if capa == "00mun":
                for fila, registro in atributos.iterrows():
                    if registro["CVEGEO"] != registro["CVE_ENT"] + registro["CVE_MUN"]:
                        incidencias.append(
                            _registro(
                                int(fila), "CVEGEO", "La clave no es CVE_ENT + CVE_MUN", registro["CVEGEO"]
                            )
                        )

            for fila, geometria in capa_leida.geometry.items():
                if geometria is None or geometria.is_empty or not geometria.is_valid:
                    incidencias.append(_registro(int(fila), "geometry", "Geometría vacía o inválida"))
                    continue
                registro = atributos.loc[fila]
                filas.append(
                    FilaPlata(
                        fila_origen=int(fila),
                        cvegeo=registro["CVEGEO"],
                        valores={
                            "cve_ent": registro["CVE_ENT"],
                            "cve_mun": registro.get("CVE_MUN"),
                            "nomgeo": registro["NOMGEO"],
                            "geom": _multipoligono(geometria),
                        },
                        tabla=TABLAS[capa],
                    )
                )
                originales[int(fila)] = {"capa": capa, **registro.to_dict(), "geometria": "omitida"}
        return Lote(filas_leidas=contador, filas=filas, incidencias=incidencias, originales=originales)

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        entidades = [f for f in filas if f.tabla == TABLA_ENTIDAD]
        municipios = [f for f in filas if f.tabla == TABLA_MUNICIPIO]
        ambitos = [f for f in filas if f.tabla == TABLA_DATO]
        guardadas_dato = DatoTabular.objects.bulk_create(
            [
                DatoTabular(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    variable="ambito",
                    valor=None,
                    texto=str(f.valores["valores"]["ambito"]),
                    dimensiones={},
                )
                for f in ambitos
            ]
        )
        guardadas_ent = EntidadMg2025.objects.bulk_create(
            [
                EntidadMg2025(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    cve_ent=f.valores["cve_ent"],
                    nomgeo=f.valores["nomgeo"],
                    geom=_geos(f.valores["geom"]),
                )
                for f in entidades
            ]
        )
        guardadas_mun = MunicipioMg2025.objects.bulk_create(
            [
                MunicipioMg2025(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    cve_ent=f.valores["cve_ent"],
                    cve_mun=f.valores["cve_mun"],
                    nomgeo=f.valores["nomgeo"],
                    geom=_geos(f.valores["geom"]),
                )
                for f in municipios
            ]
        )
        ids = {f.fila_origen: o.pk for f, o in zip(entidades, guardadas_ent, strict=True)}
        ids.update({f.fila_origen: o.pk for f, o in zip(municipios, guardadas_mun, strict=True)})
        ids.update({f.fila_origen: o.pk for f, o in zip(ambitos, guardadas_dato, strict=True)})
        return ids


def _geos(geometria: BaseGeometry) -> Any:
    """Geometría de Shapely a GEOS de Django, en EPSG:6372 (la proyección ya se comprobó al leer)."""
    return GEOSGeometry(memoryview(to_wkb(geometria)), srid=6372)
