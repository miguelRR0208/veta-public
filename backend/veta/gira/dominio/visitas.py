"""Historial de visitas (RF-M2-01; E11): reglas puras sobre las visitas ya leídas.

- **Temas tratados en una visita:** los temas de las afirmaciones del documento del evento hechas por quien
  encabeza la visita o por un acompañante (actores del catálogo). Es lo que el documento público registra; no
  es la agenda de nadie (G1 a G4).
- **Fecha:** una visita con `fecha_es_publicacion` lleva la fecha de la nota o el video, no la del evento, y
  así se rotula (R11).
- **Medio propio:** una visita cuyo documento es de medio propio se marca; no es cobertura independiente
  (R8).
- **Origen:** las visitas que vienen del paquete del prototipo son `importado`; las que registra el
  operador en VETA son `persona` y la importación del paquete nunca las retira (riesgo anotado en E10).
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date

from veta.gira.dominio.cobertura import Conteo, conteo

ORIGEN_PAQUETE = "importado"
ORIGEN_VETA = "persona"
PREFIJO_VETA = "v"


class VisitaInvalida(ValueError):
    pass


def temas_tratados(afirmaciones: Iterable[tuple[int, str | None]], actores: Collection[int]) -> Conteo:
    """Temas de las afirmaciones `(actor_id, tema)` del documento hechas por los actores de la visita."""
    cuenta: dict[str, int] = {}
    for actor_id, tema in afirmaciones:
        if tema and actor_id in actores:
            cuenta[tema] = cuenta.get(tema, 0) + 1
    return conteo(cuenta)


def siguiente_id(anio: int, existentes: Iterable[str]) -> str:
    """Id de una visita registrada en VETA: `v-<año>-<nnnn>`, consecutivo dentro del año."""
    prefijo = f"{PREFIJO_VETA}-{anio}-"
    numeros = [
        int(e[len(prefijo) :]) for e in existentes if e.startswith(prefijo) and e[len(prefijo) :].isdigit()
    ]
    return f"{prefijo}{max(numeros, default=0) + 1:04d}"


@dataclass(frozen=True)
class VisitaNueva:
    """Lo que el operador registra en el panel. El documento público es obligatorio (G1 a G4) y los
    acompañantes solo pueden ser actores del catálogo (R4, R5): nada de asistentes ni texto libre."""

    actor_id: int
    doc_id: str
    cvegeo: str
    fecha: date
    fecha_es_publicacion: bool
    tipo: str
    localidad: str = ""
    acompanantes: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not self.doc_id.strip():
            raise VisitaInvalida("Una visita necesita un documento público que la respalde")
        if len(self.cvegeo) != 5 or not self.cvegeo.isdigit():
            raise VisitaInvalida(f"«{self.cvegeo}» no es una clave de municipio de cinco dígitos")
        if self.actor_id in self.acompanantes:
            raise VisitaInvalida("Quien encabeza la visita no puede ser también acompañante")
        if len(set(self.acompanantes)) != len(self.acompanantes):
            raise VisitaInvalida("Un acompañante aparece dos veces")
        if "\n" in self.localidad or len(self.localidad) > 120:
            raise VisitaInvalida("La localidad es un nombre de una línea, de hasta 120 caracteres")


def validar_contra_documento(visita: VisitaNueva, fecha_documento: date | None, hoy: date) -> None:
    """Una visita no puede ser posterior a hoy; con fecha de la nota, debe ser la del documento."""
    if visita.fecha > hoy:
        raise VisitaInvalida("La fecha de la visita no puede ser futura")
    if visita.fecha_es_publicacion and fecha_documento is not None and visita.fecha != fecha_documento:
        raise VisitaInvalida(
            "Si la fecha es la de la nota, debe coincidir con la fecha de publicación del documento "
            f"({fecha_documento.isoformat()})"
        )
