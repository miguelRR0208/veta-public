"""Reglas del entregable (E5, sesión 3; RF-G-08, RT-08, R7, L-05, IC-17, ADR-007).

- **Qué se exporta y en qué formato** (decisiones del 5 nov): el resumen municipal y los hallazgos revisados
  en PDF y PNG vertical (los que se mandan por mensajería); el diagnóstico territorial y el escenario de
  alianza en PDF, y sus tablas en CSV o Excel. E9 (sesión 4): el reporte semanal (de una semana cerrada, de
  lunes a domingo) y la ficha de rival, los dos en PDF y PNG (decisión del 11 nov). `tabla` llega en E11.
- **Todo archivo lleva** campaña, fecha, fuentes, destinatario y la marca «uso interno» (RT-08).
- **Solo hallazgos revisados y vigentes** (R7). La regla es la misma de `hallazgos` (`exportable`); aquí se
  repite porque el dominio no conoce a otros módulos, y la consulta también filtra.
- **Veda de encuestas (L-05):** desde `dias_veda` días antes de la jornada hasta la jornada (la ley la
  extiende hasta el cierre de las casillas) no se exporta un entregable que lleve encuestas. Sin jornada
  configurada no hay veda.
- **Topes del resumen municipal** (decisión del 5 nov, para que quepa en una carta): hasta 5 destacados,
  6 datos citables y 4 hallazgos, con «y n más».
- **Resumen informativo** (E11, sesión 3; RF-M2-03): PDF carta y PNG vertical, sin mapa. Encabezado con
  datos básicos, línea electoral, lugar en la prioridad y cobertura del candidato; datos para citar (una
  cifra por tema, hasta 6, y los temas sin cifra municipal en una línea); lo que se dice aquí (conteo por
  actor, 3 temas y 2 citas); lo que se pide (3 temas, con documentos, medio propio y la nota R10); visitas
  (total, la última y las 3 más recientes) y fuentes. **VETA informa, no sugiere agenda ni qué decir**: ningún
  texto fijo ni sección del resumen lleva las palabras de `PALABRAS_AGENDA`.
"""

import hashlib
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

TIPOS: dict[str, str] = {
    "resumen_municipal": "Resumen municipal",
    "hallazgos": "Hallazgos revisados",
    "diagnostico": "Diagnóstico territorial",
    "escenarios": "Escenario de alianza",
    "reporte_semanal": "Reporte semanal",
    "ficha_rival": "Ficha de rival",
    "resumen_informativo": "Resumen informativo",
}
# Los entregables de un municipio (llevan la clave INEGI).
MUNICIPALES = ("resumen_municipal", "resumen_informativo")
FORMATOS: dict[str, tuple[str, ...]] = {
    "resumen_municipal": ("pdf", "png"),
    "hallazgos": ("pdf", "png"),
    "diagnostico": ("pdf", "csv", "xlsx"),
    "escenarios": ("pdf", "csv", "xlsx"),
    "reporte_semanal": ("pdf", "png"),
    "ficha_rival": ("pdf", "png"),
    "resumen_informativo": ("pdf", "png"),
}
IMPRESOS = ("pdf", "png")
TABLAS = ("csv", "xlsx")
MARCA = "USO INTERNO"
LARGO_DESTINATARIO = 120
MAXIMO_SELECCION = 200
TOPE_DESTACADOS = 5
TOPE_CITABLES = 6
TOPE_HALLAZGOS = 4
TOPE_PRIORIDAD = 10
# E9 (decisión del 11 nov): 3 elementos por sección del reporte y de la ficha, con «y n más».
TOPE_CONVERSACION = 3
# E11, sesión 3: topes del resumen informativo para que quepa en una carta, con «y n más».
TOPE_ACTORES_INFORMATIVO = 4
TOPE_TEMAS_INFORMATIVO = 3
TOPE_CITAS_INFORMATIVO = 2
TOPE_VISITAS_INFORMATIVO = 3
NOTA_DEMANDA = (
    "Señal de quien publica (notas y transcripciones públicas), no encuesta ni medición de opinión (R10). "
    "Cada cifra es un número de documentos; el medio propio se cuenta aparte."
)
# Lo que el resumen informativo nunca dice (RF-M2-03: informa, no sugiere agenda ni qué decir).
PALABRAS_AGENDA = (
    "agenda",
    "mensaje",
    "sugerimos",
    "sugerencia",
    "recomendamos",
    "recomendación",
    "recomendaciones",
    "conviene",
    "debería",
    "deberá",
    "qué decir",
    "qué hacer",
    "brief",
    "kit de discurso",
    "puntos de conversación",
    "línea discursiva",
)
NOTA_CONVERSACION = (
    "Señales de quien publica (actores y medios), no medición de opinión ni encuesta (R10). El medio propio "
    "se cuenta aparte y no es cobertura independiente (R8)."
)
REVISADO = "revisado"
TIPOS_ENCUESTA = ("encuesta", "encuesta_resultado")  # D-tipo de evidencia que trae encuestas (L-05)
NOTA_R10 = "Describe patrones agregados de los municipios, no de las personas: no es pronóstico ni encuesta."
LEYENDA_ESCENARIO = "Escenario: no es pronóstico ni encuesta."
# Componentes del índice de prioridad (E4), en el orden de la pantalla; el valor es el peso que les toca.
COMPONENTES: dict[str, str] = {
    "oportunidad": "peso_oportunidad",
    "peso_electoral": "peso_electoral",
    "necesidad": "peso_necesidad",
    "deficit_atencion": "peso_atencion",
    "quejas": "peso_quejas",
}
_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_CVEGEO_MUNICIPIO = re.compile(r"^\d{5}$")
_ID_HALLAZGO = re.compile(r"^[a-z]-\d{1,8}$")
_CLAVE_ACTOR = re.compile(r"^[a-z][a-z0-9_]{0,59}$")
_CONFIANZA = {"alta": 0, "media": 1, "baja": 2}


class EntregableInvalido(ValueError):
    """La solicitud no se puede atender tal como viene (422)."""


class NoExportable(EntregableInvalido):
    """Lleva algo que no pasó la revisión humana o ya caducó (R7)."""


class EnVeda(EntregableInvalido):
    """Lleva encuestas y hoy es día de veda (L-05)."""


class NoEncontrado(LookupError):
    """El municipio, el escenario o la exportación no existen en la campaña (404)."""


# ------------------------------------------------------------------------------------------- solicitud


@dataclass(frozen=True)
class Solicitud:
    tipo: str
    formato: str
    destinatario: str
    cvegeo: str | None = None
    escenario_id: int | None = None
    hallazgos: tuple[str, ...] | None = None  # solo la vista de hallazgos; vacío = todos los exportables
    semana: date | None = None  # reporte semanal: el lunes de la semana (cerrada)
    actor: str | None = None  # ficha de rival: la clave del actor

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS:
            raise EntregableInvalido(f"No hay entregable «{self.tipo[:40]}»")
        if self.formato not in FORMATOS[self.tipo]:
            raise EntregableInvalido(
                f"El {TIPOS[self.tipo].lower()} se exporta en {', '.join(FORMATOS[self.tipo]).upper()}"
            )
        destinatario = " ".join(self.destinatario.split()) if "\n" not in self.destinatario else ""
        if not destinatario or len(destinatario) > LARGO_DESTINATARIO or "\r" in self.destinatario:
            raise EntregableInvalido(
                f"Escribe para quién es, en una línea de hasta {LARGO_DESTINATARIO} caracteres"
            )
        object.__setattr__(self, "destinatario", destinatario)
        self._validar_objeto()

    def _validar_objeto(self) -> None:
        if self.tipo in MUNICIPALES:
            if self.cvegeo is None or not _CVEGEO_MUNICIPIO.match(self.cvegeo):
                raise EntregableInvalido(
                    f"El {TIPOS[self.tipo].lower()} necesita la clave INEGI del municipio"
                )
        elif self.cvegeo is not None:
            raise EntregableInvalido("Solo los resúmenes municipal e informativo son de un municipio")
        if self.tipo == "escenarios":
            if self.escenario_id is None or self.escenario_id < 1:
                raise EntregableInvalido("Elige el escenario de alianza")
        elif self.escenario_id is not None:
            raise EntregableInvalido("Solo el escenario de alianza lleva escenario")
        if self.tipo == "reporte_semanal":
            if self.semana is None or self.semana.weekday() != 0:
                raise EntregableInvalido("El reporte semanal se pide con el lunes de la semana")
        elif self.semana is not None:
            raise EntregableInvalido("Solo el reporte semanal lleva semana")
        if self.tipo == "ficha_rival":
            if self.actor is None or not _CLAVE_ACTOR.match(self.actor):
                raise EntregableInvalido("Elige el rival de la ficha")
        elif self.actor is not None:
            raise EntregableInvalido("Solo la ficha de rival lleva actor")
        if self.hallazgos is None:
            return
        if self.tipo != "hallazgos":
            raise EntregableInvalido("Solo la vista de hallazgos revisados elige hallazgos")
        unicos = tuple(dict.fromkeys(self.hallazgos))
        if not unicos or len(unicos) > MAXIMO_SELECCION:
            raise EntregableInvalido(f"Elige de 1 a {MAXIMO_SELECCION} hallazgos, o ninguno para todos")
        if any(not _ID_HALLAZGO.match(h) for h in unicos):
            raise EntregableInvalido("Los hallazgos se eligen por su id (r-…, h-…, p-…)")
        object.__setattr__(self, "hallazgos", unicos)

    @property
    def clave(self) -> str | None:
        """Lo que distingue al archivo: el municipio, el escenario, la semana o el rival."""
        if self.cvegeo is not None:
            return self.cvegeo
        if self.semana is not None:
            return self.semana.isoformat()
        if self.actor is not None:
            return self.actor
        return None if self.escenario_id is None else f"e{self.escenario_id}"

    def parametros(self) -> dict[str, Any]:
        """Lo que se guarda en `operacion.exportacion.parametros` para generar el archivo después."""
        datos: dict[str, Any] = {}
        if self.cvegeo is not None:
            datos["cvegeo"] = self.cvegeo
        if self.escenario_id is not None:
            datos["escenario_id"] = self.escenario_id
        if self.hallazgos is not None:
            datos["hallazgos"] = list(self.hallazgos)
        if self.semana is not None:
            datos["semana"] = self.semana.isoformat()
        if self.actor is not None:
            datos["actor"] = self.actor
        return datos

    @classmethod
    def desde_parametros(
        cls, tipo: str, formato: str, destinatario: str, parametros: Mapping[str, Any]
    ) -> "Solicitud":
        hallazgos = parametros.get("hallazgos")
        escenario = parametros.get("escenario_id")
        semana = parametros.get("semana")
        return cls(
            tipo,
            formato,
            destinatario,
            cvegeo=parametros.get("cvegeo"),
            escenario_id=None if escenario is None else int(escenario),
            hallazgos=None if hallazgos is None else tuple(str(h) for h in hallazgos),
            semana=None if semana is None else date.fromisoformat(str(semana)),
            actor=parametros.get("actor"),
        )


# ------------------------------------------------------------------------------------------------ veda


def en_veda(hoy: date, fecha_jornada: date | None, dias_veda: int) -> bool:
    if fecha_jornada is None:
        return False
    return fecha_jornada - timedelta(days=dias_veda) <= hoy <= fecha_jornada


def validar_veda(*, con_encuestas: bool, hoy: date, fecha_jornada: date | None, dias_veda: int) -> None:
    if con_encuestas and en_veda(hoy, fecha_jornada, dias_veda):
        assert fecha_jornada is not None  # noqa: S101  en_veda ya lo exige
        inicio = fecha_jornada - timedelta(days=dias_veda)
        raise EnVeda(
            "Lleva encuestas y estamos en veda (del "
            f"{fecha_larga(inicio)} al {fecha_larga(fecha_jornada)}, L-05): no se exporta"
        )


# -------------------------------------------------------------------------------- exportables (R7)


@dataclass(frozen=True)
class HallazgoParaEntregable:
    hallazgo_id: str
    estado: str
    caducado: bool
    confianza: str
    fecha: date


def exportable(estado: str, *, caducado: bool) -> bool:
    """Solo sale lo revisado por una persona y vigente (R7, RT-08); igual que `hallazgos`."""
    return estado == REVISADO and not caducado


def elegir_exportables[H: HallazgoParaEntregable](
    hallazgos: Sequence[H], pedidos: tuple[str, ...] | None
) -> list[H]:
    """Sin selección, los exportables. Con selección, esos y solo si todos son exportables."""
    if pedidos is None:
        elegidos = [h for h in hallazgos if exportable(h.estado, caducado=h.caducado)]
        if not elegidos:
            raise NoExportable("No hay hallazgos revisados y vigentes que exportar")
        return elegidos
    por_id = {h.hallazgo_id: h for h in hallazgos}
    faltan = [p for p in pedidos if p not in por_id]
    if faltan:
        raise NoExportable(f"No existen en la campaña: {', '.join(faltan)}")
    fuera = [p for p in pedidos if not exportable(por_id[p].estado, caducado=por_id[p].caducado)]
    if fuera:
        raise NoExportable(f"Sin revisar o caducados (R7): {', '.join(fuera)}")
    return [por_id[p] for p in pedidos]


# ------------------------------------------------------------------------------- selección y topes


def ordenar_hallazgos[H: HallazgoParaEntregable](hallazgos: Iterable[H]) -> list[H]:
    """Primero la confianza más alta y, dentro de ella, lo más reciente."""
    return sorted(
        hallazgos, key=lambda h: (_CONFIANZA.get(h.confianza, 3), -h.fecha.toordinal(), h.hallazgo_id)
    )


def ordenar_destacados[D](destacados: Iterable[D], *, clave: Callable[[D], tuple[str, str, bool]]) -> list[D]:
    """Primero los indicadores de necesidad de la campaña, luego los extremos y después los cambios.

    `clave` da (indicador, regla, es de necesidad)."""

    def orden(d: D) -> tuple[bool, bool, str, str]:
        indicador, regla, necesidad = clave(d)
        return (not necesidad, not regla.startswith("extremo"), indicador, regla)

    return sorted(destacados, key=orden)


def primeros[T](elementos: Sequence[T], tope: int) -> tuple[list[T], int]:
    """Los primeros `tope` y cuántos quedan fuera («y n más»)."""
    return list(elementos[:tope]), max(len(elementos) - tope, 0)


# --------------------------------------------------------------------------- componente dominante


def componente_dominante(valores: Mapping[str, Decimal | None], pesos: Mapping[str, Decimal]) -> str | None:
    """El componente que más aporta al índice (peso × valor); empate en el orden de la pantalla."""
    aportes = [
        (pesos.get(c, Decimal(0)) * v, -i, c)
        for i, c in enumerate(COMPONENTES)
        if (v := valores.get(c)) is not None
    ]
    return max(aportes)[2] if aportes else None


# -------------------------------------------------------------------------- marca, fuentes, archivo


def fecha_larga(d: date) -> str:
    return f"{d.day} de {_MESES[d.month - 1]} de {d.year}"


def marca(campana: str, fecha: date) -> str:
    return f"{MARCA} · {campana} · {fecha_larga(fecha)}"


@dataclass(frozen=True, order=True)
class Fuente:
    """De dónde sale lo impreso: la versión de bronce de cada dato (`operacion.linaje` llega en E6)."""

    institucion: str
    conjunto: str
    fecha_corte: date | None = field(default=None)
    fecha_publicacion: date | None = field(default=None)

    def texto(self) -> str:
        partes = [self.institucion, self.conjunto]
        if self.fecha_corte is not None:
            partes.append(f"corte {fecha_larga(self.fecha_corte)}")
        elif self.fecha_publicacion is not None:
            partes.append(f"publicada el {fecha_larga(self.fecha_publicacion)}")
        return " · ".join(partes)


def textos_fuentes(fuentes: Iterable[Fuente], otras: Iterable[str] = ()) -> tuple[str, ...]:
    return tuple(sorted({f.texto() for f in fuentes} | set(otras)))


@dataclass(frozen=True)
class Cita:
    """Cómo se cita la evidencia de un hallazgo en lo impreso: medio o fuente, fecha y localizador, sin
    copiar el texto (L-14). La fecha de una nota se rotula como fecha de publicación (R11)."""

    fuente: str
    fecha: date | None
    es_publicacion: bool
    localizador: str | None

    def texto(self) -> str:
        partes = [self.fuente]
        if self.fecha is not None:
            prefijo = "publicada el" if self.es_publicacion else "del"
            partes.append(f"{prefijo} {fecha_larga(self.fecha)}")
        if self.localizador:
            partes.append(self.localizador)
        return " · ".join(partes)


def palabras_de_agenda(texto: str) -> list[str]:
    """Las palabras de agenda o de mensaje que aparecen en un texto (sin distinguir mayúsculas)."""
    bajo = texto.lower()
    return [p for p in PALABRAS_AGENDA if re.search(rf"(?<!\w){re.escape(p)}(?!\w)", bajo)]


def nombre_archivo(tipo: str, formato: str, momento: datetime, clave: str | None) -> str:
    medio = f"-{clave}" if clave else ""
    return f"veta-{tipo}{medio}-{momento:%Y%m%d-%H%M%S}.{formato}"


def huella(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


@dataclass(frozen=True)
class Tabla:
    """La tabla de un entregable para CSV o Excel."""

    columnas: tuple[str, ...]
    filas: tuple[tuple[str | int | None, ...], ...]


# ------------------------------------------------------------------------------------- reporte semanal


def ultima_semana_cerrada(hoy: date) -> date:
    """Lunes de la última semana completa (de lunes a domingo) antes de `hoy`."""
    return hoy - timedelta(days=hoy.weekday() + 7)


def validar_semana(semana: date, hoy: date) -> None:
    if semana > ultima_semana_cerrada(hoy):
        raise EntregableInvalido(
            f"El reporte es de una semana cerrada: la más reciente empieza el "
            f"{fecha_larga(ultima_semana_cerrada(hoy))}"
        )
