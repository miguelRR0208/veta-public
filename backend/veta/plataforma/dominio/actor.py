"""Actores del discurso: personas, partidos, coaliciones y opciones de encuesta. Reglas puras, sin Django.

Decisión del 3 nov 2026: nada de esto va fijo en el código ni en las semillas. Quién contiende, quién es
rival y qué alianzas existen cambia casi a diario (un aspirante puede no contender, una coalición se arma o se
deshace), así que todo se da de alta, se edita y se retira desde la aplicación. Retirar nunca borra:
los hechos pasados (afirmaciones, resultados de encuestas) siguen apuntando al actor.

- El tipo de actor es el catálogo de cuatro tipos del contrato de datos 1.1 (D-11).
- Una alianza es un vínculo con fechas entre dos actores (D-52): una coalición es un actor de tipo
  partido_coalicion cuyos integrantes se agregan y se cierran con fecha; cambiar la alianza no
  reescribe el pasado.
- El papel de un actor en una campaña (candidato, rival, referente) es de esa campaña (D-27).
"""

import re
from dataclasses import dataclass
from datetime import date

TIPOS_ACTOR = ("contendiente", "referente", "partido_coalicion", "opcion")
TIPOS_VINCULO = ("militante_de", "postulado_por", "integra")
ROLES_DE_CAMPANA = ("candidato", "rival", "referente")

# tipo de vínculo -> (tipo del actor, tipo del vinculado)
_COMBINACIONES = {
    "militante_de": ("contendiente", "partido_coalicion"),
    "postulado_por": ("contendiente", "partido_coalicion"),
    "integra": ("partido_coalicion", "partido_coalicion"),
}
# rol en la campaña -> tipo de actor que puede tenerlo
_PAPELES = {"candidato": "contendiente", "rival": "contendiente", "referente": "referente"}

_CLAVE = re.compile(r"[a-z][a-z0-9_]{0,59}")


class ActorInvalido(ValueError):
    pass


class VinculoInvalido(ValueError):
    pass


class PapelInvalido(ValueError):
    pass


class ActorDuplicado(Exception):
    def __init__(self, clave: str) -> None:
        self.clave = clave
        super().__init__(f"Ya existe un actor con la clave {clave!r}")


class ActorNoEncontrado(LookupError):
    pass


class ActorEnUso(Exception):
    """El actor es candidato de una campaña activa: no se puede retirar sin cambiar esa campaña."""


class VinculoTraslapado(Exception):
    pass


@dataclass(frozen=True)
class Actor:
    clave: str
    nombre: str
    tipo: str
    patrones: tuple[str, ...] = ()
    activo: bool = True
    notas: str = ""

    def __post_init__(self) -> None:
        if not _CLAVE.fullmatch(self.clave):
            raise ActorInvalido(
                f"La clave {self.clave!r} va en minúsculas, con dígitos y guion bajo, y empieza con letra"
            )
        nombre = self.nombre.strip()
        if not nombre:
            raise ActorInvalido("El actor necesita un nombre")
        object.__setattr__(self, "nombre", nombre)
        if self.tipo not in TIPOS_ACTOR:
            raise ActorInvalido(f"tipo desconocido: {self.tipo!r}; valen {', '.join(TIPOS_ACTOR)}")
        for patron in self.patrones:
            if not patron.strip():
                raise ActorInvalido("Un patrón de búsqueda no puede estar vacío")
            try:
                re.compile(patron)
            except re.error as error:
                raise ActorInvalido(
                    f"El patrón {patron!r} no es una expresión regular válida: {error}"
                ) from error
        object.__setattr__(self, "patrones", tuple(self.patrones))
        object.__setattr__(self, "notas", self.notas.strip())


@dataclass(frozen=True)
class Vinculo:
    """`actor` es `tipo` de `vinculado` entre `desde` y `hasta` (sin fecha = sin límite)."""

    actor_id: int
    vinculado_id: int
    tipo: str
    desde: date | None = None
    hasta: date | None = None

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS_VINCULO:
            raise VinculoInvalido(f"tipo de vínculo desconocido: {self.tipo!r}")
        if self.actor_id == self.vinculado_id:
            raise VinculoInvalido("Un actor no puede vincularse consigo mismo")
        if self.desde and self.hasta and self.hasta < self.desde:
            raise VinculoInvalido("La fecha de fin no puede ser anterior a la de inicio")


def validar_vinculo(vinculo: Vinculo, tipo_actor: str, tipo_vinculado: str) -> None:
    esperado = _COMBINACIONES[vinculo.tipo]
    if (tipo_actor, tipo_vinculado) != esperado:
        raise VinculoInvalido(
            f"«{vinculo.tipo}» une a un actor {esperado[0]} con uno {esperado[1]}, "
            f"no a {tipo_actor} con {tipo_vinculado}"
        )


def se_traslapan(a: Vinculo, b: Vinculo) -> bool:
    """Mismo actor, mismo vinculado y mismo tipo con fechas que se cruzan (los extremos cuentan)."""
    if (a.actor_id, a.vinculado_id, a.tipo) != (b.actor_id, b.vinculado_id, b.tipo):
        return False
    empieza_antes_de_que_b_acabe = a.desde is None or b.hasta is None or a.desde <= b.hasta
    b_empieza_antes_de_que_a_acabe = b.desde is None or a.hasta is None or b.desde <= a.hasta
    return empieza_antes_de_que_b_acabe and b_empieza_antes_de_que_a_acabe


def validar_papel(rol: str, tipo_actor: str) -> None:
    if rol not in _PAPELES:
        raise PapelInvalido(f"rol desconocido: {rol!r}; valen {', '.join(ROLES_DE_CAMPANA)}")
    if tipo_actor != _PAPELES[rol]:
        raise PapelInvalido(f"El rol {rol} es de un actor {_PAPELES[rol]}, no {tipo_actor}")
