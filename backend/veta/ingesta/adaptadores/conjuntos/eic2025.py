"""Procesador de la Encuesta Intercensal 2025, principales resultados (INEGI, conjunto 105).

El archivo nacional trae, por territorio, cinco renglones: valor, error estándar, límites del intervalo de
confianza (90%) y coeficiente de variación. Aquí se juntan en una fila por territorio, solo para la entidad
y sus municipios (CVE_LOC 0000) de `VETA_ENTIDADES`; las localidades de 50 mil y más y el agregado 9997
quedan fuera en E1, que trabaja por municipio.

Reglas (RT-18):
- Columnas de identificación presentes; cada territorio con sus cinco estimadores, sin repetir.
- Valores legibles («NA» es vacío); porcentajes entre 0 y 100; valores, error y CV no negativos; límite
  inferior no mayor que el superior. Lo imposible detiene su territorio.
- CV de 30% o más: el valor pasa con la marca `precision_baja` en su variable (no se oculta).
- Municipio con «*»: censado completo (sin error de muestra); con «**»: muestra insuficiente.
"""

import io
import zipfile
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
from django.conf import settings

from veta.ingesta.dominio.reglas import (
    TERRITORIO,
    VALOR_IMPOSIBLE,
    Accion,
    Alcance,
    Incidencia,
    regla_columnas_faltantes,
    regla_precision_baja,
    regla_territorios,
    regla_valor_ilegible,
    regla_valor_imposible,
)
from veta.ingesta.dominio.valores import convertir
from veta.ingesta.puertos.plata import FilaPlata, Lote

from ..orm.plata_eic2025 import TerritorioEic2025

CONJUNTO_EIC2025 = (
    "F-01",
    "Encuesta Intercensal 2025, principales resultados por localidad de 50 000 y más habitantes",
)
TABLA = "plata.inegi_eic2025_territorio"
MIEMBRO = "conjunto_de_datos/conjunto_datos_eic2025_105.csv"
IDENTIFICACION = ["CVEGEO", "CVE_ENT", "NOM_ENT", "CVE_MUN", "NOM_MUN", "CVE_LOC", "NOM_LOC", "ESTIMADOR"]
ESTIMADORES = {
    "Valor": "valor",
    "Error estándar": "error_estandar",
    "Límite inferior de confianza": "limite_inferior",
    "Límite superior de confianza": "limite_superior",
    "Coeficiente de variación": "cv",
}
_CERO, _CIEN = Decimal(0), Decimal(100)


def _archivo(regla: str, detalle: str, columna: str | None = None) -> Incidencia:
    return Incidencia(regla, Accion.DETENER, Alcance.ARCHIVO, None, columna, None, detalle, None, None)


def _leer_csv(ruta: Path) -> pd.DataFrame:
    with zipfile.ZipFile(ruta) as paquete:
        crudo = paquete.read(MIEMBRO)
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252")
    tabla = pd.read_csv(io.StringIO(texto), dtype=str, keep_default_na=False)
    tabla.index = pd.RangeIndex(2, 2 + len(tabla))  # fila del original (la 1 es el encabezado)
    return tabla


def _nombre_y_marcas(nombre: str) -> tuple[str, bool, bool]:
    limpio = nombre.strip()
    if limpio.endswith("**"):
        return limpio[:-2].strip(), False, True
    if limpio.endswith("*"):
        return limpio[:-1].strip(), True, False
    return limpio, False, False


class ProcesadorEic2025:
    tabla = TABLA
    version = "1"  # súbela si cambia lo que se guarda en plata: la versión se reprocesa (E6)

    def comparables(self, filas: Sequence[FilaPlata]) -> Mapping[tuple[str, str], Decimal]:
        """Valor estimado de cada variable por territorio (cambio brusco contra la versión anterior)."""
        salida: dict[tuple[str, str], Decimal] = {}
        for f in filas:
            for variable, estimadores in (f.valores.get("valores") or {}).items():
                valor = (estimadores or {}).get("valor")
                if valor is not None and f.cvegeo is not None:
                    salida[(f.cvegeo, variable)] = Decimal(valor)
        return salida

    def filas_de_carga(self, carga_id: int) -> Sequence[FilaPlata]:
        return [
            FilaPlata(t.fila_origen, t.cvegeo, {"valores": t.valores}, TABLA)
            for t in TerritorioEic2025.objects.filter(carga_id=carga_id)
        ]

    def leer(self, ruta: Path) -> Lote:
        entidades = {str(e) for e in settings.VETA_ENTIDADES}
        try:
            tabla = _leer_csv(ruta)
        except KeyError:
            return Lote(0, [], [_archivo(VALOR_IMPOSIBLE, f"El paquete no trae {MIEMBRO}")], {})
        leidas = len(tabla)
        faltantes = regla_columnas_faltantes(IDENTIFICACION, list(tabla.columns))
        if faltantes:
            return Lote(leidas, [], faltantes, {})
        variables = [c for c in tabla.columns if c not in IDENTIFICACION]
        propios = tabla[tabla["CVE_ENT"].isin(entidades) & (tabla["CVE_LOC"] == "0000")]
        if propios.empty:
            detalle = f"El archivo no trae las entidades configuradas ({', '.join(sorted(entidades))})"
            return Lote(leidas, [], [_archivo(TERRITORIO, detalle)], {})

        incidencias: list[Incidencia] = []
        llaves = [(int(n), f"{r['CVE_ENT']}{r['CVE_MUN']}:{r['ESTIMADOR']}") for n, r in propios.iterrows()]
        incidencias.extend(regla_territorios(llaves, {llave for _, llave in llaves}))

        filas: list[FilaPlata] = []
        originales: dict[int, dict[str, Any]] = {}
        for (cve_ent, cve_mun), grupo in propios.groupby(["CVE_ENT", "CVE_MUN"], sort=True):
            por_estimador = {r["ESTIMADOR"]: (int(n), r) for n, r in grupo.iterrows()}
            if "Valor" not in por_estimador:
                primera = int(grupo.index[0])
                incidencias.append(
                    Incidencia(
                        VALOR_IMPOSIBLE,
                        Accion.DETENER,
                        Alcance.REGISTRO,
                        primera,
                        "ESTIMADOR",
                        None,
                        f"El territorio {cve_ent}{cve_mun} no trae su renglón de valor",
                        None,
                        None,
                    )
                )
                continue
            fila, renglon_valor = por_estimador["Valor"]
            originales[fila] = {c: renglon_valor[c] for c in IDENTIFICACION}
            desconocidos = set(por_estimador) - set(ESTIMADORES)
            for nombre_estimador in sorted(desconocidos):
                incidencias.append(
                    Incidencia(
                        VALOR_IMPOSIBLE,
                        Accion.DETENER,
                        Alcance.REGISTRO,
                        fila,
                        "ESTIMADOR",
                        nombre_estimador,
                        f"Estimador desconocido «{nombre_estimador}»",
                        None,
                        None,
                    )
                )

            valores: dict[str, dict[str, str | None]] = {}
            for variable in variables:
                decimales: dict[str, Decimal | None] = {}
                for etiqueta, clave in ESTIMADORES.items():
                    texto = por_estimador[etiqueta][1][variable] if etiqueta in por_estimador else ""
                    lectura = convertir(texto)
                    incidencias.extend(regla_valor_ilegible(fila, variable, texto, lectura))
                    decimales[clave] = lectura.valor
                valor = decimales["valor"]
                maximo = _CIEN if variable.startswith("PCN_") else None
                incidencias.extend(regla_valor_imposible(fila, variable, valor, _CERO, maximo))
                for clave in ("error_estandar", "cv"):
                    incidencias.extend(regla_valor_imposible(fila, variable, decimales[clave], _CERO, None))
                inferior, superior = decimales["limite_inferior"], decimales["limite_superior"]
                if inferior is not None and superior is not None and inferior > superior:
                    incidencias.append(
                        Incidencia(
                            VALOR_IMPOSIBLE,
                            Accion.DETENER,
                            Alcance.REGISTRO,
                            fila,
                            variable,
                            f"{inferior} > {superior}",
                            "Límite inferior mayor que el superior",
                            None,
                            None,
                        )
                    )
                incidencias.extend(regla_precision_baja(fila, variable, decimales["cv"]))
                valores[variable] = {k: (str(v) if v is not None else None) for k, v in decimales.items()}

            es_entidad = cve_mun == "000"
            nombre, censo_completo, insuficiente = _nombre_y_marcas(
                renglon_valor["NOM_ENT"] if es_entidad else renglon_valor["NOM_MUN"]
            )
            filas.append(
                FilaPlata(
                    fila_origen=fila,
                    cvegeo=str(cve_ent) if es_entidad else f"{cve_ent}{cve_mun}",
                    valores={
                        "nivel": "entidad" if es_entidad else "municipio",
                        "nombre": nombre,
                        "censo_completo": censo_completo,
                        "muestra_insuficiente": insuficiente,
                        "valores": valores,
                    },
                    tabla=TABLA,
                )
            )
        return Lote(leidas, filas, incidencias, originales)

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        guardadas = TerritorioEic2025.objects.bulk_create(
            [
                TerritorioEic2025(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    nivel=f.valores["nivel"],
                    nombre=f.valores["nombre"],
                    censo_completo=f.valores["censo_completo"],
                    muestra_insuficiente=f.valores["muestra_insuficiente"],
                    valores=f.valores["valores"],
                )
                for f in filas
            ]
        )
        return {f.fila_origen: o.pk for f, o in zip(filas, guardadas, strict=True)}
