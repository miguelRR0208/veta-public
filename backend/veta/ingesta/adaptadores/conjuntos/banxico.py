"""Procesador de las remesas Banxico, cuadro CE166 del SIE (E7, Sesión 2, I-061).

Lee el sobre `veta-api-1` que deja el revisor (M-02) y guarda una fila por serie y trimestre en
`plata.dato_tabular`, con la variable `dato` y la fecha del trimestre en las dimensiones. La serie
estatal SE29701 es el total de Zacatecas (entidad `32`); las municipales SE43616 a SE43673 van a su
municipio por la equivalencia sembrada.

La serie SE43674 es «No identificado»: las remesas que Banxico no asigna a ningún municipio. No es un
municipio y no se reparte entre ellos (no se inventan datos). Se guarda aparte, en la entidad `32` y
con la variable `dato_no_identificado` (indicador I-098, solo estatal), para que no se mezcle con el
total estatal SE29701, que usa la variable `dato`. No lleva equivalencia: se reconoce por su clave.

Puerta (criterio de aceptación del plan, RT-14): una serie municipal sin equivalencia detiene la
versión entera, nombrando la serie. Nada se asigna por posición ni por el nombre del título: la
equivalencia es la semilla `backend/catalogos/equivalencias_banxico.csv`, cargada a
`oro.equivalencia_clave`.

El mapa serie → clave INEGI se inyecta por constructor (un mapa o un proveedor perezoso que lo
resuelve al procesar). El procesador nunca lee `oro.equivalencia_clave` por su cuenta: esa tabla
es de territorial, e ingesta no importa nada de territorial (contrato de módulos, regla 2). Quien
inyecta el mapa es territorial, al registrar el procesador en su `ready()`; sin mapa inyectado la
versión se detiene en voz alta.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from veta.compartido.equivalencias import SerieSinEquivalencia, exigir_equivalencias
from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.reglas import Accion, Alcance, Incidencia
from veta.ingesta.dominio.respuestas import FORMATO_SOBRE, fecha_banxico, registros
from veta.ingesta.puertos.plata import FilaPlata, Lote

CONJUNTO_REMESAS = ("F-04", "Ingresos por remesas por municipio de Zacatecas (cuadro CE166 del SIE)")
TABLA = "plata.dato_tabular"
VARIABLE = "dato"
# Remesas que Banxico no asigna a ningún municipio: solo estatal (I-098), variable propia.
SERIE_NO_IDENTIFICADO = "SE43674"
VARIABLE_NO_IDENTIFICADO = "dato_no_identificado"
ENTIDAD = "32"


def _archivo(regla: str, detalle: str) -> Incidencia:
    return Incidencia(regla, Accion.DETENER, Alcance.ARCHIVO, None, None, None, detalle, None, None)


class ProcesadorBanxico:
    tabla = TABLA
    version = "banxico-1"

    def __init__(
        self,
        equivalencias: Mapping[str, str] | Callable[[], Mapping[str, str]] | None = None,
    ) -> None:
        # El mapa serie → clave INEGI lo inyecta territorial al registrar el procesador. Sin él
        # no hay de dónde resolver las series: `leer` detiene la versión en voz alta.
        self._equivalencias = equivalencias

    def _resolver_equivalencias(self) -> Mapping[str, str] | None:
        """El mapa inyectado, o None si no se inyectó nada (el proveedor se resuelve perezoso)."""
        if self._equivalencias is None:
            return None
        if callable(self._equivalencias):
            return self._equivalencias()
        return self._equivalencias

    # ----------------------------------------------------------------------------------- lectura
    def leer(self, ruta: Path) -> Lote:
        try:
            contenido = json.loads(ruta.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            return Lote(0, [], [_archivo(reglas.FORMATO_NO_ADMITIDO, f"«{ruta.name}»: {error}")], {})
        if not isinstance(contenido, Mapping) or contenido.get("formato") != FORMATO_SOBRE:
            return Lote(
                0, [], [_archivo(reglas.FORMATO_NO_ADMITIDO, f"«{ruta.name}» no es un sobre veta-api-1")], {}
            )
        series: list[Mapping[str, Any]] = []
        for consulta in contenido.get("consultas") or ():
            series += registros(consulta.get("respuesta"), "bmx.series")
        if not series:
            return Lote(0, [], [_archivo(reglas.FORMATO_NO_ADMITIDO, "El sobre no trae series")], {})
        try:
            equivalencias = self._resolver_equivalencias()
        except Exception as error:
            return Lote(
                0,
                [],
                [
                    _archivo(
                        reglas.FORMATO_NO_ADMITIDO,
                        "No se pudieron resolver las equivalencias serie → municipio: "
                        f"{error}; la versión se detiene",
                    )
                ],
                {},
            )
        if equivalencias is None:
            return Lote(
                0,
                [],
                [
                    _archivo(
                        reglas.FORMATO_NO_ADMITIDO,
                        "ProcesadorBanxico sin equivalencias inyectadas: el mapa serie → clave "
                        "INEGI lo aporta territorial al registrar el procesador; sin él la "
                        "versión se detiene",
                    )
                ],
                {},
            )
        try:
            mapa = exigir_equivalencias(
                [str(s.get("idSerie")) for s in series if str(s.get("idSerie")) != SERIE_NO_IDENTIFICADO],
                equivalencias,
            )
        except SerieSinEquivalencia as error:
            return Lote(0, [], [_archivo(reglas.FORMATO_NO_ADMITIDO, str(error))], {})
        filas: list[FilaPlata] = []
        incidencias: list[Incidencia] = []
        contador = 0
        for serie in series:
            id_serie = str(serie.get("idSerie"))
            no_identificado = id_serie == SERIE_NO_IDENTIFICADO
            cvegeo = ENTIDAD if no_identificado else mapa[id_serie]
            variable = VARIABLE_NO_IDENTIFICADO if no_identificado else VARIABLE
            for dato in serie.get("datos") or ():
                contador += 1
                fecha = fecha_banxico(dato.get("fecha"))
                if fecha is None:
                    incidencias.append(
                        Incidencia(
                            reglas.VALOR_IMPOSIBLE,
                            Accion.DETENER,
                            Alcance.REGISTRO,
                            contador,
                            "fecha",
                            str(dato.get("fecha")),
                            f"La serie {serie.get('idSerie')} trae una fecha que no es dd/mm/aaaa",
                            None,
                            None,
                        )
                    )
                    continue
                texto = dato.get("dato")
                if texto is None or str(texto).strip() == "":
                    # Sin dato publicado: no se inventa un cero; la fila no existe.
                    continue
                try:
                    valor = Decimal(str(texto))
                except InvalidOperation:
                    incidencias.append(
                        Incidencia(
                            reglas.VALOR_IMPOSIBLE,
                            Accion.DETENER,
                            Alcance.REGISTRO,
                            contador,
                            "dato",
                            str(texto),
                            f"La serie {serie.get('idSerie')} trae un dato que no es número",
                            None,
                            None,
                        )
                    )
                    continue
                filas.append(
                    FilaPlata(
                        contador,
                        cvegeo,
                        {"dimensiones": {"fecha": fecha.isoformat()}, "valores": {variable: valor}},
                    )
                )
        return Lote(contador, filas, incidencias, {})

    # ---------------------------------------------------------------------------------- guardado
    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        # Importación tardía: `leer` es puro y se prueba sin Django; solo guardar toca el ORM.
        from ..orm.plata_tabular import DatoTabular

        objetos: list[DatoTabular] = []
        primera: dict[int, int] = {}
        for f in filas:
            for variable, valor in f.valores["valores"].items():
                es_texto = isinstance(valor, str)
                primera.setdefault(f.fila_origen, len(objetos))
                objetos.append(
                    DatoTabular(
                        version_id=version_id,
                        carga_id=carga_id,
                        cvegeo=str(f.cvegeo),
                        fila_origen=f.fila_origen,
                        variable=variable,
                        valor=None if es_texto else valor,
                        texto=valor if es_texto else None,
                        dimensiones=f.valores["dimensiones"],
                    )
                )
        guardados = DatoTabular.objects.bulk_create(objetos, batch_size=5000)
        return {fila: guardados[i].pk for fila, i in primera.items()}

    # ------------------------------------------------------------------------------- comparación
    def comparables(self, filas: Sequence[FilaPlata]) -> Mapping[tuple[str, str], Decimal]:
        """Llave de comparación contra la versión anterior, como el tabular: (cvegeo, variable con
        sus dimensiones). La fecha del trimestre va en el sufijo, así que dos trimestres distintos
        nunca se confunden."""
        salida: dict[tuple[str, str], Decimal] = {}
        for f in filas:
            if f.cvegeo is None:
                continue
            for variable, valor in f.valores["valores"].items():
                if variable in (VARIABLE, VARIABLE_NO_IDENTIFICADO) and isinstance(valor, Decimal):
                    fecha = f.valores["dimensiones"].get("fecha", "")
                    salida[(str(f.cvegeo), f"{variable}|fecha={fecha}")] = valor
        return salida

    def filas_de_carga(self, carga_id: int) -> Sequence[FilaPlata]:
        from ..orm.plata_tabular import DatoTabular

        por_fila: dict[int, FilaPlata] = {}
        for d in DatoTabular.objects.filter(carga_id=carga_id).order_by("fila_origen", "variable"):
            fila = por_fila.setdefault(
                d.fila_origen,
                FilaPlata(d.fila_origen, d.cvegeo, {"dimensiones": d.dimensiones, "valores": {}}),
            )
            fila.valores["valores"][d.variable] = d.valor if d.texto is None else d.texto
        return list(por_fila.values())
