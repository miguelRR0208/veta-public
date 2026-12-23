"""Caso de uso: registrar una versión de un archivo aportado (M-08, IC-08; RT-01, RT-02, RT-13).

El orden protege los datos (R1, R4, R9): ficha → conjunto del catálogo → permiso del conjunto → filtro de
columnas con solo los encabezados → y solo entonces el archivo se copia a bronce. Lo rechazado no se
guarda: queda en la bitácora con sus reglas y columnas, nunca con su contenido, y se avisa al operador.

Idempotente por huella: el mismo archivo registrado dos veces es la misma versión, sin evento nuevo.
La huella no va en la bitácora ni en la carga del evento (el detector de datos personales podría confundir
sus dígitos con un teléfono); basta el id de la versión, que la lleva.
"""

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.ingesta.dominio.filtro import filtrar
from veta.ingesta.dominio.reglas import (
    FORMATO_NO_ADMITIDO,
    VALOR_FUERA_CATALOGO,
    Accion,
    Alcance,
    Incidencia,
    regla_campos_personales,
    regla_ficha,
)
from veta.ingesta.puertos.bronce import (
    AlmacenArchivos,
    FormatoNoAdmitido,
    LectorEncabezados,
    RepositorioBronce,
)
from veta.plataforma.aplicacion import operacion as servicios

Transaccion = Callable[[], AbstractContextManager[Any]]
EVENTO_VERSION_CARGADA = "fuente.version_cargada"


class Operacion:
    """Bitácora, eventos y avisos de plataforma; las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        servicios.registrar_en_bitacora(accion, **datos)

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        servicios.emitir_aviso(tipo, mensaje, **datos)


@dataclass(frozen=True)
class ResultadoRegistro:
    estado: str  # registrada, existente o rechazada
    version_id: int | None
    incidencias: tuple[Incidencia, ...]


def _incidencia_archivo(regla: str, detalle: str, columna: str | None = None) -> Incidencia:
    return Incidencia(regla, Accion.DETENER, Alcance.ARCHIVO, None, columna, None, detalle, None, None)


def _rechazar(
    origen: Path, incidencias: list[Incidencia], operacion: Operacion, transaccion: Transaccion
) -> ResultadoRegistro:
    reglas = sorted({i.regla for i in incidencias})
    with transaccion():
        operacion.registrar_en_bitacora(
            "rechazo",
            objeto_tipo="entrada",
            detalle={
                "archivo": origen.name,
                "reglas": reglas,
                "columnas": [i.columna for i in incidencias if i.columna],
            },
        )
        operacion.emitir_aviso(
            "archivo_rechazado",
            f"«{origen.name}» no entró a VETA ({', '.join(reglas)}): {incidencias[0].detalle}",
            referencia_tipo="entrada",
        )
    return ResultadoRegistro("rechazada", None, tuple(incidencias))


def _revisar_columnas(
    origen: Path, lector: LectorEncabezados, campos_permitidos: tuple[str, ...], solo: tuple[str, ...] = ()
) -> list[Incidencia]:
    """`solo` (E13): las tablas que el conjunto declara que se leen; las demás no se abren ni se revisan."""
    try:
        tablas = lector.encabezados(origen, solo) if solo else lector.encabezados(origen)
    except FormatoNoAdmitido as error:
        return [_incidencia_archivo(FORMATO_NO_ADMITIDO, str(error))]
    incidencias: list[Incidencia] = []
    for miembro, columnas in tablas.items():
        resultado = filtrar(columnas, permitido=True, campos_permitidos=campos_permitidos or None)
        for i in regla_campos_personales(resultado):
            incidencias.append(_incidencia_archivo(i.regla, f"{miembro}: {i.detalle}", i.columna))
    return incidencias


def registrar_version(
    origen: Path,
    datos_ficha: Mapping[str, object],
    *,
    obtenido_por: str,
    repo: RepositorioBronce,
    almacen: AlmacenArchivos,
    lector: LectorEncabezados,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
    etag: str | None = None,
    last_modified: datetime | None = None,
) -> ResultadoRegistro:
    """`etag` y `last_modified` los da el servidor cuando el archivo llega por la red (E6); con ellos la
    siguiente revisión pregunta si cambió sin bajarlo."""
    operacion = operacion or Operacion()

    ficha, incidencias = regla_ficha(datos_ficha)
    if ficha is None:
        return _rechazar(origen, incidencias, operacion, transaccion)

    conjunto = repo.buscar_conjunto(ficha.fuente, ficha.conjunto)
    if conjunto is None:
        detalle = f"El conjunto «{ficha.conjunto}» de {ficha.fuente} no está en el catálogo de conjuntos"
        return _rechazar(origen, [_incidencia_archivo(VALOR_FUERA_CATALOGO, detalle)], operacion, transaccion)

    if not conjunto.permitido:
        rechazo = regla_campos_personales(filtrar([], permitido=False, campos_permitidos=None))
        return _rechazar(origen, rechazo, operacion, transaccion)

    personales = _revisar_columnas(origen, lector, conjunto.campos_permitidos, conjunto.tablas)
    if personales:
        return _rechazar(origen, personales, operacion, transaccion)

    archivo = almacen.guardar(origen)
    existente = repo.version_por_huella(archivo.sha256)
    if existente is not None:
        return ResultadoRegistro("existente", existente, ())

    with transaccion():
        version_id = repo.crear_version(
            conjunto_id=conjunto.id,
            archivo=archivo,
            nombre_original=origen.name,
            ficha=ficha,
            obtenido_por=obtenido_por,
            version_anterior_id=repo.ultima_version(conjunto.id),
            etag=etag,
            last_modified=last_modified,
        )
        operacion.registrar_en_bitacora(
            "alta",
            objeto_tipo="bronce.version",
            objeto_id=version_id,
            detalle={"conjunto_id": conjunto.id, "bytes": archivo.bytes},
        )
        operacion.publicar(
            EventoDominio(
                EVENTO_VERSION_CARGADA,
                {"version_id": version_id, "conjunto_id": conjunto.id},
                f"version:{archivo.sha256}",
            )
        )
    return ResultadoRegistro("registrada", version_id, ())
