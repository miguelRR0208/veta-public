"""Bandeja de posibles contrastes de postura (E9, sesión 3; RF-G-10; decisiones del 11 nov). Puro, sin Django.

Sin catálogo de posturas (E8 decidió no hacerlo), la máquina no sabe si dos propuestas difieren. Por eso se
proponen **pares** a una bandeja: en un tema donde el candidato y un rival proponen (propuestas consolidadas o
afirmaciones de propuesta o compromiso por consolidar; «solo entre propuestas»), el operador ve lo de cada
lado y decide.

- **Confirmar:** escribe la oración del contraste y nace un hallazgo `contraste` en **borrador** con origen
  `persona` (R7: se revisa en la bandeja de hallazgos, como las inconsistencias marcadas de E8). Ningún número
  nuevo: cada número de la oración debe estar en los textos de lo que cita (R11).
- **Descartar:** el par no vuelve mientras lo que propone cada lado siga igual. La huella del par es la de su
  evidencia: si un lado suma o retira una propuesta, el par vuelve a la bandeja.

El puerto de IA (`AsistenteContrastes`) puede sugerir la oración; está apagado por omisión y lo que proponga
queda marcado y en `operacion.uso_ia` (R7, RT-12).
"""

import hashlib
import json
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from veta.compartido.cifras import numeros_sin_sustento

from .hallazgo import Evidencia

TIPO = "contraste"
CONFIRMADO, DESCARTADO = "confirmado", "descartado"
DECISIONES = (CONFIRMADO, DESCARTADO)
ORACION_MAXIMA = 600


class ContrasteInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Lado:
    """Una propuesta o una afirmación de propuesta por consolidar de un contendiente en un tema."""

    tipo: str  # D-48: propuesta o afirmacion
    referencia_id: int
    clave: str
    actor_id: int
    tema_id: int
    texto: str
    concrecion: str
    fecha: date | None


@dataclass(frozen=True)
class PosibleContraste:
    tema_id: int
    tema: str
    candidato_id: int
    candidato: str
    rival_id: int
    rival: str
    del_candidato: tuple[Lado, ...]
    del_rival: tuple[Lado, ...]

    @property
    def huella(self) -> str:
        claves = sorted((x.tipo, x.clave) for x in (*self.del_candidato, *self.del_rival))
        return hashlib.sha256(json.dumps(claves, separators=(",", ":")).encode()).hexdigest()

    @property
    def lados(self) -> tuple[Lado, ...]:
        return (*self.del_candidato, *self.del_rival)


def posibles(
    lados: Iterable[Lado],
    *,
    candidato: tuple[int, str] | None,
    rivales: Mapping[int, str],
    temas: Mapping[int, str],
    revisados: Collection[tuple[int, int, str]] = (),
) -> list[PosibleContraste]:
    """Pares (tema, rival) donde los dos lados proponen; sin los ya decididos con la misma huella."""
    if candidato is None:
        return []
    cid, cnombre = candidato
    por_tema: dict[tuple[int, int], list[Lado]] = {}
    for x in lados:
        if x.actor_id == cid or x.actor_id in rivales:
            por_tema.setdefault((x.tema_id, x.actor_id), []).append(x)
    salida = []
    for tema_id in sorted({t for t, _ in por_tema}, key=lambda t: temas.get(t, "")):
        propios = por_tema.get((tema_id, cid))
        if not propios:
            continue
        for rid, rnombre in sorted(rivales.items(), key=lambda r: r[1]):
            ajenos = por_tema.get((tema_id, rid))
            if not ajenos or rid == cid:
                continue
            p = PosibleContraste(
                tema_id, temas.get(tema_id, str(tema_id)), cid, cnombre, rid, rnombre,
                tuple(sorted(propios, key=lambda x: x.clave)), tuple(sorted(ajenos, key=lambda x: x.clave)),
            )  # fmt: skip
            if (tema_id, rid, p.huella) not in revisados:
                salida.append(p)
    return salida


@dataclass(frozen=True)
class ContrasteConfirmado:
    oracion: str
    confianza: str
    evidencia: tuple[Evidencia, ...]
    actores: tuple[int, ...]
    temas: tuple[int, ...]
    fecha: date
    caducidad: date
    base_calculo: str
    valores: dict[str, str]


def confirmar(p: PosibleContraste, oracion: str, *, hoy: date, dias: int) -> ContrasteConfirmado:
    texto = " ".join(oracion.split())
    if not texto:
        raise ContrasteInvalido("Escribe la oración del contraste: en qué difieren")
    if len(texto) > ORACION_MAXIMA:
        raise ContrasteInvalido(f"La oración tiene más de {ORACION_MAXIMA} caracteres")
    valores = {x.clave: x.texto for x in p.lados} | {
        "tema": p.tema,
        "candidato": p.candidato,
        "rival": p.rival,
    }
    sueltos = numeros_sin_sustento(texto, valores)
    if sueltos:
        raise ContrasteInvalido(
            f"La oración tiene números que no están en lo que cita: {', '.join(sueltos)} (R11)"
        )
    base = (
        f"Contraste confirmado por una persona en «{p.tema}»: {len(p.del_candidato)} de {p.candidato} y "
        f"{len(p.del_rival)} de {p.rival} (propuestas y afirmaciones de propuesta por consolidar). Que "
        "difieren lo juzgó quien lo confirmó; la regla solo propuso el par (R7)."
    )
    return ContrasteConfirmado(
        oracion=texto,
        confianza="media",
        evidencia=tuple(Evidencia(x.tipo, x.referencia_id, x.clave) for x in p.lados),
        actores=(p.candidato_id, p.rival_id),
        temas=(p.tema_id,),
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        base_calculo=base,
        valores=valores,
    )
