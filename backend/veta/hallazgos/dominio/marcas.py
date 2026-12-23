"""Inconsistencias que marca el operador (E8, sesión 5; RF-M3-14, puntos 3 y 4): código puro.

Decisión del usuario (9 nov 2026): el operador marca dos afirmaciones que se contradicen, o una afirmación
contra el registro oficial (por ejemplo, «me excusé» frente a «A favor» en el SITL), y nace un hallazgo
`inconsistencia` **en borrador** (R7), sin catálogo de posturas ni tabla nueva. El hallazgo es de origen
`persona` y no lleva clave de regla: el motor no lo caduca. La oración solo junta los hechos con su fecha y
deja el juicio a la revisión; la evidencia son las afirmaciones y los registros marcados.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from veta.hallazgos.dominio.hallazgo import Evidencia

TIPO = "inconsistencia"
MAX_CITA = 160


class MarcaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Dicho:
    clave: str  # afirmacion_id
    referencia_id: int
    actor_id: int
    actor: str
    fecha: date
    texto: str
    verificado: bool  # la cita está verificada (contra el audio o la fuente)


@dataclass(frozen=True)
class Registro:
    clave: str  # registro_id de la trayectoria
    referencia_id: int
    actor_id: int
    fecha: date
    tipo: str
    descripcion: str
    sentido_voto: str | None
    verificado: bool  # registro oficial con su fuente (una pista sin fuente no lo es)


@dataclass(frozen=True)
class HallazgoMarcado:
    oracion: str
    confianza: str
    evidencia: tuple[Evidencia, ...]
    actores: tuple[int, ...]
    fecha: date
    caducidad: date
    base_calculo: str
    marcas: tuple[str, ...]

    def claves(self) -> frozenset[tuple[str, str]]:
        return frozenset((e.tipo, e.clave) for e in self.evidencia)


def _cita(texto: str) -> str:
    t = " ".join(texto.split())
    return t if len(t) <= MAX_CITA else t[: MAX_CITA - 1].rstrip() + "…"


def posturas(a: Dicho, b: Dicho, *, hoy: date, dias: int) -> HallazgoMarcado:
    if a.clave == b.clave:
        raise MarcaInvalida("Elige dos afirmaciones distintas")
    if a.actor_id != b.actor_id:
        raise MarcaInvalida("Las dos afirmaciones deben ser del mismo actor")
    primero, segundo = sorted((a, b), key=lambda d: (d.fecha, d.clave))
    oracion = (
        f"{primero.actor}: el {primero.fecha.isoformat()} dijo «{_cita(primero.texto)}» y el "
        f"{segundo.fecha.isoformat()} «{_cita(segundo.texto)}». El operador las marcó como posturas que se "
        "contradicen."
    )
    marcas = tuple("cita_por_verificar" for d in (a, b) if not d.verificado)[:1]
    return HallazgoMarcado(
        oracion=oracion,
        confianza="media",
        evidencia=tuple(Evidencia("afirmacion", d.referencia_id, d.clave) for d in (primero, segundo)),
        actores=(a.actor_id,),
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        base_calculo=f"posturas: {primero.clave} y {segundo.clave}",
        marcas=marcas,
    )


def contra_registro(d: Dicho, registros: tuple[Registro, ...], *, hoy: date, dias: int) -> HallazgoMarcado:
    if not registros:
        raise MarcaInvalida("Elige al menos un registro de la trayectoria")
    if any(r.actor_id != d.actor_id for r in registros):
        raise MarcaInvalida("Los registros deben ser del mismo actor que la afirmación")
    orden = sorted(registros, key=lambda r: (r.fecha, r.clave))
    hechos = "; ".join(
        f"{r.fecha.isoformat()}, {r.tipo}: {_cita(r.descripcion)}"
        + (f" ({r.sentido_voto})" if r.sentido_voto else "")
        for r in orden
    )
    oracion = (
        f"{d.actor} dijo el {d.fecha.isoformat()} «{_cita(d.texto)}»; el registro oficial dice: {hechos}. "
        "El operador lo marcó como contradicción con el registro."
    )
    marcas: list[str] = []
    if not d.verificado:
        marcas.append("cita_por_verificar")
    if not all(r.verificado for r in orden):
        marcas.append("registro_sin_fuente")
    return HallazgoMarcado(
        oracion=oracion,
        confianza="alta" if not marcas else "media",
        evidencia=(
            Evidencia("afirmacion", d.referencia_id, d.clave),
            *(Evidencia("trayectoria", r.referencia_id, r.clave) for r in orden),
        ),
        actores=(d.actor_id,),
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        base_calculo=f"registro oficial: {d.clave} contra {', '.join(r.clave for r in orden)}",
        marcas=tuple(marcas),
    )
