"""Caso de uso: importar los eventos del paquete de discurso (tabla 6, RF-M2-01, RF-M3-11; ADR-015, ADR-026).

Corre cuando `entorno` publica `discurso.documentos_importados`: así los documentos que respaldan cada
evento ya existen. Lee el mismo paquete por ingesta, valida los eventos (RT-18), los sincroniza con
oro, registra su propia carga (única por versión y reglas) y publica `gira.eventos_importados` para
quien sigue en la cadena (hallazgos). `gira` no llama a `entorno`: los dos escuchan eventos y nunca se
importan.
"""

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Any

from veta.compartido.alcance_paquete import AlcanceInvalido, leer_alcance
from veta.compartido.eventos import EventoDominio
from veta.gira.dominio.eventos import MIEMBRO, ActorEvento, Problema, faltantes, validar
from veta.gira.puertos.eventos import RepositorioEventos
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna, ResultadoCargaExterna
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, PaqueteLeido
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo

VERSION_REGLAS = "eventos-2026.12.1"  # retiro por alcance del paquete (4 dic 2026)
EVENTO_EVENTOS_IMPORTADOS = "gira.eventos_importados"

Transaccion = Callable[[], AbstractContextManager[Any]]


@dataclass(frozen=True)
class Piezas:
    """Lo que el caso de uso necesita de ingesta, plataforma y la base (las pruebas ponen falsos)."""

    carga_existente: Callable[[int, str], ResultadoCargaExterna | None]
    leer_paquete: Callable[[int], PaqueteLeido]
    catalogo: Callable[[], Mapping[str, ActorDelCatalogo]]
    registrar_carga: Callable[..., ResultadoCargaExterna]
    publicar: Callable[[EventoDominio], Any]
    repo: RepositorioEventos


@dataclass(frozen=True)
class ResultadoImportacion:
    estado: str  # completa, parcial o detenida
    carga_id: int
    filas_leidas: int
    filas_cargadas: int
    filas_detenidas: int
    repetida: bool = False


def _incidencia(p: Problema) -> IncidenciaExterna:
    return IncidenciaExterna(
        regla=p.regla,
        detalle=p.detalle,
        accion=p.accion,
        alcance=p.alcance,
        miembro=p.miembro,
        fila=p.fila,
        columna=p.columna,
        valor_leido=p.valor,
        registro=p.registro,
    )


def _detener_archivo(
    piezas: Piezas, version_id: int, incidencias: list[IncidenciaExterna]
) -> ResultadoImportacion:
    carga = piezas.registrar_carga(
        version_id, VERSION_REGLAS, filas_leidas=0, filas_cargadas=0, incidencias=incidencias
    )
    return ResultadoImportacion(carga.estado, carga.id, carga.filas_leidas, 0, 0)


def importar_eventos(
    version_id: int,
    *,
    entidades: tuple[str, ...],
    piezas: Piezas,
    transaccion: Transaccion = nullcontext,
) -> ResultadoImportacion:
    previa = piezas.carga_existente(version_id, VERSION_REGLAS)
    if previa is not None:
        return ResultadoImportacion(
            previa.estado, previa.id, previa.filas_leidas, previa.filas_cargadas, previa.filas_detenidas, True
        )

    with transaccion():
        try:
            paquete = piezas.leer_paquete(version_id)
        except PaqueteInvalido as error:
            return _detener_archivo(
                piezas, version_id, [IncidenciaExterna("formato_no_admitido", str(error), alcance="archivo")]
            )
        faltas = faltantes(paquete.tablas)
        if faltas:
            return _detener_archivo(
                piezas,
                version_id,
                [
                    IncidenciaExterna(
                        "columna_faltante",
                        f"Falta la tabla {miembro}" if columna is None else f"Falta la columna «{columna}»",
                        alcance="archivo",
                        miembro=miembro,
                        columna=columna,
                    )
                    for miembro, columna in faltas
                ],
            )

        doc_ids = {f["doc_id"] for f in paquete.tablas["tablas/documentos.csv"]}
        try:
            # Solo se retiran los eventos de los documentos que el paquete trae o retira (4 dic 2026).
            alcance = leer_alcance(paquete.textos.get("manifiesto.json"), {"documentos": doc_ids})
        except AlcanceInvalido as error:
            return _detener_archivo(
                piezas,
                version_id,
                [
                    IncidenciaExterna(
                        "formato_no_admitido", str(error), alcance="archivo", miembro="manifiesto.json"
                    )
                ],
            )
        catalogo = piezas.catalogo()
        resultado = validar(
            paquete.tablas[MIEMBRO],
            doc_ids,
            {c: ActorEvento(a.nombre, a.activo) for c, a in catalogo.items()},
            entidades=entidades,
        )
        piezas.repo.guardar(resultado, version_id, {c: a.id for c, a in catalogo.items()}, alcance)
        carga = piezas.registrar_carga(
            version_id,
            VERSION_REGLAS,
            filas_leidas=resultado.filas_leidas,
            filas_cargadas=resultado.filas_cargadas,
            incidencias=[_incidencia(p) for p in resultado.problemas],
        )
        piezas.publicar(
            EventoDominio(
                EVENTO_EVENTOS_IMPORTADOS,
                {"version_id": version_id, "carga_id": carga.id, "estado": carga.estado},
                f"eventos:{version_id}:{VERSION_REGLAS}",
            )
        )
    return ResultadoImportacion(
        carga.estado, carga.id, carga.filas_leidas, carga.filas_cargadas, carga.filas_detenidas
    )
