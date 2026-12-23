"""Procesadores del PIBE (F-01, I-020) y de la Memoria Estadística del IMSS (F-03, I-099; cuadro I.1 con el
I.2 como control del total).

E8, sesión 3. Solo existen a nivel estatal: guardan en `plata.dato_tabular` una fila por año en la entidad
(`32`), con la fecha del periodo en las dimensiones (`inicio` y `fecha` para un flujo anual como el valor
agregado; solo `fecha` para un saldo al cierre, como los puestos afiliados). La lectura es pura
(`dominio/estatales.py`); aquí solo se abre el archivo y se guarda. Las entidades salen de
`settings.VETA_ENTIDADES`.
"""

import io
import zipfile
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings

from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.estatales import (
    ESTIMADORES,
    ArchivoInvalido,
    DatoAnual,
    Estimadores,
    leer_imss,
    leer_pibe,
    nombre_pibe,
)
from veta.ingesta.dominio.reglas import Accion, Alcance, Incidencia
from veta.ingesta.puertos.plata import FilaPlata, Lote

CONJUNTO_PIBE = ("F-01", "Producto Interno Bruto por Entidad Federativa (PIBE), Zacatecas")
CONJUNTO_IMSS = ("F-03", "Memoria Estadística del IMSS, cuadro I.1 (puestos de trabajo afiliados por OOAD)")
TABLA = "plata.dato_tabular"
HOJAS_IMSS = ("I.1", "I.2")  # el total y su control


def _detener(detalle: str) -> Lote:
    return Lote(0, [], [Incidencia(reglas.FORMATO_NO_ADMITIDO, Accion.DETENER, Alcance.ARCHIVO, None, None,
                                   None, detalle, None, None)], {})  # fmt: skip


def _filas(datos: Sequence[DatoAnual], cvegeo: str, anual: bool, inicio: int) -> list[FilaPlata]:
    salida = []
    for n, d in enumerate(datos, start=inicio):
        dimensiones = {"fecha": f"{d.anio}-12-31"}
        if anual:
            dimensiones["inicio"] = f"{d.anio}-01-01"
        salida.append(FilaPlata(n, cvegeo, con_estimadores(dimensiones, d.variable, d.valor, d.estimadores)))
    return salida


def con_estimadores(
    dimensiones: Mapping[str, str], variable: str, valor: Decimal | None, estimadores: Estimadores | None
) -> dict[str, Any]:
    """Los `valores` de una fila de plata tabular: sus dimensiones, su variable y, si es encuesta, la
    precisión publicada (E13, sesión 5), que `_PlataEstatal.guardar` escribe en sus columnas."""
    valores: dict[str, Any] = {"dimensiones": dict(dimensiones), "valores": {variable: valor}}
    if estimadores:
        valores["estimadores"] = {variable: dict(estimadores)}
    return valores


def _preliminares(filas: Sequence[FilaPlata], datos: Sequence[DatoAnual]) -> list[Incidencia]:
    """E13, sesión 4: la cifra que el INEGI publica como preliminar («P») pasa con la marca `preliminar` en su
    variable; la marca viaja a oro y a la pantalla. «R» (revisado) no se marca. `filas` sale de `_filas`
    (una por dato, en el mismo orden)."""
    return [
        incidencia
        for fila, dato in zip(filas, datos, strict=True)
        if dato.marca == "P"
        for incidencia in reglas.regla_preliminar(
            fila.fila_origen, dato.variable, f"{dato.anio}: la fuente publica la cifra como preliminar"
        )
    ]


class _PlataEstatal:
    """Guardado, comparación y relectura en `plata.dato_tabular` (como el procesador de Banxico)."""

    tabla = TABLA

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        from ..orm.plata_tabular import DatoTabular

        objetos = [
            DatoTabular(
                version_id=version_id,
                carga_id=carga_id,
                cvegeo=str(f.cvegeo),
                fila_origen=f.fila_origen,
                variable=variable,
                valor=valor,
                texto=None,
                dimensiones=f.valores["dimensiones"],
                **{e: f.valores.get("estimadores", {}).get(variable, {}).get(e) for e in ESTIMADORES},
            )
            for f in filas
            for variable, valor in f.valores["valores"].items()
        ]
        guardados = DatoTabular.objects.bulk_create(objetos, batch_size=5000)
        return {o.fila_origen: o.pk for o in guardados}

    def comparables(self, filas: Sequence[FilaPlata]) -> Mapping[tuple[str, str], Decimal]:
        salida: dict[tuple[str, str], Decimal] = {}
        for f in filas:
            for variable, valor in f.valores["valores"].items():
                if isinstance(valor, Decimal):
                    salida[
                        (str(f.cvegeo), f"{variable}|fecha={f.valores['dimensiones'].get('fecha', '')}")
                    ] = valor
        return salida

    def filas_de_carga(self, carga_id: int) -> Sequence[FilaPlata]:
        from ..orm.plata_tabular import DatoTabular

        return [
            FilaPlata(
                d.fila_origen, d.cvegeo, {"dimensiones": d.dimensiones, "valores": {d.variable: d.valor}}
            )
            for d in DatoTabular.objects.filter(carga_id=carga_id).order_by("fila_origen")
        ]


class ProcesadorPibe(_PlataEstatal):
    version = "pibe-2"  # E13, sesión 4: marca `preliminar` en los años «P»

    def leer(self, ruta: Path) -> Lote:
        try:
            archivo = zipfile.ZipFile(ruta)
        except (zipfile.BadZipFile, OSError) as error:
            return _detener(f"«{ruta.name}» no es un ZIP legible: {error}")
        filas: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        with archivo:
            for cve in settings.VETA_ENTIDADES:
                patron = nombre_pibe(cve)
                miembros = [n for n in archivo.namelist() if patron.search(n)]
                if len(miembros) != 1:
                    return _detener(
                        f"El ZIP trae {len(miembros)} archivos de la entidad {cve} (se espera uno)"
                    )
                try:
                    datos = leer_pibe(archivo.read(miembros[0]).decode("utf-8-sig"))
                except (ArchivoInvalido, UnicodeDecodeError) as error:
                    return _detener(f"{miembros[0]}: {error}")
                nuevas = _filas(datos, cve, anual=True, inicio=len(filas) + 1)
                marcas += _preliminares(nuevas, datos)
                filas += nuevas
        return Lote(len(filas), filas, marcas, {})


class ProcesadorImss(_PlataEstatal):
    version = "imss-3"  # imss-3: el total fuera de control lleva la marca `suma_fuera_tolerancia`

    def leer(self, ruta: Path) -> Lote:
        import openpyxl

        try:
            libro = openpyxl.load_workbook(io.BytesIO(ruta.read_bytes()), read_only=True, data_only=True)
        except Exception as error:  # el archivo puede venir dañado de cualquier forma
            return _detener(f"«{ruta.name}» no es un XLSX legible: {error}")
        faltan = [h for h in HOJAS_IMSS if h not in libro.sheetnames]
        if faltan:
            return _detener(f"«{ruta.name}» no trae las hojas {', '.join(faltan)}")
        i1, i2 = (list(libro[h].iter_rows(values_only=True)) for h in HOJAS_IMSS)
        filas: list[FilaPlata] = []
        marcas: list[Incidencia] = []
        for cve in settings.VETA_ENTIDADES:
            try:
                datos = leer_imss(i1, i2, cve)
            except ArchivoInvalido as error:
                return _detener(str(error))
            nuevas = _filas(datos, cve, anual=False, inicio=len(filas) + 1)
            for fila, dato in zip(nuevas, datos, strict=True):
                if dato.diferencia_control is not None:
                    marcas.append(
                        Incidencia(
                            reglas.SUMA_FUERA_TOLERANCIA,
                            Accion.MARCAR,
                            Alcance.REGISTRO,
                            fila.fila_origen,
                            "puestos_afiliados",
                            str(dato.valor),
                            f"{dato.anio}: el total del cuadro I.1 no coincide con el del I.2 (diferencia "
                            f"{dato.diferencia_control}); se conserva el del I.1",
                            None,
                            reglas.SUMA_FUERA_TOLERANCIA,  # ligada a la variable: viaja a oro
                        )
                    )
            filas += nuevas
        return Lote(len(filas), filas, marcas, {})
