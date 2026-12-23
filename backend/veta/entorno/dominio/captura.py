"""Captura por fragmento (E10, sesión 2): reglas puras de la afirmación, la señal ciudadana y las marcas del
detector de nombres.

Base: `recoleccion/5_extraccion/INSTRUCCIONES_EXTRACCION.md` y su validador (`x1_validar_integrar.py`), con
lo decidido el 9 nov 2026:

- **Catálogos cerrados elegidos de una lista.** Actor, localizador, forma, tipo, concreción, confianza y
  municipios fuera de catálogo no se aceptan (el formulario solo ofrece valores válidos; si llegan, es un
  error). Un ataque o una defensa sin blanco tampoco.
- **RF-G-05:** tema, blancos y actores mencionados aceptan un valor nuevo: la afirmación se guarda igual,
  «por clasificar», y el valor queda propuesto al operador.
- **RT-18:** la cita directa se compara con su fragmento exacto (como en E2); por debajo del umbral se guarda
  «por verificar» con su coincidencia. Nada se detiene por eso.
- **Estado por omisión** (contrato de datos): video → `por_verificar_audio`; registro oficial → `verificado`;
  lo demás → `por_verificar_fuente`.
- **Cifras citadas** (opcional): indicador, valor (o rango) y unidad; entran «por verificar» para compararlas
  después con la fuente oficial (RF-M3-14). El texto libre `datos_citados` se conserva como en el prototipo.
- **Señal ciudadana** (RF-M2-04): tipo, tema, municipios y quién la formula, todos de catálogo, sin nombres
  ni notas libres (R5). Puede ser de un fragmento o del documento completo.
  Lleva su `asunto` (de qué se queja la gente, corto y sin nombres de particulares; contrato 1.2).
- **Percepción** (contrato 1.3): lo que se dice de un actor, un partido o un gobierno, con tono y quién lo
  dice por categoría. Su cita se compara con el fragmento; por debajo del umbral entra «por verificar».
- **Marcas del detector** (ADR-033): el operador decide si es una persona del público (se reemplaza por la
  marca), un actor público o no es un nombre (la marca se quita).
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal

from veta.entorno.dominio.anonimizacion import MARCA
from veta.entorno.dominio.discurso import QUIEN_PERCEPCION, TEMA_POR_CLASIFICAR, TONOS_PERCEPCION
from veta.entorno.dominio.fragmentos import cobertura_de_cita

__all__ = [
    "DECISIONES",
    "LARGO_ASUNTO",
    "TEMA_POR_CLASIFICAR",
    "TIPOS_CON_BLANCO",
    "AfirmacionEvaluada",
    "CapturaInvalida",
    "CatalogosCaptura",
    "EntradaAfirmacion",
    "EntradaCifra",
    "EntradaPercepcion",
    "EntradaSenal",
    "Marca",
    "PercepcionEvaluada",
    "estado_por_omision",
    "evaluar_afirmacion",
    "evaluar_percepcion",
    "evaluar_senal",
    "limpiar_asunto",
    "resolver_marca",
    "siguiente_afirmacion_id",
]

TIPOS_CON_BLANCO = ("ataque", "defensa")
CITA_DIRECTA = "cita_directa"
CONFIANZA_NO_APLICA = "na"
DECISIONES = ("persona", "publico", "no_nombre")
LARGO_ASUNTO = 120
LARGO_CITA = 400


def limpiar_asunto(asunto: str) -> str:
    """El asunto con los espacios normalizados (como lo deja el importador del paquete)."""
    return " ".join((asunto or "").split())


class CapturaInvalida(ValueError):
    """Lo capturado no se puede guardar; `errores` dice qué campo y por qué (todos juntos)."""

    def __init__(self, errores: Sequence[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = tuple(errores)


@dataclass(frozen=True)
class CatalogosCaptura:
    actores: frozenset[str]
    temas: frozenset[str]
    blancos: frozenset[str]
    formas: frozenset[str]
    tipos: frozenset[str]
    concreciones: frozenset[str]
    confianzas: frozenset[str]
    municipios: frozenset[str]
    tipos_senal: frozenset[str]
    formulada_por: frozenset[str]
    sectores: frozenset[str] = frozenset()  # E9 (RF-M3-10)


@dataclass(frozen=True)
class EntradaCifra:
    indicador: str
    valor: Decimal
    valor_maximo: Decimal | None
    unidad: str
    periodo: str


@dataclass(frozen=True)
class EntradaAfirmacion:
    actor: str
    localizador: str
    forma: str
    texto: str
    tema: str
    subtema: str
    tipo: str
    concrecion: str
    hablante_confianza: str | None
    municipios: tuple[str, ...]
    actores_mencionados: tuple[str, ...]
    blancos: tuple[str, ...]
    datos_citados: str
    notas: str
    cifras: tuple[EntradaCifra, ...] = ()
    sectores: tuple[str, ...] = ()  # opcional; catálogo cerrado (E9, RF-M3-10)


@dataclass(frozen=True)
class AfirmacionEvaluada:
    tema: str
    hablante_confianza: str
    municipios: tuple[str, ...]
    mencionados: tuple[str, ...]
    blancos: tuple[str, ...]
    propuestos: tuple[tuple[str, str], ...]  # (campo, valor)
    coincidencia: Decimal | None
    estado_verificacion: str
    avisos: tuple[str, ...]
    sectores: tuple[str, ...] = ()

    @property
    def por_clasificar(self) -> bool:
        return bool(self.propuestos)


@dataclass(frozen=True)
class EntradaSenal:
    tipo: str
    tema: str
    municipios: tuple[str, ...]
    formulada_por: str
    localizador: str | None
    asunto: str  # de qué se queja la gente, sin nombres de particulares (máx. `LARGO_ASUNTO`)


@dataclass(frozen=True)
class EntradaPercepcion:
    localizador: str
    municipio: str | None  # vacío o None = estatal
    sobre: str  # actor del catálogo o blanco (gobierno, partido…)
    tono: str
    quien: str
    tema: str
    asunto: str
    cita: str


@dataclass(frozen=True)
class PercepcionEvaluada:
    municipio: str | None
    asunto: str
    cita: str
    coincidencia: Decimal
    cita_coincide: bool
    avisos: tuple[str, ...]


@dataclass(frozen=True)
class Marca:
    """Un tramo que el detector marcó en un fragmento (posiciones en su texto; nunca el nombre)."""

    localizador: str
    inicio: int
    fin: int


def estado_por_omision(tipo_documento: str) -> str:
    if tipo_documento == "video":
        return "por_verificar_audio"
    if tipo_documento == "legislativo":
        return "verificado"
    return "por_verificar_fuente"


def _unicos(valores: Iterable[str]) -> tuple[str, ...]:
    vistos: dict[str, None] = {}
    for v in valores:
        limpio = (v or "").strip()
        if limpio:
            vistos.setdefault(limpio, None)
    return tuple(vistos)


def _coincidencia(cita: str, fragmento: str) -> Decimal:
    return Decimal(str(cobertura_de_cita(cita, fragmento))).quantize(Decimal("0.001"), ROUND_HALF_UP)


def evaluar_afirmacion(
    e: EntradaAfirmacion,
    fragmentos: Mapping[str, str],
    tipo_documento: str,
    cat: CatalogosCaptura,
    umbral_cita: Decimal,
) -> AfirmacionEvaluada:
    errores: list[str] = []
    if e.localizador not in fragmentos:
        errores.append(f"localizador: «{e.localizador}» no es un fragmento de este documento")
    if e.actor not in cat.actores:
        errores.append(f"actor: «{e.actor}» no está en el catálogo de actores")
    if e.forma not in cat.formas:
        errores.append(f"forma: «{e.forma}» no es una forma válida")
    if e.tipo not in cat.tipos:
        errores.append(f"tipo: «{e.tipo}» no es un tipo válido")
    if e.concrecion not in cat.concreciones:
        errores.append(f"concrecion: «{e.concrecion}» no es una concreción válida")
    if not e.texto.strip():
        errores.append("texto: la afirmación está vacía")
    tema = e.tema.strip()
    if not tema:
        errores.append("tema: falta el tema")

    if tipo_documento == "video":
        confianza = e.hablante_confianza or ""
        if confianza == CONFIANZA_NO_APLICA or confianza not in cat.confianzas:
            errores.append(
                "hablante_confianza: en un video di si es seguro que habla el actor (alta, media o baja)"
            )
    else:
        confianza = CONFIANZA_NO_APLICA

    municipios = _unicos(e.municipios)
    fuera = [m for m in municipios if m not in cat.municipios]
    if fuera:
        errores.append(f"municipios: {', '.join(fuera)} no son municipios del catálogo")

    sectores = _unicos(e.sectores)
    fuera = [x for x in sectores if x not in cat.sectores]
    if fuera:
        errores.append(f"sectores: {', '.join(fuera)} no están en el catálogo de sectores")

    propuestos: list[tuple[str, str]] = []
    if tema and tema not in cat.temas:
        propuestos.append(("tema", tema))
        tema = TEMA_POR_CLASIFICAR
    blancos_todos = _unicos(e.blancos)
    blancos = tuple(b for b in blancos_todos if b in cat.blancos)
    propuestos += [("blanco", b) for b in blancos_todos if b not in cat.blancos]
    if e.tipo in TIPOS_CON_BLANCO and not blancos_todos:
        errores.append("blancos: un ataque o una defensa necesitan a quién van dirigidos")
    mencionados_todos = _unicos(e.actores_mencionados)
    mencionados = tuple(a for a in mencionados_todos if a in cat.actores)
    propuestos += [("actor_mencionado", a) for a in mencionados_todos if a not in cat.actores]

    for i, c in enumerate(e.cifras, 1):
        if not c.indicador.strip() or not c.unidad.strip():
            errores.append(f"cifras: la cifra {i} necesita indicador y unidad")
        if c.valor_maximo is not None and c.valor_maximo < c.valor:
            errores.append(f"cifras: en la cifra {i}, el máximo es menor que el valor")

    if errores:
        raise CapturaInvalida(errores)

    estado = estado_por_omision(tipo_documento)
    avisos: list[str] = []
    coincidencia: Decimal | None = None
    if e.forma == CITA_DIRECTA:
        coincidencia = _coincidencia(e.texto, fragmentos[e.localizador])
        if coincidencia < umbral_cita:
            if estado == "verificado":
                estado = "por_verificar_fuente"
            avisos.append(
                f"La cita coincide {coincidencia * 100:.0f} % con el fragmento {e.localizador}: "
                "se guarda por verificar."
            )
    if propuestos:
        avisos.append("Hay valores fuera de catálogo: la afirmación queda por clasificar.")
    return AfirmacionEvaluada(
        tema=tema,
        hablante_confianza=confianza,
        municipios=municipios,
        mencionados=mencionados,
        blancos=blancos,
        propuestos=tuple(propuestos),
        coincidencia=coincidencia,
        estado_verificacion=estado,
        avisos=tuple(avisos),
        sectores=sectores,
    )


def evaluar_senal(e: EntradaSenal, fragmentos: Mapping[str, str], cat: CatalogosCaptura) -> tuple[str, ...]:
    """Los municipios de la señal (una fila por municipio). Lanza `CapturaInvalida` con todos los errores."""
    errores: list[str] = []
    if e.tipo not in cat.tipos_senal:
        errores.append(f"tipo: «{e.tipo}» no es un tipo de señal válido")
    if e.tema not in cat.temas:
        errores.append(f"tema: «{e.tema}» no está en el catálogo de temas")
    if e.formulada_por not in cat.formulada_por:
        errores.append(f"formulada_por: «{e.formulada_por}» no es un valor válido")
    errores += _errores_asunto(e.asunto)
    if e.localizador is not None and e.localizador not in fragmentos:
        errores.append(f"localizador: «{e.localizador}» no es un fragmento de este documento")
    municipios = _unicos(e.municipios)
    if not municipios:
        errores.append("municipios: la señal necesita al menos un municipio")
    fuera = [m for m in municipios if m not in cat.municipios]
    if fuera:
        errores.append(f"municipios: {', '.join(fuera)} no son municipios del catálogo")
    if errores:
        raise CapturaInvalida(errores)
    return municipios


def _errores_asunto(asunto: str) -> list[str]:
    limpio = limpiar_asunto(asunto)
    if not limpio:
        return ["asunto: di de qué se queja la gente (sin nombres de particulares)"]
    if len(limpio) > LARGO_ASUNTO:
        return [f"asunto: debe tener como máximo {LARGO_ASUNTO} caracteres"]
    return []


def evaluar_percepcion(
    e: EntradaPercepcion, fragmentos: Mapping[str, str], cat: CatalogosCaptura, umbral_cita: Decimal
) -> PercepcionEvaluada:
    """Valida la percepción con los catálogos del contrato 1.3. Lanza `CapturaInvalida` con todos los errores.
    `sobre` solo puede ser un actor o un blanco del catálogo (R4, R5); la cita se compara con su fragmento."""
    errores: list[str] = []
    if e.localizador not in fragmentos:
        errores.append(f"localizador: «{e.localizador}» no es un fragmento de este documento")
    municipio = (e.municipio or "").strip() or None
    if municipio is not None and municipio not in cat.municipios:
        errores.append(f"municipio: «{municipio}» no es un municipio del catálogo (vacío = estatal)")
    if e.sobre not in cat.actores and e.sobre not in cat.blancos:
        errores.append(f"sobre: «{e.sobre}» no está en el catálogo de actores ni en el de blancos")
    if e.tono not in TONOS_PERCEPCION:
        errores.append(f"tono: «{e.tono}» no es un tono válido")
    if e.quien not in QUIEN_PERCEPCION:
        errores.append(f"quien: «{e.quien}» no es un valor válido")
    if e.tema not in cat.temas:
        errores.append(f"tema: «{e.tema}» no está en el catálogo de temas")
    errores += _errores_asunto(e.asunto)
    cita = " ".join(e.cita.split())
    if not cita:
        errores.append("cita: copia la frase del fragmento en que se basa la percepción")
    elif len(cita) > LARGO_CITA:
        errores.append(f"cita: debe tener como máximo {LARGO_CITA} caracteres")
    if errores:
        raise CapturaInvalida(errores)
    coincidencia = _coincidencia(cita, fragmentos[e.localizador])
    coincide = coincidencia >= umbral_cita
    avisos = (
        ()
        if coincide
        else (
            f"La cita coincide {coincidencia * 100:.0f} % con el fragmento {e.localizador}: "
            "se guarda por verificar.",
        )
    )
    return PercepcionEvaluada(
        municipio=municipio,
        asunto=limpiar_asunto(e.asunto),
        cita=cita,
        coincidencia=coincidencia,
        cita_coincide=coincide,
        avisos=avisos,
    )


_ID_AFIRMACION = re.compile(r"(?P<lote>.+)-(?P<n>\d{3,})")


def siguiente_afirmacion_id(lote_id: str, existentes: Iterable[str]) -> str:
    """`<lote>-<nnn>`, como el prototipo; nunca reutiliza un número (aunque la afirmación se haya quitado)."""
    numeros = [int(m["n"]) for x in existentes if (m := _ID_AFIRMACION.fullmatch(x)) and m["lote"] == lote_id]
    return f"{lote_id}-{max(numeros, default=0) + 1:03d}"


def resolver_marca(
    texto: str, marcas: Sequence[Marca], marca: Marca, decision: str
) -> tuple[str, list[Marca]]:
    """(texto nuevo del fragmento de `marca`, marcas que quedan). `persona` reemplaza el tramo por la marca
    y corre las posiciones de las demás marcas del mismo fragmento; `publico` y `no_nombre` solo la quitan."""
    if decision not in DECISIONES:
        raise CapturaInvalida([f"decision: «{decision}» no es una decisión válida"])
    if marca not in marcas:
        raise CapturaInvalida(["marca: ese tramo no está marcado (quizá ya se resolvió)"])
    restantes = [m for m in marcas if m != marca]
    if decision != "persona":
        return texto, restantes
    nuevo = texto[: marca.inicio] + MARCA + texto[marca.fin :]
    corrida = len(MARCA) - (marca.fin - marca.inicio)
    movidas = [
        replace(m, inicio=m.inicio + corrida, fin=m.fin + corrida)
        if m.localizador == marca.localizador and m.inicio >= marca.fin
        else m
        for m in restantes
    ]
    return nuevo, movidas
