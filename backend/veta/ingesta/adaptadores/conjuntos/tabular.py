"""Procesador tabular genérico (E6, sesión 3): atiende a todo conjunto sin procesador propio cuyo
`esquema_esperado` diga `"procesador": "tabular"` (ver `dominio/tabular.py`).

Lee CSV (UTF-8 o cp1252), xlsx (la hoja del esquema o la primera), el sobre `veta-api-1` de las API con
registros planos (DataStore) y las tablas **aprobadas** de un PDF (M-05, R7: mientras quede una pendiente, la
versión espera). Guarda en `plata.dato_tabular` una fila por variable. Su versión incluye la huella del
esquema: si el operador cambia el esquema, `procesar_versiones --reprocesar` vuelve a leer desde bronce.
"""

import csv
import hashlib
import io
import json
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings

from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.pdf import ESTADO_APROBADA, ESTADO_PENDIENTE, encabezado_y_filas, fila_origen
from veta.ingesta.dominio.reglas import Accion, Alcance, Incidencia
from veta.ingesta.dominio.respuestas import FORMATO_SOBRE, registros
from veta.ingesta.dominio.tabular import (
    EsquemaTabular,
    FilaTabular,
    ResultadoTabular,
    clave_comparable,
    leer_esquema,
    procesar_filas,
)
from veta.ingesta.puertos.bronce import FormatoNoAdmitido
from veta.ingesta.puertos.plata import FilaPlata, LlaveConjunto, Lote

from ..archivos.xlsx import colapsar, hojas
from ..orm.bronce import Conjunto, Version
from ..orm.plata_tabular import DatoTabular
from ..orm.seguimiento import TablaPdf

TABLA = "plata.dato_tabular"


def _archivo(regla: str, detalle: str) -> Incidencia:
    return Incidencia(regla, Accion.DETENER, Alcance.ARCHIVO, None, None, None, detalle, None, None)


def _decodificar(crudo: bytes) -> str:
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            return crudo.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise FormatoNoAdmitido("El CSV no está en UTF-8 ni en cp1252")


def _filas_csv(ruta: Path) -> tuple[list[str], list[tuple[int, list[str]]]]:
    lector = csv.reader(io.StringIO(_decodificar(ruta.read_bytes()), newline=""))
    encabezado = [c.strip() for c in next(lector, [])]
    return encabezado, [(numero, fila) for numero, fila in enumerate(lector, start=2)]


def _filas_xlsx(ruta: Path, hoja: str | None) -> tuple[list[str], list[tuple[int, list[str]]]]:
    for leida in hojas(ruta):
        if hoja is None or leida.nombre == hoja:
            return leida.encabezados, [(n, [colapsar(c) for c in fila]) for n, fila in leida.filas]
    raise FormatoNoAdmitido(f"«{ruta.name}» no trae la hoja «{hoja}»")


def _texto(valor: Any) -> str:
    return "" if valor is None else str(valor)


def _filas_sobre(ruta: Path) -> tuple[list[str], list[tuple[int, list[str]]]]:
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise FormatoNoAdmitido(f"«{ruta.name}»: {error}") from error
    if not isinstance(contenido, Mapping) or contenido.get("formato") != FORMATO_SOBRE:
        raise FormatoNoAdmitido(f"«{ruta.name}» no es un sobre veta-api-1")
    filas: list[Mapping[str, Any]] = []
    for ruta_registros in contenido.get("rutas_registros") or ():
        for consulta in contenido.get("consultas") or ():
            filas += registros(consulta.get("respuesta"), str(ruta_registros))
    encabezado = list(dict.fromkeys(str(k) for f in filas for k in f))
    return encabezado, [(n, [_texto(f.get(c)) for c in encabezado]) for n, f in enumerate(filas, start=1)]


def _version_de_ruta(ruta: Path) -> int | None:
    """Las versiones viven en bronce como `<aa>/<sha256><ext>`: la huella identifica la versión."""
    return Version.objects.filter(sha256=ruta.name[:64]).values_list("pk", flat=True).first()


class ProcesadorTabular:
    tabla = TABLA

    def __init__(self, esquema: EsquemaTabular, huella_esquema: str) -> None:
        self.esquema = esquema
        self.version = f"tabular-1:{huella_esquema}"

    # ------------------------------------------------------------------------------- revisión (R7)
    def pendiente(self, version_id: int) -> bool:
        ruta = Version.objects.filter(pk=version_id).values_list("ruta", flat=True).first() or ""
        if not ruta.lower().endswith(".pdf"):
            return False
        estados = set(TablaPdf.objects.filter(version_id=version_id).values_list("estado_id", flat=True))
        return not estados or ESTADO_PENDIENTE in estados

    # --------------------------------------------------------------------------------------- lectura
    def _resultado_pdf(self, ruta: Path) -> tuple[ResultadoTabular, list[str]]:
        version_id = _version_de_ruta(ruta)
        if version_id is None:
            raise FormatoNoAdmitido(f"«{ruta.name}» no es una versión de bronce")
        aprobadas = TablaPdf.objects.filter(version_id=version_id, estado_id=ESTADO_APROBADA)
        entidades = [str(e) for e in settings.VETA_ENTIDADES]
        total = ResultadoTabular([], [], {}, 0, 0)
        columnas: list[str] = []
        for t in aprobadas.order_by("pagina", "indice"):
            encabezado, filas = encabezado_y_filas(t.celdas, t.filas_encabezado)
            columnas += [c for c in encabezado if c not in columnas]
            numeradas = [(fila_origen(t.pagina, t.indice, n), f) for n, f in enumerate(filas, start=1)]
            parcial = procesar_filas(self.esquema, encabezado, numeradas, entidades)
            total = ResultadoTabular(
                total.filas + parcial.filas,
                total.incidencias + parcial.incidencias,
                {**total.originales, **parcial.originales},
                total.leidas + parcial.leidas,
                total.omitidas_sin_clave + parcial.omitidas_sin_clave,
            )
        return total, columnas

    def leer(self, ruta: Path) -> Lote:
        extension = ruta.suffix.lower()
        try:
            if extension == ".pdf":
                resultado, columnas = self._resultado_pdf(ruta)
            else:
                if extension == ".csv":
                    encabezado, filas = _filas_csv(ruta)
                elif extension == ".xlsx":
                    encabezado, filas = _filas_xlsx(ruta, self.esquema.hoja)
                elif extension == ".json":
                    encabezado, filas = _filas_sobre(ruta)
                else:
                    raise FormatoNoAdmitido(f"El procesador tabular no lee «{extension or 'sin extensión'}»")
                resultado = procesar_filas(
                    self.esquema, encabezado, filas, [str(e) for e in settings.VETA_ENTIDADES]
                )
                columnas = list(encabezado)
        except FormatoNoAdmitido as error:
            return Lote(0, [], [_archivo(reglas.FORMATO_NO_ADMITIDO, str(error))], {})
        filas_plata = [self._a_plata(f) for f in resultado.filas]
        return Lote(
            resultado.leidas,
            filas_plata,
            resultado.incidencias,
            resultado.originales,
            columnas=tuple(columnas),
        )

    def leer_registros(self, registros: Mapping[int, Mapping[str, str]]) -> Lote:
        """Vuelve a validar registros sueltos (corrección a mano desde la cuarentena, UI-11)."""
        encabezado = list(dict.fromkeys(str(c) for r in registros.values() for c in r))
        filas = [(n, [_texto(r.get(c)) for c in encabezado]) for n, r in sorted(registros.items())]
        resultado = procesar_filas(self.esquema, encabezado, filas, [str(e) for e in settings.VETA_ENTIDADES])
        return Lote(
            resultado.leidas,
            [self._a_plata(f) for f in resultado.filas],
            resultado.incidencias,
            resultado.originales,
            columnas=tuple(encabezado),
        )

    @staticmethod
    def _a_plata(fila: FilaTabular) -> FilaPlata:
        return FilaPlata(
            fila.fila_origen,
            fila.cvegeo,
            {"dimensiones": dict(fila.dimensiones), "valores": dict(fila.valores)},
        )

    # ------------------------------------------------------------------------------- comparación
    def comparables(self, filas: Sequence[FilaPlata]) -> Mapping[tuple[str, str], Decimal]:
        salida: dict[tuple[str, str], Decimal] = {}
        numericas = {c.variable for c in self.esquema.columnas if c.tipo == "numero"}
        for f in filas:
            if f.cvegeo is None:
                continue
            fila = FilaTabular(f.fila_origen, f.cvegeo, f.valores["dimensiones"], f.valores["valores"])
            for variable, valor in fila.valores.items():
                if variable in numericas and isinstance(valor, Decimal):
                    salida[clave_comparable(fila, variable)] = valor
        return salida

    def filas_de_carga(self, carga_id: int) -> Sequence[FilaPlata]:
        por_fila: dict[int, FilaPlata] = {}
        for d in DatoTabular.objects.filter(carga_id=carga_id).order_by("fila_origen", "variable"):
            fila = por_fila.setdefault(
                d.fila_origen,
                FilaPlata(d.fila_origen, d.cvegeo, {"dimensiones": d.dimensiones, "valores": {}}),
            )
            fila.valores["valores"][d.variable] = d.valor if d.texto is None else d.texto
        return list(por_fila.values())

    # --------------------------------------------------------------------------------------- guardado
    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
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


class ProcesadorEsquemaInvalido:
    """El esquema pide el procesador genérico pero está mal escrito: la versión se detiene y se avisa."""

    tabla = TABLA

    def __init__(self, errores: Iterable[str], huella_esquema: str) -> None:
        self.errores = list(errores)
        self.version = f"tabular-1:{huella_esquema}"

    def leer(self, ruta: Path) -> Lote:
        detalle = "El esquema esperado del conjunto tiene errores: " + "; ".join(self.errores)
        return Lote(0, [], [_archivo(reglas.FORMATO_NO_ADMITIDO, detalle)], {})

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        return {}


def huella_de_esquema(esquema: Any) -> str:
    texto = json.dumps(esquema, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]


def fabrica_tabular(llave: LlaveConjunto) -> ProcesadorTabular | ProcesadorEsquemaInvalido | None:
    """Procesador para un conjunto sin procesador propio, según su `esquema_esperado` (o `None`)."""
    fuente, nombre = llave
    datos = (
        Conjunto.objects.filter(fuente__clave=fuente, nombre=nombre)
        .values_list("esquema_esperado", flat=True)
        .first()
    )
    esquema, errores = leer_esquema(datos)
    if errores:
        return ProcesadorEsquemaInvalido(errores, huella_de_esquema(datos))
    if esquema is None:
        return None
    return ProcesadorTabular(esquema, huella_de_esquema(datos))
