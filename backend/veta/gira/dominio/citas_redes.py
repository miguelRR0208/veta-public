"""«Lo que se comenta» en redes (UI-14, «Dolor y demanda», 3 dic 2026): reglas puras.

El texto de lo que dice la gente en publicaciones públicas de grupos y páginas de Facebook, por fuente. Las
filas son las de `lectura.demanda_senal` (quejas, peticiones y problemas reportados) y `lectura.percepcion`
(lo que se dice de un actor o un gobierno, con su tono) de documentos de redes.

- **Solo citas verificadas** contra su párrafo y con texto. Ya vienen anonimizadas al importar (R5): nunca
  nombres de usuarios, ligas ni notas; aquí no se agrega nada (R11).
- **La fuente** es el grupo o la página del título («Publicación en el grupo «X» (N miembros)» o «… en la
  página «X» (N seguidores)»; clave de `fuente_de`). Sus miembros o seguidores salen del título de su
  publicación más reciente que los traiga; «no precisados» = sin cifra. Una fuente se lista si tiene al menos
  una cita; sus publicaciones, señales y percepciones cuentan todas sus filas con los filtros.
- **Orden**: de la más reciente a la más antigua (fecha, luego id; la señal antes que la percepción con el
  mismo id). **Paginación por cursor** («AAAA-MM-DD:s-12»): la página siguiente empieza después de esa cita,
  así no se repite ni se salta nada si llegan publicaciones nuevas.

Muestra lo que se comenta, no cuánta gente lo piensa (R10): VETA informa, no sugiere.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from veta.gira.dominio.problemas import (
    TIPO_REDES,
    PercepcionLeida,
    SenalDetalle,
    fuente_de,
    origen_de_redes,
)

CITAS_POR_PAGINA = 10
CITAS_POR_PAGINA_MAXIMO = 100

_TAMANO = re.compile(r"\(\s*(\d[\d\s.,]*)\s+(miembros|seguidores)\s*\)", re.IGNORECASE)
_CURSOR = re.compile(r"^(\d{4}-\d{2}-\d{2}):([sp])-(\d+)$")

type Fila = SenalDetalle | PercepcionLeida


@dataclass(frozen=True)
class FuenteRedes:
    """Un grupo o una página de redes (o «Facebook» si el título no dice cuál)."""

    clave: str
    clase: str | None  # grupo, página o None (no identificada)
    nombre: str
    tamano: int | None
    unidad: str | None  # miembros o seguidores
    municipios: tuple[str, ...]
    publicaciones: int
    senales: int
    percepciones: int
    citas: int


@dataclass(frozen=True)
class CitaRedes:
    """Una cita verificada y anonimizada de una publicación de redes. Nunca quién la escribió."""

    id: str  # «s-<id>» (señal de demanda) o «p-<id>» (percepción)
    texto: str
    fuente: str
    fuente_nombre: str
    fuente_clase: str | None
    clase: str  # queja, peticion, problema_reportado o percepcion
    tono: str | None  # solo en percepción
    sobre: str | None  # solo en percepción: de quién se habla
    asunto: str
    tema: str
    cvegeo: str | None  # None = estatal
    fecha: date


@dataclass(frozen=True)
class PaginaCitas:
    citas: tuple[CitaRedes, ...]
    total: int
    siguiente: str | None  # cursor de la página siguiente; None si no hay más


# ------------------------------------------------------------------------------------------------ piezas


def tamano_de_titulo(titulo: str) -> tuple[int, str] | None:
    """(N, «miembros» o «seguidores») del título de una publicación de redes; None si no trae la cifra."""
    m = _TAMANO.search(titulo or "")
    if not m:
        return None
    digitos = re.sub(r"\D", "", m.group(1))
    return (int(digitos), m.group(2).casefold()) if digitos else None


def _es_redes(x: Fila) -> bool:
    return x.documento_tipo == TIPO_REDES


def _con_cita(x: Fila) -> bool:
    return bool(x.cita and x.cita.strip() and x.cita_verificada)


def _en_periodo(x: Fila, desde: date | None, hoy: date) -> bool:
    return (desde is None or x.fecha >= desde) and x.fecha <= hoy


def _orden(x: Fila) -> tuple[date, int, int]:
    return (x.fecha, x.id, 1 if isinstance(x, SenalDetalle) else 0)


def clave_cita(c: CitaRedes) -> str:
    """El cursor de una cita: «AAAA-MM-DD:s-12»."""
    return f"{c.fecha.isoformat()}:{c.id}"


def _cursor(texto: str) -> tuple[date, int, int]:
    m = _CURSOR.match(texto)
    if not m:
        raise ValueError(f"«{texto}» no es un cursor de citas (AAAA-MM-DD:s-N o AAAA-MM-DD:p-N)")
    try:
        fecha = date.fromisoformat(m.group(1))
    except ValueError as e:
        raise ValueError(f"«{texto}» no es un cursor de citas: fecha inválida") from e
    return (fecha, int(m.group(3)), 1 if m.group(2) == "s" else 0)


def _nombre_fuente(x: Fila) -> tuple[str | None, str]:
    origen = origen_de_redes(x.documento_titulo)
    return (origen[0], origen[1]) if origen else (None, x.medio_nombre)


def _filtrar(
    filas: Iterable[Fila], municipio: str | None, tema: str | None, desde: date | None, hoy: date
) -> list[Fila]:
    return [
        x
        for x in filas
        if _es_redes(x)
        and _en_periodo(x, desde, hoy)
        and (municipio is None or x.cvegeo == municipio)
        and (tema is None or x.tema == tema)
    ]


# ------------------------------------------------------------------------------------------------ fuentes


def fuentes_redes(
    senales: Sequence[SenalDetalle],
    percepciones: Sequence[PercepcionLeida],
    *,
    municipio: str | None = None,
    tema: str | None = None,
    desde: date | None = None,
    hoy: date | None = None,
) -> tuple[FuenteRedes, ...]:
    """Los grupos y páginas con al menos una cita, de más a menos publicaciones (luego citas y nombre)."""
    tope = hoy or date.max
    por_fuente: dict[str, list[Fila]] = {}
    for x in _filtrar([*senales, *percepciones], municipio, tema, desde, tope):
        por_fuente.setdefault(fuente_de(x)[0], []).append(x)
    salida = []
    for clave, lista in por_fuente.items():
        citas = sum(1 for x in lista if _con_cita(x))
        if citas == 0:
            continue
        reciente = max(lista, key=_orden)
        clase, nombre = _nombre_fuente(reciente)
        con_tamano = [(t, x) for x in lista if (t := tamano_de_titulo(x.documento_titulo)) is not None]
        tamano = max(con_tamano, key=lambda par: _orden(par[1]))[0] if con_tamano else None
        salida.append(
            FuenteRedes(
                clave=clave,
                clase=clase,
                nombre=nombre,
                tamano=tamano[0] if tamano else None,
                unidad=tamano[1] if tamano else None,
                municipios=tuple(sorted({x.cvegeo for x in lista if x.cvegeo})),
                publicaciones=len({x.documento_id for x in lista}),
                senales=sum(1 for x in lista if isinstance(x, SenalDetalle)),
                percepciones=sum(1 for x in lista if isinstance(x, PercepcionLeida)),
                citas=citas,
            )
        )
    return tuple(sorted(salida, key=lambda f: (-f.publicaciones, -f.citas, f.nombre.casefold(), f.clave)))


# ------------------------------------------------------------------------------------------------ citas


def _a_cita(x: Fila) -> CitaRedes:
    clave = fuente_de(x)[0]
    clase_fuente, nombre = _nombre_fuente(x)
    if isinstance(x, SenalDetalle):
        clase, tono, sobre = x.tipo, None, None
        prefijo = "s"
    else:
        clase, tono, sobre = "percepcion", x.tono, x.sobre_nombre
        prefijo = "p"
    return CitaRedes(
        id=f"{prefijo}-{x.id}",
        texto=str(x.cita).strip(),
        fuente=clave,
        fuente_nombre=nombre,
        fuente_clase=clase_fuente,
        clase=clase,
        tono=tono,
        sobre=sobre,
        asunto=" ".join(x.asunto.split()),
        tema=x.tema,
        cvegeo=x.cvegeo,
        fecha=x.fecha,
    )


def citas_redes(
    senales: Sequence[SenalDetalle],
    percepciones: Sequence[PercepcionLeida],
    *,
    hoy: date,
    fuente: str | None = None,
    municipio: str | None = None,
    tema: str | None = None,
    desde: date | None = None,
    limite: int = CITAS_POR_PAGINA,
    despues_de: str | None = None,
) -> PaginaCitas:
    """Las citas verificadas de redes con los filtros, de la más reciente a la más antigua. `fuente` es la
    clave de `fuente_de` (None = todas); `despues_de` es el cursor de la página anterior. `ValueError` si el
    cursor no es válido."""
    tope = _cursor(despues_de) if despues_de else None
    limite = max(1, min(limite, CITAS_POR_PAGINA_MAXIMO))
    elegidas = sorted(
        (
            x
            for x in _filtrar([*senales, *percepciones], municipio, tema, desde, hoy)
            if _con_cita(x) and (fuente is None or fuente_de(x)[0] == fuente)
        ),
        key=_orden,
        reverse=True,
    )
    restantes = [x for x in elegidas if tope is None or _orden(x) < tope]
    pagina = tuple(_a_cita(x) for x in restantes[:limite])
    return PaginaCitas(
        citas=pagina,
        total=len(elegidas),
        siguiente=clave_cita(pagina[-1]) if len(restantes) > limite else None,
    )


def opciones_citas(
    senales: Sequence[SenalDetalle],
    percepciones: Sequence[PercepcionLeida],
    *,
    desde: date | None,
    hoy: date,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(municipios, temas) que tienen citas de redes en el periodo: las opciones de los filtros."""
    filas = [x for x in _filtrar([*senales, *percepciones], None, None, desde, hoy) if _con_cita(x)]
    return (
        tuple(sorted({x.cvegeo for x in filas if x.cvegeo})),
        tuple(sorted({x.tema for x in filas})),
    )
