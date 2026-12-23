"""Entidad Hallazgo del motor (RF-G-10, R7, R11). Puro, sin Django.

Un hallazgo es una interpretación con evidencia rastreable. Reglas de la entidad:

- **Sin evidencia no hay hallazgo de regla** y nada pasa a `revisado` sin evidencia (R7, RF-G-10).
- **Ninguna regla agrega números:** cada número de la oración sale de `valores`, los textos que la regla leyó
  de su evidencia (cifras, lugares, periodo, fuente). Se comprueba al crear el hallazgo.
- **Identidad y reemplazo:** cada hallazgo de regla tiene una `clave_regla` (regla + sujeto). Si una corrida
  nueva dice lo mismo (misma huella), no se toca nada, aunque una persona ya lo haya revisado o descartado;
  si dice otra cosa, nace un borrador que **reemplaza** al anterior, y el anterior caduca con el motivo
  `reemplazado` (queda el rastro). Si la regla corrió y ya no lo sostiene, caduca con `sin_sustento`.
- **Sin caducidad por fecha** (decisión del 8 dic 2026): la bandeja ordena por antigüedad; lo que la regla
  sigue sosteniendo conserva su estado. Solo caduca lo reemplazado o sin sustento. Lo caducado nunca se
  exporta.
"""

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from veta.compartido.cifras import numeros, numeros_sin_sustento

__all__ = ["numeros", "numeros_sin_sustento"]

BORRADOR, REVISADO, DESCARTADO = "borrador", "revisado", "descartado"
VENCIDO, REEMPLAZADO, SIN_SUSTENTO = "fecha", "reemplazado", "sin_sustento"
MOTIVOS_CADUCIDAD = (VENCIDO, REEMPLAZADO, SIN_SUSTENTO)

# D-19 con los dos tipos descriptivos de E5 (R11: describen, no interpretan).
TIPOS = frozenset(
    {
        "oportunidad",
        "riesgo",
        "contraste",
        "tema_vacio",
        "tema_exclusivo",
        "tema_disputado",
        "inconsistencia",
        "cambio_de_cifra",  # 8 dic 2026: cifras de un actor que cambian entre periodos (no se contradicen)
        "alerta",
        "cifra_titular",
        "extremo_estatal",
        "cambio_fuerte",
        "ataque_nuevo",  # E9, sesión 3: descriptivo (dice qué pasó, no lo interpreta)
        "ataque_intensificado",  # 8 dic 2026: un contendiente ataca al mismo blanco más que de costumbre
        "prioritario_sin_atencion",  # E11, sesión 3: descriptivos de gira y demanda
        "coincidencia_demanda",
        # 9 dic 2026: escucha social (propuesta de reglas nuevas, R-01, R-02, R-04, R-05 y R-07)
        "dolor_sin_voz",
        "dolor_persistente",
        "dolor_que_crece",
        "discurso_contra_demanda",
        "percepcion_por_emisor",
        "le_disputan_su_tema",
        "vacio_del_actor",
        "casas_no_coinciden",
        "tendencia_misma_casa",
    }
)
CONFIANZAS = ("alta", "media", "baja")  # de mayor a menor


def numero(x: Decimal | int | None) -> float | int | None:
    """Un número para `datos` (JSON): entero si lo es, si no flotante."""
    if x is None:
        return None
    if isinstance(x, int):
        return x
    return int(x) if x == x.to_integral_value() else float(x)


class HallazgoInvalido(ValueError):
    pass


class SinEvidencia(HallazgoInvalido):
    """R7 y RF-G-10: un hallazgo sin evidencia no se crea por regla ni pasa a revisado."""


class HallazgoCaducado(HallazgoInvalido):
    """Lo caducado queda como rastro: no se revisa, descarta, corrige ni reemplaza."""


@dataclass(frozen=True)
class Evidencia:
    tipo: str  # D-48
    referencia_id: int
    clave: str  # id de negocio con que se cita


def calcular_huella(
    tipo: str, oracion: str, confianza: str, comparable: bool | None, marcas: Iterable[str]
) -> str:
    """Lo que el hallazgo afirma. La evidencia y la base de cálculo no entran: un documento nuevo que
    repite lo mismo no obliga a revisar de nuevo; una cifra distinta, sí (cambia la oración)."""
    texto = json.dumps(
        [tipo, oracion, confianza, comparable, sorted(marcas)], ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(texto.encode()).hexdigest()


@dataclass(frozen=True)
class HallazgoPropuesto:
    """Lo que produce una regla, antes de guardarse (siempre como borrador y con origen `regla`)."""

    regla: str
    clave_regla: str
    tipo: str
    oracion: str
    valores: Mapping[str, str]
    evidencia: tuple[Evidencia, ...]
    confianza: str
    fecha: date
    caducidad: date
    evento_caducidad: str
    base_calculo: str | None = None
    comparable: bool | None = None
    marcas: tuple[str, ...] = ()
    actores: tuple[int, ...] = ()
    temas: tuple[int, ...] = ()
    municipios: tuple[str, ...] = ()
    # Lo que la pantalla necesita para dibujar la tarjeta de su regla (listas, números como números). No
    # entra en la huella: cambiar cómo se presenta no obliga a revisar de nuevo. `valores` sigue siendo la
    # fuente de los números de la oración (R11).
    datos: Mapping[str, Any] = field(default_factory=dict, compare=False)
    _huella: str = field(default="", init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.evidencia:
            raise SinEvidencia(f"El hallazgo {self.clave_regla} no tiene evidencia")
        if self.tipo not in TIPOS:
            raise HallazgoInvalido(f"Tipo de hallazgo fuera de catálogo (D-19): {self.tipo}")
        if self.confianza not in CONFIANZAS:
            raise HallazgoInvalido(f"Confianza fuera de catálogo (D-21): {self.confianza}")
        if self.caducidad <= self.fecha:
            raise HallazgoInvalido("La caducidad debe ser posterior a la fecha del hallazgo")
        if self.clave_regla.split(":")[0] != self.regla:
            raise HallazgoInvalido(f"La clave {self.clave_regla} no corresponde a la regla {self.regla}")
        sueltos = numeros_sin_sustento(self.oracion, self.valores)
        if sueltos:
            raise HallazgoInvalido(
                f"La oración de {self.clave_regla} tiene números que no están en su evidencia: {sueltos}"
            )
        huella = calcular_huella(self.tipo, self.oracion, self.confianza, self.comparable, self.marcas)
        object.__setattr__(self, "_huella", huella)

    @property
    def huella(self) -> str:
        return self._huella


def _estado_valido(estado: str) -> None:
    if estado not in (BORRADOR, REVISADO, DESCARTADO):
        raise HallazgoInvalido(f"Estado fuera de catálogo (D-20): {estado}")


def _vigente(caducado: bool) -> None:
    if caducado:
        raise HallazgoCaducado("El hallazgo ya caducó: queda como rastro y no se cambia")


def revisar(estado_actual: str, *, evidencias: int, caducado: bool = False) -> str:
    """Paso a `revisado` (R7). La base lo vuelve a comprobar con un disparador."""
    _vigente(caducado)
    if evidencias < 1:
        raise SinEvidencia("Un hallazgo sin evidencia no puede pasar a revisado")
    _estado_valido(estado_actual)
    return REVISADO


def descartar(estado_actual: str, *, caducado: bool = False) -> str:
    """La persona decide que no se sostiene o no sirve; puede volver a revisarse después."""
    _vigente(caducado)
    _estado_valido(estado_actual)
    return DESCARTADO


def exportable(estado: str, *, caducado: bool, atencion: str | None = None) -> bool:
    """Solo sale de VETA lo revisado por una persona, vigente y sin una marca de atención pendiente (R7,
    RT-08; la marca la pone la vigilancia de los hallazgos sin regla, 8 dic 2026)."""
    return estado == REVISADO and not caducado and atencion is None


def devolver(estado_actual: str, *, caducado: bool = False) -> str:
    """C-40 (aprobado el 15 nov 2026): lo revisado o descartado vuelve a borradores."""
    _vigente(caducado)
    _estado_valido(estado_actual)
    if estado_actual == BORRADOR:
        raise HallazgoInvalido("El hallazgo ya está en borradores")
    return BORRADOR


@dataclass(frozen=True)
class Vigente:
    """El último hallazgo guardado de una clave de regla."""

    id: int
    huella: str
    estado: str
    caducado: bool


@dataclass(frozen=True)
class Plan:
    crear: tuple[tuple[HallazgoPropuesto, int | None], ...]  # (hallazgo, id al que reemplaza)
    caducar: tuple[tuple[int, str], ...]  # (id, motivo)
    # Los vigentes que la corrida confirmó (misma huella): se les ponen al día los `datos` de la tarjeta, sin
    # tocar su estado ni su fecha (la fecha dice desde cuándo se sostiene: la antigüedad de la bandeja).
    confirmar: tuple[tuple[int, HallazgoPropuesto], ...] = ()


def regla_de(clave_regla: str) -> str:
    return clave_regla.split(":")[0]


def conciliar(
    ultimos: Mapping[str, Vigente],
    propuestos: Sequence[HallazgoPropuesto],
    reglas_corridas: Iterable[str],
    alcance: Mapping[str, Callable[[str], bool]] | None = None,
) -> Plan:
    """Qué crear y qué caducar tras una corrida. `ultimos` es el último hallazgo de cada clave.

    `alcance` (E9, sesión 3) dice, para las reglas que evalúan un periodo (la semana de una alerta, los
    ataques de la ventana), qué claves revisó la corrida: solo esas pueden caducar «sin sustento»; las de
    otros periodos siguen hasta su fecha de caducidad."""
    claves = [p.clave_regla for p in propuestos]
    repetidas = sorted({c for c in claves if claves.count(c) > 1})
    if repetidas:
        raise HallazgoInvalido(f"Una corrida produjo la misma clave dos veces: {repetidas}")
    crear: list[tuple[HallazgoPropuesto, int | None]] = []
    caducar: list[tuple[int, str]] = []
    confirmar: list[tuple[int, HallazgoPropuesto]] = []
    for p in propuestos:
        ultimo = ultimos.get(p.clave_regla)
        if ultimo is None:
            crear.append((p, None))
        elif ultimo.caducado:
            crear.append((p, ultimo.id))
        elif ultimo.huella != p.huella:
            caducar.append((ultimo.id, REEMPLAZADO))
            crear.append((p, ultimo.id))
        else:
            confirmar.append((ultimo.id, p))
    corridas = set(reglas_corridas)
    propuestas = set(claves)
    for clave, ultimo in sorted(ultimos.items()):
        regla = regla_de(clave)
        if regla in corridas and clave not in propuestas and not ultimo.caducado:
            revisada = (alcance or {}).get(regla)
            if revisada is None or revisada(clave):
                caducar.append((ultimo.id, SIN_SUSTENTO))
    return Plan(tuple(crear), tuple(caducar), tuple(confirmar))


def vencidos(caducidades: Mapping[int, date], hoy: date) -> list[int]:
    """Los hallazgos vigentes que deben revisarse ya: vencen el día de su caducidad."""
    return sorted(i for i, c in caducidades.items() if c <= hoy)


# --- revisión humana (E5, sesión 2)


@dataclass(frozen=True)
class EnRevision:
    """Un hallazgo guardado, con lo necesario para revisarlo, corregirlo o reemplazarlo."""

    id: int
    hallazgo_id: str
    estado: str
    caducado: bool
    evidencias: int
    oracion: str
    tipo: str
    confianza: str
    comparable: bool | None
    marcas: tuple[str, ...]
    valores: Mapping[str, str]
    caducidad: date
    clave_regla: str | None
    huella_regla: str | None
    reemplaza_id: int | None = None

    @property
    def huella(self) -> str:
        """La huella de lo que dijo la regla: la guardada (si una persona lo corrigió) o la de lo que dice."""
        if self.huella_regla:
            return self.huella_regla
        return calcular_huella(self.tipo, self.oracion, self.confianza, self.comparable, self.marcas)


@dataclass(frozen=True)
class Correccion:
    oracion: str
    tipo: str
    confianza: str
    huella_regla: str | None  # la de la regla que lo produjo; None si no salió de una regla


def corregir(
    h: EnRevision, *, oracion: str, tipo: str | None = None, confianza: str | None = None, hoy: date
) -> Correccion:
    """Otra oración, tipo o confianza con la misma evidencia (decisión del 5 nov). La corrección hereda la
    huella de la regla: mientras la regla diga lo mismo, no la pisa. Ninguna cifra nueva: cada número de la
    oración corregida está en la evidencia o, si el hallazgo no trae sus valores (los del paquete), en la
    oración original."""
    _vigente(h.caducado)
    if h.evidencias < 1:
        raise SinEvidencia("Un hallazgo sin evidencia no se corrige: se queda como borrador")
    texto = " ".join(oracion.split())
    tipo, confianza = tipo or h.tipo, confianza or h.confianza
    if not texto:
        raise HallazgoInvalido("La oración no puede quedar vacía")
    if tipo not in TIPOS:
        raise HallazgoInvalido(f"Tipo de hallazgo fuera de catálogo (D-19): {tipo}")
    if confianza not in CONFIANZAS:
        raise HallazgoInvalido(f"Confianza fuera de catálogo (D-21): {confianza}")
    if (texto, tipo, confianza) == (h.oracion, h.tipo, h.confianza):
        raise HallazgoInvalido("La corrección no cambia nada")
    sueltos = numeros_sin_sustento(texto, {**h.valores, "oracion_original": h.oracion})
    if sueltos:
        raise HallazgoInvalido(f"La oración corregida tiene números que no están en su evidencia: {sueltos}")
    return Correccion(texto, tipo, confianza, h.huella if h.clave_regla else None)


@dataclass(frozen=True)
class Reemplazo:
    """Lo que el sustituto hereda del reemplazado: la identidad de la regla, si la tenía."""

    clave_regla: str | None
    huella_regla: str | None


def reemplazar(viejo: EnRevision, nuevo: EnRevision) -> Reemplazo:
    """Otro hallazgo de la campaña toma el lugar de `viejo` (por ejemplo, uno del paquete en lugar de uno de
    regla que dice lo mismo). El sustituto hereda la clave y la huella de la regla, así una corrida que
    dice lo mismo no hace renacer al reemplazado."""
    if viejo.id == nuevo.id:
        raise HallazgoInvalido("Un hallazgo no se reemplaza a sí mismo")
    _vigente(viejo.caducado)
    _vigente(nuevo.caducado)
    if nuevo.estado == DESCARTADO:
        raise HallazgoInvalido("El sustituto está descartado")
    if nuevo.reemplaza_id is not None:
        raise HallazgoInvalido("El sustituto ya reemplaza a otro hallazgo")
    if viejo.clave_regla and nuevo.clave_regla:
        raise HallazgoInvalido("Los dos salieron de reglas: cada regla renueva el suyo")
    if viejo.clave_regla:
        return Reemplazo(viejo.clave_regla, viejo.huella)
    return Reemplazo(None, None)
