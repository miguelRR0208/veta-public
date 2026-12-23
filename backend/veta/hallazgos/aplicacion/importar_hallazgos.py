"""Caso de uso: importar los hallazgos del paquete de discurso a una campaña (RF-G-10, ADR-015, ADR-026).

Los hechos del paquete son públicos y se importan solos; los hallazgos son interpretaciones y pertenecen a
una campaña (RF-G-02), así que se importan a la que el operador elige, en borrador y una sola vez por
`hallazgo_id`. Por eso no hay suscriptor del outbox: la cadena automática termina en `gira` y este caso de
uso lo dispara el operador (comando `importar_hallazgos`) cuando los hechos ya están en oro.

La evidencia se ubica por el id de negocio en las tablas de hechos de `entorno` y `gira`: ningún prefijo se
fija en el código, así que un tipo de id nuevo no obliga a cambiar nada aquí.
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Any

from veta.hallazgos.dominio.importacion import (
    MIEMBRO,
    Problema,
    Ubicada,
    faltantes,
    ids_de_evidencia,
    validar,
)
from veta.hallazgos.puertos.importacion import RepositorioHallazgos
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, PaqueteLeido
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo

VERSION_REGLAS = "hallazgos-2026.11.1"
# Acción del catálogo D-33 (la base la valida); lo que se importó va en el detalle, solo como conteos.
ACCION_BITACORA = "alta"
OBJETO_BITACORA = "hallazgo"

Transaccion = Callable[[], AbstractContextManager[Any]]


class DiscursoSinImportar(RuntimeError):
    """Los hechos del paquete (discurso y eventos) aún no están en oro: no hay a qué ligar la evidencia."""


@dataclass(frozen=True)
class Piezas:
    """Lo que el caso de uso necesita de otros módulos y de la base (las pruebas ponen falsos)."""

    hechos_importados: Callable[[int], bool]
    leer_paquete: Callable[[int], PaqueteLeido]
    actores: Callable[[], Mapping[str, ActorDelCatalogo]]
    temas: Callable[[], Mapping[str, int]]
    ubicar: Callable[[Collection[str]], Mapping[str, Sequence[Ubicada]]]
    bitacora: Callable[..., None]
    repo: RepositorioHallazgos


@dataclass(frozen=True)
class ResultadoImportacion:
    estado: str  # completa, parcial o detenida
    filas_leidas: int = 0
    creados: int = 0
    ya_existentes: int = 0
    detenidos: int = 0
    problemas: list[Problema] = field(default_factory=list)


def _detenida(*problemas: Problema) -> ResultadoImportacion:
    return ResultadoImportacion("detenida", problemas=list(problemas))


def importar_hallazgos(
    campana_id: int,
    version_id: int,
    *,
    entidades: tuple[str, ...],
    piezas: Piezas,
    transaccion: Transaccion = nullcontext,
) -> ResultadoImportacion:
    """Importa a la campaña los hallazgos de la versión del paquete. Debe correr con el contexto de
    seguridad de esa campaña (las tablas de hallazgos tienen seguridad por fila forzada)."""
    if not piezas.hechos_importados(version_id):
        raise DiscursoSinImportar(
            f"La versión {version_id} aún no tiene importados el discurso y los eventos; impórtalos primero"
        )
    with transaccion():
        try:
            paquete = piezas.leer_paquete(version_id)
        except PaqueteInvalido as error:
            return _detenida(Problema(None, "formato_no_admitido", str(error), alcance="archivo"))
        faltas = faltantes(paquete.tablas)
        if faltas:
            return _detenida(
                *(
                    Problema(
                        None,
                        "columna_faltante",
                        f"Falta la tabla {miembro}" if columna is None else f"Falta la columna «{columna}»",
                        alcance="archivo",
                        columna=columna,
                        miembro=miembro,
                    )
                    for miembro, columna in faltas
                )
            )

        filas = paquete.tablas[MIEMBRO]
        actores = piezas.actores()
        temas = piezas.temas()
        resultado = validar(
            filas,
            actores=set(actores),
            temas=set(temas),
            ubicadas=piezas.ubicar(ids_de_evidencia(filas)),
            entidades=entidades,
            existentes=piezas.repo.existentes_de(campana_id),
        )
        if resultado.hallazgos:
            piezas.repo.guardar(
                campana_id, resultado, version_id, {c: a.id for c, a in actores.items()}, temas
            )
        # Una fila detenida puede tener varios motivos: se cuenta una vez por fila.
        detenidos = len({p.fila for p in resultado.problemas if p.accion == "detener"})
        piezas.bitacora(
            ACCION_BITACORA,
            objeto_tipo=OBJETO_BITACORA,
            campana_id=campana_id,
            detalle={
                "version_id": version_id,
                "reglas": VERSION_REGLAS,
                "leidos": resultado.filas_leidas,
                "creados": resultado.filas_cargadas,
                "ya_existentes": resultado.ya_existentes,
                "detenidos": detenidos,
            },
        )
    return ResultadoImportacion(
        "parcial" if detenidos else "completa",
        resultado.filas_leidas,
        resultado.filas_cargadas,
        resultado.ya_existentes,
        detenidos,
        resultado.problemas,
    )
