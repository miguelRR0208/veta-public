"""Servicio de catálogo de actores para los demás módulos (patrón de ADR-039).

Un módulo solo usa a plataforma por su capa de aplicación. `entorno` necesita sembrar los actores que
trae un paquete y consultar quiénes están en el catálogo vigente (con su id, tipo y si siguen activos);
lo hace por aquí, con tipos simples. `PlataformaConfig.ready()` conecta las implementaciones del ORM.

Sembrar solo crea lo que falta: un actor que el operador cambió o retiró en la aplicación no se toca ni se
reactiva (decisión del 3 nov 2026: nada de actores fijos en el código; manda la aplicación).
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field, replace
from datetime import date

from veta.plataforma.dominio.actor import Actor, ActorInvalido, Vinculo, VinculoInvalido
from veta.plataforma.puertos.actores import RepositorioActores
from veta.plataforma.puertos.operacion import Bitacora

from . import actores as casos
from .actores import ResultadoSiembra

__all__ = [
    "ActorDelCatalogo",
    "ActorNoValido",
    "ActorNuevo",
    "ResultadoSiembra",
    "ResultadoVinculos",
    "VinculoNoValido",
    "VinculoNuevo",
    "catalogo",
    "configurar",
    "militancia_de",
    "partidos_de",
    "sembrar",
    "sembrar_vinculos",
]

# Vínculos que hacen de un contendiente «candidato de» un partido o coalición (candidato contra partido, E8).
TIPOS_PARTIDO = ("militante_de", "postulado_por")


class ActorNoValido(ValueError):
    """Un actor que se quiere sembrar no cumple las reglas del dominio (clave, tipo, patrones…)."""


@dataclass(frozen=True)
class ActorNuevo:
    clave: str
    nombre: str
    tipo: str
    patrones: tuple[str, ...] = ()
    activo: bool = True
    notas: str = ""


@dataclass(frozen=True)
class ActorDelCatalogo:
    id: int
    clave: str
    nombre: str
    tipo: str
    activo: bool


_repo: Callable[[], RepositorioActores] | None = None
_bitacora: Callable[[], Bitacora] | None = None
_transaccion: Callable[[], AbstractContextManager[None]] | None = None


def configurar(
    repo: Callable[[], RepositorioActores] | None,
    bitacora: Callable[[], Bitacora] | None,
    transaccion: Callable[[], AbstractContextManager[None]] | None,
) -> None:
    global _repo, _bitacora, _transaccion
    _repo, _bitacora, _transaccion = repo, bitacora, transaccion


def _piezas() -> tuple[RepositorioActores, Bitacora, Callable[[], AbstractContextManager[None]]]:
    if _repo is None or _bitacora is None or _transaccion is None:
        raise RuntimeError(
            "Catálogo de actores sin configurar: PlataformaConfig.ready() debe llamar a configurar()"
        )
    return _repo(), _bitacora(), _transaccion


def sembrar(actores: Sequence[ActorNuevo], *, usuario_id: int | None = None) -> ResultadoSiembra:
    """Crea los actores que faltan. Lanza ActorNoValido si alguno no cumple las reglas del dominio."""
    repo, bitacora, transaccion = _piezas()
    try:
        nuevos = [
            Actor(a.clave, a.nombre, a.tipo, patrones=tuple(a.patrones), activo=a.activo, notas=a.notas)
            for a in actores
        ]
    except ActorInvalido as error:
        raise ActorNoValido(str(error)) from error
    return casos.sembrar_actores(
        nuevos, usuario_id=usuario_id, repo=repo, bitacora=bitacora, transaccion=transaccion
    )


def catalogo() -> dict[str, ActorDelCatalogo]:
    """Todos los actores del catálogo, retirados incluidos (sus hechos pasados siguen valiendo)."""
    repo, _, _ = _piezas()
    return {
        g.actor.clave: ActorDelCatalogo(g.id, g.actor.clave, g.actor.nombre, g.actor.tipo, g.actor.activo)
        for g in repo.todos()
    }


def patrones_de_busqueda() -> dict[str, tuple[str, ...]]:
    """Patrones de búsqueda de cada actor (sobre texto normalizado), retirados incluidos. E10 los usa para la
    relevancia de la prensa y para conservar los nombres de los actores al anonimizar."""
    repo, _, _ = _piezas()
    return {g.actor.clave: tuple(g.actor.patrones) for g in repo.todos()}


def completar_patrones(patrones: Mapping[str, Sequence[str]], *, usuario_id: int | None = None) -> list[str]:
    """Pone los patrones de la semilla solo a los actores que no tienen ninguno; nunca sobrescribe lo editado
    en el panel. Cada cambio queda en la bitácora. Devuelve las claves completadas."""
    repo, bitacora, transaccion = _piezas()
    completados: list[str] = []
    for clave, lista in patrones.items():
        guardado = repo.por_clave(clave)
        limpios = tuple(x for x in (y.strip() for y in lista) if x)
        if guardado is None or guardado.actor.patrones or not limpios:
            continue
        try:
            nuevo = replace(guardado.actor, patrones=limpios)
        except ActorInvalido as error:
            raise ActorNoValido(str(error)) from error
        if casos.editar_actor(
            guardado.id, nuevo, usuario_id=usuario_id, repo=repo, bitacora=bitacora, transaccion=transaccion
        ):
            completados.append(clave)
    return completados


class VinculoNoValido(ValueError):
    """Un vínculo de la semilla no cumple las reglas del dominio."""


@dataclass(frozen=True)
class VinculoNuevo:
    actor: str  # clave del contendiente
    vinculado: str  # clave del partido o coalición
    tipo: str
    desde: date | None = None
    hasta: date | None = None


@dataclass
class ResultadoVinculos:
    creados: int = 0
    sin_actor: list[str] = field(default_factory=list)
    ya_tenian: list[str] = field(default_factory=list)


def sembrar_vinculos(vinculos: Sequence[VinculoNuevo], *, usuario_id: int | None = None) -> ResultadoVinculos:
    """Crea los vínculos de la semilla (E8) solo al actor que no tiene ningún vínculo de ese tipo: lo que el
    operador dio de alta o cerró en el panel no se toca. Un actor o vinculado fuera del catálogo se informa y
    no se crea. Lanza VinculoNoValido si la combinación de tipos no cabe (p. ej., un referente militante)."""
    repo, bitacora, transaccion = _piezas()
    r = ResultadoVinculos()
    for v in vinculos:
        actor, vinculado = repo.por_clave(v.actor), repo.por_clave(v.vinculado)
        if actor is None or vinculado is None:
            r.sin_actor.append(v.actor if actor is None else v.vinculado)
            continue
        if any(e.vinculo.tipo == v.tipo for e in repo.vinculos_de(actor.id)):
            r.ya_tenian.append(f"{v.actor}:{v.tipo}")
            continue
        try:
            nuevo = Vinculo(actor.id, vinculado.id, v.tipo, v.desde, v.hasta)
            casos.agregar_vinculo(
                nuevo, usuario_id=usuario_id, repo=repo, bitacora=bitacora, transaccion=transaccion
            )
        except VinculoInvalido as error:
            raise VinculoNoValido(f"{v.actor} → {v.vinculado}: {error}") from error
        r.creados += 1
    r.sin_actor = sorted(set(r.sin_actor))
    return r


def partidos_de(actor: str, fecha: date | None, tipos: Sequence[str] = TIPOS_PARTIDO) -> list[str]:
    """Claves de los partidos o coaliciones de un contendiente vigentes a la fecha (sin fecha: los que no
    tienen cierre). Sale de `oro.actor_vinculo` (por omisión, militante de y postulado por)."""
    repo, _, _ = _piezas()
    guardado = repo.por_clave(actor)
    if guardado is None:
        return []
    ids: set[int] = set()
    for e in repo.vinculos_de(guardado.id):
        v = e.vinculo
        if v.tipo not in tipos:
            continue
        if fecha is None:
            vigente = v.hasta is None
        else:
            vigente = (v.desde is None or v.desde <= fecha) and (v.hasta is None or fecha <= v.hasta)
        if vigente:
            ids.add(v.vinculado_id)
    return sorted(g.actor.clave for g in repo.todos() if g.id in ids)


def militancia_de(actor: str, fecha: date | None) -> list[str]:
    """Solo el partido del que es militante (sesión 9 de E8): contra él se compara un candidato cuando la
    encuesta no dice quién lo postula."""
    return partidos_de(actor, fecha, ("militante_de",))
