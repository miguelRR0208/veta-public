"""Caso de uso: sembrar los catálogos de la recolección (actores y sus patrones, medios, temas y búsquedas).

Idempotente: solo crea lo que falta y solo completa los patrones de los actores que no tienen ninguno. Nunca
sobrescribe lo editado en el panel ni reactiva a un actor retirado. Una búsqueda cuyo actor no está en el
catálogo no se crea y se informa; la de un actor retirado se crea inactiva.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from veta.entorno.dominio.semillas import (
    MUNICIPIO_TEMA,
    SemillaActor,
    SemillaBusqueda,
    SemillaMedio,
    SemillaSector,
    SemillaTema,
)
from veta.entorno.puertos.recoleccion import RepositorioSemillas
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo, ActorNuevo


@dataclass(frozen=True)
class Semillas:
    actores: Sequence[SemillaActor]
    medios: Sequence[SemillaMedio]
    temas: Sequence[SemillaTema]
    busquedas: Sequence[SemillaBusqueda]
    sectores: Sequence[SemillaSector] = ()


@dataclass(frozen=True)
class ServiciosActores:
    sembrar: Callable[[Sequence[ActorNuevo]], object]
    completar_patrones: Callable[[Mapping[str, Sequence[str]]], list[str]]
    catalogo: Callable[[], Mapping[str, ActorDelCatalogo]]


@dataclass
class ResultadoSiembraRecoleccion:
    actores_creados: int = 0
    patrones_completados: list[str] = field(default_factory=list)
    medios_creados: int = 0
    temas_creados: int = 0
    sectores_creados: int = 0
    busquedas_creadas: int = 0
    busquedas_sin_actor: list[str] = field(default_factory=list)


def sembrar(
    semillas: Semillas, *, repo: RepositorioSemillas, actores: ServiciosActores
) -> ResultadoSiembraRecoleccion:
    r = ResultadoSiembraRecoleccion()
    antes = set(actores.catalogo())
    actores.sembrar([ActorNuevo(a.clave, a.nombre, a.tipo, a.patrones, a.activo) for a in semillas.actores])
    catalogo = actores.catalogo()
    r.actores_creados = len(set(catalogo) - antes)
    r.patrones_completados = actores.completar_patrones({a.clave: a.patrones for a in semillas.actores})

    aspirantes = [a.clave for a in semillas.actores if a.es_aspirante and a.clave in catalogo]
    propio_de = catalogo[aspirantes[0]].id if len(aspirantes) == 1 else None
    for m in semillas.medios:
        r.medios_creados += repo.asegurar_medio(m, propio_de if m.es_propio else None)
    for t in semillas.temas:
        r.temas_creados += repo.asegurar_tema(t)
    for x in semillas.sectores:
        r.sectores_creados += repo.asegurar_sector(x)
    for b in semillas.busquedas:
        if b.tipo == MUNICIPIO_TEMA:  # E11: sin actor, con municipio y tema
            r.busquedas_creadas += repo.asegurar_busqueda(b, None, True)
            continue
        actor = catalogo.get(b.actor)
        if actor is None:
            r.busquedas_sin_actor.append(b.actor)
            continue
        r.busquedas_creadas += repo.asegurar_busqueda(b, actor.id, actor.activo)
    r.busquedas_sin_actor = sorted(set(r.busquedas_sin_actor))
    return r
