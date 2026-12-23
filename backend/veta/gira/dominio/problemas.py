"""«Dolor y demanda» por problema concreto (RF-M2-04, UI-14; rediseño del 3 dic 2026): reglas puras.

**La unidad es el asunto** (el problema en palabras de quien lo publica, lista viva), no el tema ni el
documento: contar documentos por tema medía la cobertura de los medios y repetía la misma noticia. Por asunto
se cuenta:

- **municipios** en que aparece;
- **fuentes distintas**: medios distintos (prensa, video, registros) o grupos y páginas distintos (redes; el
  nombre viene en el título «Publicación en el grupo «X» (N miembros)» o «… en la página «X» (N
  seguidores)»). La misma nota, o varias notas del mismo medio, cuentan una vez;
- **señales** (filas) y quién las plantea (ciudadanía, organización, autoridad, medio), como desglose.

El orden es por **amplitud** = municipios × fuentes (desempate por señales y luego por asunto).
**Persistente**: aparece en 2 o más meses distintos de toda su historia. **Nuevo**: su primera señal es de los
últimos 30 días. Ambos miran toda la historia (con los mismos filtros), no solo el periodo, para que un
periodo corto no haga «nuevo» lo que lleva meses.

Son señales de lo que se publica, nunca una encuesta (R10, R11); un municipio sin señales es «sin
cobertura», no 0. Sin nombres de personas (R5): la cita de ejemplo ya viene anonimizada y solo se usa si
está verificada contra su párrafo. El resumen por municipio es una plantilla, no IA.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

NOTA_HONESTIDAD = (
    "Son señales de lo que se publica, no una encuesta. Que un municipio no tenga señales no significa que "
    "no tenga problemas."
)
NOTA_REDES = (
    "Publicaciones públicas de grupos y páginas de Facebook, anonimizadas. Muestra lo que se comenta, "
    "no cuánta gente lo piensa."
)
DIAS_NUEVO = 30
MESES_PERSISTENTE = 2
# R-17 (9 dic 2026): las dos voces de un problema, por separado y sin porcentajes. La proporción entre ellas
# dice sobre todo de dónde se recolectó (la prensa da voz a la autoridad; las redes, a la ciudadanía).
VOCES = {
    "gente": frozenset({"ciudadania", "organizacion"}),
    "autoridad_medio": frozenset({"autoridad", "medio"}),
}
ASUNTOS_POR_MUNICIPIO = 3
ASUNTOS_POR_SOBRE = 3

# Filtro «Quién lo dice». La demanda usa formulada_por (D-30) y la percepción `quien` (contrato 1.3); un
# político, un columnista o el propio partido cuentan con medios y autoridades. «no_se_sabe» solo en «todos».
QUIEN = {
    "todos": None,
    "gente": frozenset({"ciudadania"}),
    "organizaciones": frozenset({"organizacion"}),
    "medios_autoridades": frozenset({"medio", "autoridad", "columnista", "politico", "partido_propio"}),
}
FUENTES = ("todas", "prensa", "redes")
TIPO_REDES = "redes"

# Títulos de redes del paquete: «Publicación en el grupo «X» (N miembros)» y «Publicación en la página «X» (N
# seguidores)». «Publicación en Facebook (grupo o página no identificado…)» no dice el origen: cuenta como
# Facebook.
_ORIGEN_REDES = re.compile(r"\b(grupo|p[aá]gina)\s+«([^»]+)»", re.IGNORECASE)
_NO_PALABRA = re.compile(r"[^\w\s]")


@dataclass(frozen=True)
class SenalDetalle:
    """Una fila de `lectura.demanda_senal` (de `entorno`): una señal vigente de un documento vigente."""

    id: int
    cvegeo: str
    tema: str
    asunto: str
    tipo: str
    formulada_por: str
    documento_id: int
    fecha: date
    documento_tipo: str
    documento_titulo: str
    medio_clave: str
    medio_nombre: str
    cita: str | None
    cita_verificada: bool


@dataclass(frozen=True)
class PercepcionLeida:
    """Una fila de `lectura.percepcion`: lo que se dice de un actor o un gobierno (cvegeo nulo = estatal)."""

    id: int
    cvegeo: str | None
    sobre: str
    sobre_nombre: str
    sobre_tipo: str
    tono: str
    quien: str
    tema: str
    asunto: str
    documento_id: int
    fecha: date
    documento_tipo: str
    documento_titulo: str
    medio_clave: str
    medio_nombre: str
    cita: str | None
    cita_verificada: bool


@dataclass(frozen=True)
class Cita:
    texto: str
    fuente: str
    fecha: date
    redes: bool


@dataclass(frozen=True)
class Problema:
    clave: str
    asunto: str
    tema: str
    municipios: tuple[str, ...]
    fuentes: int
    senales: int
    quien: dict[str, int]
    primera: date
    ultima: date
    meses: int
    persistente: bool
    nuevo: bool
    cita: Cita | None
    voces: dict[str, tuple[int, int]] = field(default_factory=dict)  # voz → (señales, fuentes distintas)
    sin_voz_ciudadana: bool = False  # ninguna señal de ciudadanía ni de organizaciones, en lo recolectado

    @property
    def amplitud(self) -> int:
        return len(self.municipios) * self.fuentes


@dataclass(frozen=True)
class ResumenMunicipio:
    cvegeo: str
    senales: int
    fuentes: int
    asuntos: tuple[tuple[str, int, int], ...]  # (asunto, señales, fuentes)
    oracion: str


@dataclass(frozen=True)
class PercepcionSobre:
    sobre: str
    nombre: str
    tipo: str
    favorable: int
    desfavorable: int
    mixto: int
    asuntos: tuple[str, ...]

    @property
    def total(self) -> int:
        return self.favorable + self.desfavorable + self.mixto


@dataclass(frozen=True)
class MunicipioRedes:
    cvegeo: str
    publicaciones: int
    senales: int
    percepciones: int
    grupos: int


@dataclass(frozen=True)
class Redes:
    senales: int
    percepciones: int
    publicaciones: int
    grupos: int
    problemas: tuple[Problema, ...]
    municipios: tuple[MunicipioRedes, ...]
    percepcion: tuple[PercepcionSobre, ...]


# ------------------------------------------------------------------------------------------------ piezas


def origen_de_redes(titulo: str) -> tuple[str, str] | None:
    """(«grupo» o «página», nombre) de una publicación de redes, de su título; None si no lo dice."""
    m = _ORIGEN_REDES.search(titulo or "")
    if not m:
        return None
    clase = "grupo" if m.group(1).casefold() == "grupo" else "página"
    return clase, m.group(2).strip()


def grupo_de_redes(titulo: str) -> str | None:
    """El nombre del grupo o la página de una publicación de redes (None si el título no lo dice)."""
    origen = origen_de_redes(titulo)
    return origen[1] if origen else None


def _normal(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto.casefold())
    sin_acentos = "".join(c for c in sin_acentos if not unicodedata.combining(c))
    return " ".join(_NO_PALABRA.sub(" ", sin_acentos).split())


def clave_asunto(asunto: str) -> str:
    """El asunto sin mayúsculas, acentos, signos ni espacios de más: así se agrupa la lista viva."""
    return _normal(asunto)


def fuente_de(x: SenalDetalle | PercepcionLeida) -> tuple[str, str]:
    """(clave, nombre) de la fuente: el grupo o la página en redes; el medio en lo demás. Un grupo y una
    página con el mismo nombre son fuentes distintas."""
    if x.documento_tipo == TIPO_REDES:
        origen = origen_de_redes(x.documento_titulo)
        if origen:
            clase, nombre = origen
            return f"{clase}:{_normal(nombre)}", f"{x.medio_nombre}, {clase} «{nombre}»"
    return f"medio:{x.medio_clave}", x.medio_nombre


def _en_periodo(fecha: date, desde: date | None, hasta: date) -> bool:
    return (desde is None or fecha >= desde) and fecha <= hasta


# ------------------------------------------------------------------------------------------------ filtros


def _quien(quien: str) -> frozenset[str] | None:
    if quien not in QUIEN:
        raise ValueError(f"«{quien}» no es un filtro de quién lo dice ({', '.join(QUIEN)})")
    return QUIEN[quien]


def filtrar_senales(senales: Iterable[SenalDetalle], quien: str, fuente: str) -> list[SenalDetalle]:
    permitidos = _quien(quien)
    if fuente not in FUENTES:
        raise ValueError(f"«{fuente}» no es un filtro de fuente ({', '.join(FUENTES)})")
    return [
        s
        for s in senales
        if (permitidos is None or s.formulada_por in permitidos)
        and (fuente == "todas" or (fuente == "redes") == (s.documento_tipo == TIPO_REDES))
    ]


def filtrar_percepciones(percepciones: Iterable[PercepcionLeida], quien: str) -> list[PercepcionLeida]:
    permitidos = _quien(quien)
    return [p for p in percepciones if permitidos is None or p.quien in permitidos]


# ------------------------------------------------------------------------------------------------ problemas


def _mas_frecuente[T](valores: Iterable[T], orden: Callable[[T], str] = str) -> T:
    cuenta = Counter(valores)
    return min(cuenta, key=lambda v: (-cuenta[v], orden(v)))


def _cita(senales: Sequence[SenalDetalle]) -> Cita | None:
    con_cita = [s for s in senales if s.cita and s.cita_verificada]
    if not con_cita:
        return None
    s = max(con_cita, key=lambda x: (x.fecha, x.id))
    return Cita(str(s.cita), fuente_de(s)[1], s.fecha, s.documento_tipo == TIPO_REDES)


def problemas(senales: Sequence[SenalDetalle], hoy: date, desde: date | None) -> tuple[Problema, ...]:
    """Los asuntos con señales en el periodo [desde, hoy], por amplitud. `senales` es toda la historia ya
    filtrada por quién y por fuente: de ahí salen la primera y la última fecha, los meses y si es nuevo."""
    historia: dict[str, list[SenalDetalle]] = {}
    for s in senales:
        clave = clave_asunto(s.asunto)
        if clave:
            historia.setdefault(clave, []).append(s)
    salida = []
    for clave, todas in historia.items():
        periodo = [s for s in todas if _en_periodo(s.fecha, desde, hoy)]
        if not periodo:
            continue
        fechas = [s.fecha for s in todas]
        meses = len({(f.year, f.month) for f in fechas})
        primera = min(fechas)
        salida.append(
            Problema(
                clave=clave,
                asunto=_mas_frecuente(" ".join(s.asunto.split()) for s in periodo),
                tema=_mas_frecuente(s.tema for s in periodo),
                municipios=tuple(sorted({s.cvegeo for s in periodo})),
                fuentes=len({fuente_de(s)[0] for s in periodo}),
                senales=len(periodo),
                quien=dict(Counter(s.formulada_por for s in periodo)),
                primera=primera,
                ultima=max(fechas),
                meses=meses,
                persistente=meses >= MESES_PERSISTENTE,
                nuevo=primera >= hoy - timedelta(days=DIAS_NUEVO - 1),
                cita=_cita(periodo),
                voces=_voces(periodo),
                sin_voz_ciudadana=not any(s.formulada_por in VOCES["gente"] for s in periodo),
            )
        )
    return tuple(sorted(salida, key=lambda p: (-p.amplitud, -p.senales, p.clave)))


def _voces(senales: Sequence[SenalDetalle]) -> dict[str, tuple[int, int]]:
    """Señales y fuentes distintas de cada voz (R-17). Lo que no tiene dato de quién lo plantea no entra."""
    return {
        voz: (
            sum(s.formulada_por in quienes for s in senales),
            len({fuente_de(s)[0] for s in senales if s.formulada_por in quienes}),
        )
        for voz, quienes in VOCES.items()
    }


# ------------------------------------------------------------------------------------------------ municipios


def _cuenta(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def oracion_municipio(nombre: str, asuntos: Sequence[tuple[str, int, int]]) -> str:
    """«En Fresnillo lo más reportado: accidentes viales (7 señales, 3 fuentes) y …» (plantilla, no IA)."""
    partes = [
        f"{a} ({_cuenta(s, 'señal', 'señales')}, {_cuenta(f, 'fuente', 'fuentes')})" for a, s, f in asuntos
    ]
    lista = partes[0] if len(partes) == 1 else f"{', '.join(partes[:-1])} y {partes[-1]}"
    return f"En {nombre} lo más reportado: {lista}."


def resumen_municipios(
    senales: Sequence[SenalDetalle], hoy: date, desde: date | None, nombres: Mapping[str, str]
) -> tuple[ResumenMunicipio, ...]:
    """Por municipio con señales en el periodo: sus tres asuntos más reportados (por señales, luego fuentes) y
    la oración. De más a menos señales."""
    por_mun: dict[str, list[SenalDetalle]] = {}
    for s in senales:
        if clave_asunto(s.asunto) and _en_periodo(s.fecha, desde, hoy):
            por_mun.setdefault(s.cvegeo, []).append(s)
    salida = []
    for cvegeo, lista in por_mun.items():
        nombre = nombres.get(cvegeo, cvegeo)
        top = problemas(lista, hoy, desde)
        asuntos = tuple(
            (p.asunto, p.senales, p.fuentes)
            for p in sorted(top, key=lambda p: (-p.senales, -p.fuentes, p.clave))[:ASUNTOS_POR_MUNICIPIO]
        )
        salida.append(
            ResumenMunicipio(
                cvegeo=cvegeo,
                senales=len(lista),
                fuentes=len({fuente_de(s)[0] for s in lista}),
                asuntos=asuntos,
                oracion=oracion_municipio(nombre, asuntos),
            )
        )
    return tuple(sorted(salida, key=lambda m: (-m.senales, nombres.get(m.cvegeo, m.cvegeo))))


def sin_cobertura(
    nombres: Mapping[str, str], con_senales: Collection[str], entidades: Collection[str]
) -> tuple[tuple[str, str], ...]:
    """Municipios del estado sin señales (se muestran «sin cobertura», nunca como 0), por nombre."""
    return tuple(
        sorted(
            ((c, n) for c, n in nombres.items() if c[:2] in entidades and c not in con_senales),
            key=lambda x: (_normal(x[1]), x[0]),
        )
    )


# ------------------------------------------------------------------------------------------------ redes


def percepcion_por_sobre(percepciones: Iterable[PercepcionLeida]) -> tuple[PercepcionSobre, ...]:
    """Lo que se dice de cada actor o gobierno, por tono, con sus asuntos más repetidos. Agregado: nunca
    quién lo dijo."""
    grupos: dict[str, list[PercepcionLeida]] = {}
    for p in percepciones:
        grupos.setdefault(p.sobre, []).append(p)
    salida = []
    for sobre, lista in grupos.items():
        tonos = Counter(p.tono for p in lista)
        asuntos = Counter(" ".join(p.asunto.split()) for p in lista if p.asunto.strip())
        salida.append(
            PercepcionSobre(
                sobre=sobre,
                nombre=lista[0].sobre_nombre,
                tipo=lista[0].sobre_tipo,
                favorable=tonos["favorable"],
                desfavorable=tonos["desfavorable"],
                mixto=tonos["mixto"],
                asuntos=tuple(
                    a for a, _ in sorted(asuntos.items(), key=lambda x: (-x[1], x[0]))[:ASUNTOS_POR_SOBRE]
                ),
            )
        )
    return tuple(sorted(salida, key=lambda x: (-x.total, x.nombre)))


def redes(
    senales: Sequence[SenalDetalle],
    percepciones: Sequence[PercepcionLeida],
    hoy: date,
    desde: date | None,
    nombres: Mapping[str, str],
) -> Redes:
    """El apartado «Lo que dice la gente en redes»: solo documentos de redes (fuente = grupo)."""
    s_redes = [s for s in senales if s.documento_tipo == TIPO_REDES]
    p_redes = [p for p in percepciones if p.documento_tipo == TIPO_REDES and _en_periodo(p.fecha, desde, hoy)]
    s_periodo = [s for s in s_redes if _en_periodo(s.fecha, desde, hoy)]
    por_mun: dict[str, dict[str, set[object]]] = {}
    todos: list[SenalDetalle | PercepcionLeida] = [*s_periodo, *p_redes]
    for x in todos:
        if x.cvegeo is None:
            continue
        d = por_mun.setdefault(
            x.cvegeo, {"docs": set(), "senales": set(), "percepciones": set(), "grupos": set()}
        )
        d["docs"].add(x.documento_id)
        d["grupos"].add(fuente_de(x)[0])
        d["senales" if isinstance(x, SenalDetalle) else "percepciones"].add(x.id)
    municipios = sorted(
        (
            MunicipioRedes(c, len(d["docs"]), len(d["senales"]), len(d["percepciones"]), len(d["grupos"]))
            for c, d in por_mun.items()
        ),
        key=lambda m: (-m.publicaciones, -(m.senales + m.percepciones), nombres.get(m.cvegeo, m.cvegeo)),
    )
    return Redes(
        senales=len(s_periodo),
        percepciones=len(p_redes),
        publicaciones=len({x.documento_id for x in todos}),
        grupos=len({fuente_de(x)[0] for x in todos}),
        problemas=problemas(s_redes, hoy, desde),
        municipios=tuple(municipios),
        percepcion=percepcion_por_sobre(p_redes),
    )
