"""Procesador de la lista nominal por sección y sexo del DERFE (INE, datos abiertos, corte 3 jul 2025; I-133).

`DatosAbiertos-derfe-pdln_edms_sexo_20250703.xlsx`: una hoja con el encabezado en la fila 1, la fila de
residentes en el extranjero (sección 0), una fila por sección y una fila final «TOTALES».

Solo se leen las columnas de `campos_permitidos` (RT-13): entidad, distrito, municipio, sección y la lista
nominal por sexo. Las de padrón vienen en el archivo, pero nunca se leen (R1, decisión del 4 nov). Solo se
guardan las entidades de `VETA_ENTIDADES`.

Reglas (RT-18):
- Falta una columna de entidad, sección o lista nominal: se detiene el archivo.
- La fila «TOTALES» se salta sin contarla.
- Un valor que no es un entero no negativo: se detiene el registro.
- La lista nominal no es la suma por sexo: pasa con la marca `suma_fuera_tolerancia`.
- Sección repetida: si es copia idéntica, se detienen sus copias; si su contenido es distinto, pasa con la
  marca `identificador_repetido` (misma regla que los cómputos).
"""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from django.conf import settings

from veta.ingesta.dominio.reglas import (
    FORMATO_NO_ADMITIDO,
    VALOR_IMPOSIBLE,
    Incidencia,
    regla_columnas_faltantes,
    regla_suma_fuera_tolerancia,
)
from veta.ingesta.puertos.bronce import FormatoNoAdmitido
from veta.ingesta.puertos.plata import FilaPlata, Lote

from ..archivos.xlsx import hojas
from ..orm.plata_derfe import ListaNominalSeccionIne
from .ieez import _como_texto, _Lector, _registro, _texto, campos_permitidos, entero

CONJUNTO_LISTA_NOMINAL = (
    "F-18",
    "Lista nominal por sección y sexo (DERFE, datos abiertos, corte 3 jul 2025)",
)
TABLA = "plata.ine_lista_nominal_seccion"
REQUERIDAS = (
    "CLAVE ENTIDAD",
    "SECCION",
    "LISTA HOMBRES",
    "LISTA MUJERES",
    "LISTA NO BINARIO",
    "LISTA NOMINAL",
)
_TOTALES = "totales"


class ProcesadorListaNominal:
    tabla = TABLA

    def __init__(self, permitidas: Callable[[], Sequence[str]] | None = None) -> None:
        self._permitidas = permitidas or (lambda: campos_permitidos(CONJUNTO_LISTA_NOMINAL))

    def leer(self, ruta: Path) -> Lote:
        lector = _Lector()
        permitidas = set(self._permitidas())
        entidades = {str(e) for e in settings.VETA_ENTIDADES}
        try:
            for hoja in hojas(ruta):
                faltantes = regla_columnas_faltantes(REQUERIDAS, hoja.encabezados)
                if faltantes:
                    return Lote(lector.leidas, [], faltantes, {})
                posiciones = {c: i for i, c in enumerate(hoja.encabezados) if c in permitidas}
                for numero, valores in hoja.filas:
                    celdas = {c: valores[i] if i < len(valores) else None for c, i in posiciones.items()}
                    entidad = _texto(celdas.get("CLAVE ENTIDAD"))
                    if entidad is None or entidad.lower() == _TOTALES:
                        continue
                    cve_ent = entidad.zfill(2) if entidad.isdigit() else entidad
                    if cve_ent not in entidades:
                        continue
                    lector.leidas += 1
                    lector.originales[numero] = {"hoja": hoja.nombre, "fila": numero, **_como_texto(celdas)}
                    self._leer_fila(lector, numero, cve_ent, celdas)
        except FormatoNoAdmitido as error:
            return lector.detenido(FORMATO_NO_ADMITIDO, str(error))
        return lector.lote()

    def _leer_fila(self, lector: _Lector, fila: int, cve_ent: str, celdas: Mapping[str, object]) -> None:
        incidencias: list[Incidencia] = []

        def numero_de(columna: str) -> int | None:
            valor, propias = entero(fila, columna, celdas.get(columna))
            incidencias.extend(propias)
            return valor

        seccion = numero_de("SECCION")
        hombres = numero_de("LISTA HOMBRES")
        mujeres = numero_de("LISTA MUJERES")
        no_binario = numero_de("LISTA NO BINARIO")
        total = numero_de("LISTA NOMINAL")
        distrito = numero_de("CLAVE DISTRITO")
        municipio = numero_de("CLAVE MUNICIPIO")
        if total is None and not incidencias:
            sin_lista = "La sección no trae lista nominal"
            incidencias.append(_registro(VALOR_IMPOSIBLE, fila, "LISTA NOMINAL", sin_lista))
        if total is not None and not incidencias:
            partes = (hombres or 0) + (mujeres or 0) + (no_binario or 0)
            incidencias.extend(regla_suma_fuera_tolerancia(fila, "LISTA NOMINAL", partes, total))

        lector.incidencias.extend(incidencias)
        lector.claves.append(
            (
                fila,
                f"{cve_ent}, sección {seccion}",
                (hombres, mujeres, no_binario, total, distrito, municipio),
            )
        )
        lector.filas.append(
            FilaPlata(
                fila_origen=fila,
                cvegeo=cve_ent,
                valores={
                    "cve_ent": cve_ent,
                    "seccion": seccion or None,  # 0 = residentes en el extranjero
                    "distrito_federal": distrito or None,
                    "cve_mun_ine": municipio or None,
                    "hombres": hombres,
                    "mujeres": mujeres,
                    "no_binario": no_binario,
                    "total": total,
                },
                tabla=TABLA,
            )
        )

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        guardadas = ListaNominalSeccionIne.objects.bulk_create(
            [
                ListaNominalSeccionIne(
                    version_id=version_id,
                    carga_id=carga_id,
                    cvegeo=str(f.cvegeo),
                    fila_origen=f.fila_origen,
                    **f.valores,
                )
                for f in filas
            ],
            batch_size=1000,
        )
        return {f.fila_origen: o.pk for f, o in zip(filas, guardadas, strict=True)}
