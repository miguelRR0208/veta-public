"""Lectura de las semillas de la recolección (`catalogos/discurso/`, copiadas de `recoleccion/config/`).

Reglas puras: de filas de CSV a lo que se siembra. La siembra solo crea lo que falta; lo editado en el panel
no se toca. Lo que no se puede sembrar (una búsqueda de un actor que no está en el catálogo) no detiene el
resto: se informa.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from veta.entorno.dominio.fragmentos import normalizar

GOOGLE_NEWS, WORDPRESS = "google_news", "wordpress"
POR_ACTOR, TERMINO_SITIO, MUNICIPIO_TEMA = "actor", "termino_sitio", "municipio_tema"

# Método del medio en el prototipo → (método de VETA, lectura automática). Igual que el importador de E2.
METODOS_DEL_PROTOTIPO = {
    "wp_api": ("wp_api", True),
    "web": ("web", True),
    "bloqueado": ("google_news", False),
}
SI = frozenset({"si", "sí", "true", "1"})


class SemillaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class SemillaActor:
    clave: str
    nombre: str
    tipo: str
    patrones: tuple[str, ...]
    activo: bool
    es_aspirante: bool


@dataclass(frozen=True)
class SemillaBusqueda:
    tipo: str
    mecanismo: str
    consulta: str
    actor: str
    sitio: str | None = None
    cvegeo: str | None = None  # E11: búsquedas de demanda por municipio y tema
    tema: str | None = None


@dataclass(frozen=True)
class SemillaMedio:
    clave: str
    nombre: str
    dominio: str
    metodo: str
    lectura_automatica: bool
    es_propio: bool


@dataclass(frozen=True)
class SemillaSector:
    """Sector al que se dirige el discurso (E9, RF-M3-10): un grupo de población o actividad, nunca una
    persona (R4)."""

    clave: str
    nombre: str
    descripcion: str


@dataclass(frozen=True)
class SemillaTema:
    clave: str
    descripcion: str
    ambito: str


def clave_de_medio(nombre: str) -> str:
    """La misma clave que da el importador de E2 (nombre sin acentos, con guion bajo)."""
    return normalizar(nombre).replace(" ", "_")


def _celda(fila: Mapping[str, str], columna: str) -> str:
    return (fila.get(columna) or "").strip()


def actores(filas: Iterable[Mapping[str, str]]) -> list[SemillaActor]:
    """`actores.csv` del prototipo: `rol` inactivo → retirado; los patrones van separados por `|` (como en
    el paquete de E2)."""
    salida = []
    for f in filas:
        clave = _celda(f, "actor")
        if not clave:
            continue
        rol = _celda(f, "rol")
        salida.append(
            SemillaActor(
                clave=clave,
                nombre=_celda(f, "nombre"),
                tipo=_celda(f, "tipo"),
                patrones=tuple(p.strip() for p in _celda(f, "patrones").split("|") if p.strip()),
                activo=rol != "inactivo",
                es_aspirante=rol == "aspirante",
            )
        )
    return salida


def medios(filas: Iterable[Mapping[str, str]]) -> list[SemillaMedio]:
    salida = []
    for f in filas:
        nombre = _celda(f, "medio")
        if not nombre:
            continue
        metodo_proto = _celda(f, "metodo")
        if metodo_proto not in METODOS_DEL_PROTOTIPO:
            raise SemillaInvalida(f"Medio {nombre}: método desconocido {metodo_proto!r}")
        metodo, automatica = METODOS_DEL_PROTOTIPO[metodo_proto]
        salida.append(
            SemillaMedio(
                clave=clave_de_medio(nombre),
                nombre=nombre,
                dominio=_celda(f, "dominio"),
                metodo=metodo,
                lectura_automatica=automatica,
                es_propio=_celda(f, "medio_propio").lower() in SI,
            )
        )
    return salida


def busquedas(
    por_actor: Iterable[Mapping[str, str]],
    terminos: Iterable[Mapping[str, str]],
    medios_semilla: Sequence[SemillaMedio],
) -> list[SemillaBusqueda]:
    """Google News por actor (`busquedas.csv`) y, como el prototipo, cada término de WordPress
    (`terminos_wp.csv`) en cada sitio con API de WordPress."""
    salida = [
        SemillaBusqueda(POR_ACTOR, GOOGLE_NEWS, _celda(f, "consulta"), _celda(f, "actor"))
        for f in por_actor
        if _celda(f, "actor") and _celda(f, "consulta")
    ]
    sitios = [m.dominio for m in medios_semilla if m.metodo == "wp_api" and m.dominio]
    for f in terminos:
        actor, termino = _celda(f, "actor"), _celda(f, "termino")
        if actor and termino:
            salida += [SemillaBusqueda(TERMINO_SITIO, WORDPRESS, termino, actor, sitio) for sitio in sitios]
    return salida


def busquedas_demanda(
    plantillas: Iterable[Mapping[str, str]], municipios: Mapping[str, str]
) -> list[SemillaBusqueda]:
    """E11 (decisión 16): `busquedas_demanda.csv` (tema, consulta con `{municipio}`) por cada municipio del
    estado. Los nombres de municipio no son de personas: la semilla vive en el repositorio."""
    salida = []
    for f in plantillas:
        tema, plantilla = _celda(f, "tema"), _celda(f, "consulta")
        if not tema or not plantilla:
            continue
        if "{municipio}" not in plantilla:
            raise SemillaInvalida(f"La búsqueda de demanda de «{tema}» no lleva {{municipio}}")
        salida += [
            SemillaBusqueda(
                MUNICIPIO_TEMA,
                GOOGLE_NEWS,
                plantilla.replace("{municipio}", nombre),
                "",
                cvegeo=cvegeo,
                tema=tema,
            )
            for cvegeo, nombre in sorted(municipios.items())
        ]
    return salida


def sectores(filas: Iterable[Mapping[str, str]]) -> list[SemillaSector]:
    return [
        SemillaSector(_celda(f, "clave"), _celda(f, "nombre"), _celda(f, "descripcion"))
        for f in filas
        if _celda(f, "clave") and _celda(f, "nombre")
    ]


def temas(filas: Iterable[Mapping[str, str]]) -> list[SemillaTema]:
    return [
        SemillaTema(_celda(f, "clave"), _celda(f, "descripcion"), _celda(f, "ambito"))
        for f in filas
        if _celda(f, "clave")
    ]


def vocabulario(texto: str) -> list[str]:
    """Términos públicos separados por comas o saltos de línea (el punto final se ignora)."""
    crudos = texto.replace("\n", ",").split(",")
    return [t.strip().rstrip(".").strip() for t in crudos if t.strip().rstrip(".").strip()]
