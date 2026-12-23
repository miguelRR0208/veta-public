"""Caso de uso: procesar una versión de bronce a plata (RT-18, ADR-015).

1. Idempotente por versión, versión de reglas y versión del procesador: si ya hay una carga con las tres,
   se devuelve tal cual. Subir `VERSION_REGLAS` o la `version` de un procesador **reprocesa** desde bronce
   (E6): la carga nueva convive con la anterior y, si pasa, queda como la **vigente** de la versión (las
   consultas solo leen la vigente). Si la nueva se detiene, la anterior sigue vigente y la versión no cambia
   de estado.
2. Sin procesador para el conjunto, la versión espera en `recibida` (el comando `procesar_versiones` la
   retoma cuando exista). Si el procesador espera una revisión humana (tablas de un PDF, R7), también.
3. El procesador lee el archivo y aplica sus reglas; se suman las que comparan contra la versión anterior
   (E6): cambio de formato (aviso), ruptura metodológica declarada (marca) y cambio brusco (marca; no se
   calcula a través de una ruptura). El veredicto decide:
   - archivo detenido: nada pasa a plata, la versión queda en `cuarentena` y se avisa al operador;
   - registro detenido: la fila va a la cuarentena con su registro original; las demás pasan (`parcial`);
   - marcas: se guardan ligadas a la fila de plata, para que viajen hasta la pantalla (RF-M1-09).
4. Todo ocurre en una transacción; al final se publica `plata.conjunto_validado` (salvo si se detuvo).
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.ingesta.dominio import reglas
from veta.ingesta.dominio.reglas import VERSION_REGLAS, Accion, Incidencia, resumir
from veta.ingesta.puertos.plata import (
    CargaGuardada,
    LlaveConjunto,
    Lote,
    ProcesadorComparable,
    ProcesadorConjunto,
    ProcesadorConRevision,
    RepositorioPlata,
    VersionInfo,
)
from veta.plataforma.aplicacion import operacion as servicios

Transaccion = Callable[[], AbstractContextManager[Any]]
EVENTO_CONJUNTO_VALIDADO = "plata.conjunto_validado"


class Operacion:
    """Eventos y avisos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        servicios.emitir_aviso(tipo, mensaje, **datos)


FabricaProcesador = Callable[[LlaveConjunto], ProcesadorConjunto | None]


class RegistroProcesadores:
    """Qué procesador lee cada conjunto. Cada conjunto programado registra el suyo al arrancar (E1, E3).

    E6, sesión 3: si un conjunto no tiene procesador propio, la **fábrica** (el procesador tabular genérico)
    lo atiende cuando su `esquema_esperado` lo pide. Agregar una fuente queda en configurarla.
    """

    def __init__(self) -> None:
        self._por_conjunto: dict[LlaveConjunto, ProcesadorConjunto] = {}
        self._fabrica: FabricaProcesador | None = None

    def registrar_fabrica(self, fabrica: FabricaProcesador | None) -> None:
        self._fabrica = fabrica

    def registrar(self, conjunto: LlaveConjunto, procesador: ProcesadorConjunto) -> None:
        self._por_conjunto[conjunto] = procesador

    def quitar(self, conjunto: LlaveConjunto) -> None:
        self._por_conjunto.pop(conjunto, None)

    def obtener(self, conjunto: LlaveConjunto) -> ProcesadorConjunto | None:
        propio = self._por_conjunto.get(conjunto)
        if propio is not None or self._fabrica is None:
            return propio
        return self._fabrica(conjunto)


procesadores = RegistroProcesadores()


@dataclass(frozen=True)
class ResultadoProcesamiento:
    estado: str  # completa, parcial, detenida, existente, sin_procesador o pendiente_revision
    carga: CargaGuardada | None


def version_de(procesador: ProcesadorConjunto) -> str:
    """Versión del procesador (atributo `version`; "1" si no la declara)."""
    return str(getattr(procesador, "version", "1"))


def _contra_la_anterior(
    version: VersionInfo, lote: Lote, procesador: ProcesadorConjunto, repo: RepositorioPlata
) -> list[Incidencia]:
    """Reglas RT-18 que comparan contra la carga vigente de la versión anterior del conjunto (E6)."""
    if version.version_anterior_id is None:
        return []
    anterior_carga = repo.carga_vigente(version.version_anterior_id)
    if anterior_carga is None:
        return []
    incidencias: list[Incidencia] = []
    if anterior_carga.columnas is not None and lote.columnas is not None:
        incidencias += reglas.regla_cambio_formato(anterior_carga.columnas, lote.columnas)

    anterior = repo.leer_version(version.version_anterior_id)
    ruptura = reglas.ruptura_entre(anterior.fecha_corte, version.fecha_corte, version.rupturas)
    if ruptura is not None:
        return incidencias + reglas.regla_ruptura([f.fila_origen for f in lote.filas], ruptura)

    if isinstance(procesador, ProcesadorComparable):
        fila_de = {f.cvegeo: f.fila_origen for f in lote.filas if f.cvegeo is not None}
        base = version.base_minima_cambio
        incidencias += reglas.regla_cambio_brusco(
            procesador.comparables(procesador.filas_de_carga(anterior_carga.id)),
            procesador.comparables(lote.filas),
            fila_de,
            umbral=version.umbral_cambio_brusco or reglas.UMBRAL_CAMBIO_BRUSCO,
            base_minima=base if base is not None else reglas.BASE_MINIMA_CAMBIO,
        )
    return incidencias


def _detalle_marca(incidencias: Sequence[Incidencia], fila: int, columna: str | None, tipo: str) -> str:
    return next(
        (i.detalle for i in incidencias if i.fila == fila and i.columna == columna and i.marca == tipo),
        tipo,
    )


def procesar_version(
    version_id: int,
    *,
    repo: RepositorioPlata,
    procesadores: RegistroProcesadores,
    raiz_bronce: Path,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
    regla_version: str = VERSION_REGLAS,
) -> ResultadoProcesamiento:
    operacion = operacion or Operacion()
    version = repo.leer_version(version_id)
    procesador = procesadores.obtener(version.conjunto)
    if procesador is None:
        return ResultadoProcesamiento("sin_procesador", None)
    if isinstance(procesador, ProcesadorConRevision) and procesador.pendiente(version_id):
        # R7: lo extraído de un PDF espera la revisión de una persona; se procesa al terminarla.
        return ResultadoProcesamiento("pendiente_revision", None)
    procesador_version = version_de(procesador)
    existente = repo.carga_existente(version_id, regla_version, procesador_version)
    if existente is not None:
        return ResultadoProcesamiento("existente", existente)
    habia_vigente = repo.carga_vigente(version_id) is not None

    lote = procesador.leer(raiz_bronce / version.ruta)
    incidencias = list(lote.incidencias) + _contra_la_anterior(version, lote, procesador, repo)
    veredicto = resumir(incidencias)

    with transaccion():
        carga_id = repo.iniciar_carga(version_id, regla_version, procesador_version, lote.columnas)
        ids_validacion = repo.guardar_validaciones(carga_id, incidencias)
        for aviso in veredicto.avisos:
            if aviso.regla == reglas.CAMBIO_FORMATO:
                operacion.emitir_aviso(
                    "cambio_formato",
                    f"Versión {version_id}: {aviso.detalle}",
                    referencia_tipo="bronce.version",
                    referencia_id=version_id,
                )

        if veredicto.archivo_detenido:
            carga = repo.cerrar_carga(
                carga_id, estado="detenida", leidas=lote.filas_leidas, cargadas=0, detenidas=0
            )
            if not habia_vigente:
                repo.cambiar_estado_version(version_id, "cuarentena")
            primera = next(i for i in incidencias if i.accion is Accion.DETENER)
            sigue = " (sigue vigente la carga anterior)" if habia_vigente else ""
            operacion.emitir_aviso(
                "carga_detenida",
                f"La versión {version_id} no pasó a plata ({primera.regla}): {primera.detalle}{sigue}",
                referencia_tipo="bronce.version",
                referencia_id=version_id,
            )
            return ResultadoProcesamiento("detenida", carga)

        for incidencia, validacion_id in zip(incidencias, ids_validacion, strict=True):
            if incidencia.accion is Accion.DETENER and incidencia.fila in veredicto.filas_detenidas:
                repo.poner_en_cuarentena(validacion_id, dict(lote.originales.get(incidencia.fila, {})))

        validas = [f for f in lote.filas if f.fila_origen not in veredicto.filas_detenidas]
        ids_fila = procesador.guardar(version_id, carga_id, validas)
        tabla_de = {f.fila_origen: f.tabla or procesador.tabla for f in lote.filas}
        for (fila, columna), tipos in veredicto.marcas.items():
            if fila is None or fila not in ids_fila:
                continue
            for tipo in tipos:
                detalle = _detalle_marca(incidencias, fila, columna, tipo)
                repo.marcar(carga_id, tabla_de[fila], ids_fila[fila], columna, tipo, detalle)

        detenidas = len({f.fila_origen for f in lote.filas} & veredicto.filas_detenidas)
        estado = "parcial" if detenidas else "completa"
        # Cerrar una carga completa o parcial la deja como la vigente de su versión.
        carga = repo.cerrar_carga(
            carga_id, estado=estado, leidas=lote.filas_leidas, cargadas=len(validas), detenidas=detenidas
        )
        repo.cambiar_estado_version(version_id, "procesada")
        operacion.publicar(
            EventoDominio(
                EVENTO_CONJUNTO_VALIDADO,
                {
                    "version_id": version_id,
                    "carga_id": carga_id,
                    "conjunto_id": version.conjunto_id,
                    "estado": estado,
                },
                f"carga:{carga_id}",
            )
        )
    return ResultadoProcesamiento(estado, carga)
