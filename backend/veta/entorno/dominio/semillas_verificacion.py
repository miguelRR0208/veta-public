"""Semillas del verificador de cifras y de las series de encuestas (E8, sesión 2): código puro.

Lee las filas de `catalogos/discurso/` (ligas cifra–indicador, periodos con nombre, textos de periodo no
declarado, escenarios, grupos de métrica, vínculos candidato–partido y postulaciones en encuestas) y las
valida. Las ligas usan
`cifras.leer_ligas`; aquí solo se agrega su nota. Lo que no cumple se detiene con su motivo.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from veta.entorno.dominio.cifras import Liga, leer_ligas
from veta.entorno.dominio.semillas import SemillaInvalida


@dataclass(frozen=True)
class SemillaLiga:
    liga: Liga
    nota: str = ""


@dataclass(frozen=True)
class SemillaPeriodo:
    nombre: str
    inicio: date
    fin: date | None
    nota: str = ""


@dataclass(frozen=True)
class SemillaEscenario:
    clave: str
    nombre: str
    nota: str = ""


@dataclass(frozen=True)
class SemillaMetrica:
    metrica: str
    grupo: str


@dataclass(frozen=True)
class SemillaVinculo:
    actor: str
    vinculado: str
    tipo: str
    desde: date | None = None
    hasta: date | None = None
    nota: str = ""


@dataclass(frozen=True)
class SemillaPostulacion:
    """Sesión 9: con qué partido o coalición plantea una encuesta a un candidato en un escenario."""

    encuesta: str
    escenario: str
    actor: str
    postulado_por: str
    nota: str = ""


def _c(fila: Mapping[str, str], columna: str) -> str:
    return (fila.get(columna) or "").strip()


def _fecha(texto: str, donde: str) -> date | None:
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError as error:
        raise SemillaInvalida(f"{donde}: fecha inválida «{texto}» (AAAA-MM-DD)") from error


def _unicas(claves: Iterable[str], que: str) -> None:
    vistas: set[str] = set()
    for k in claves:
        if not k:
            raise SemillaInvalida(f"{que}: hay una fila sin clave")
        if k in vistas:
            raise SemillaInvalida(f"{que}: «{k}» está repetido")
        vistas.add(k)


def ligas(filas: Iterable[Mapping[str, str]]) -> list[SemillaLiga]:
    filas = list(filas)
    try:
        leidas = leer_ligas(filas)
    except ValueError as error:
        raise SemillaInvalida(f"cifras_indicadores: {error}") from error
    notas = {_c(f, "indicador_texto"): _c(f, "nota") for f in filas}
    return [SemillaLiga(liga, notas.get(texto, "")) for texto, liga in leidas.items()]


def periodos(filas: Iterable[Mapping[str, str]]) -> list[SemillaPeriodo]:
    salida = []
    for f in filas:
        nombre = _c(f, "nombre")
        inicio = _fecha(_c(f, "inicio"), f"periodo «{nombre}»")
        if inicio is None:
            raise SemillaInvalida(f"periodo «{nombre}»: falta el inicio")
        fin = _fecha(_c(f, "fin"), f"periodo «{nombre}»")
        if fin is not None and fin < inicio:
            raise SemillaInvalida(f"periodo «{nombre}»: termina antes de empezar")
        salida.append(SemillaPeriodo(nombre, inicio, fin, _c(f, "nota")))
    _unicas((p.nombre for p in salida), "periodos_nombrados")
    return salida


def no_declarados(texto: str) -> list[str]:
    """Textos de periodo que no dicen el periodo, uno por línea; `#` abre un comentario."""
    return [x.strip() for x in texto.splitlines() if x.strip() and not x.lstrip().startswith("#")]


def escenarios(filas: Iterable[Mapping[str, str]]) -> list[SemillaEscenario]:
    salida = [SemillaEscenario(_c(f, "clave"), _c(f, "nombre"), _c(f, "nota")) for f in filas]
    _unicas((e.clave for e in salida), "escenarios_encuesta")
    if vacios := [e.clave for e in salida if not e.nombre]:
        raise SemillaInvalida(f"escenarios_encuesta: sin nombre {vacios}")
    return salida


def metricas(filas: Iterable[Mapping[str, str]]) -> list[SemillaMetrica]:
    salida = [SemillaMetrica(_c(f, "metrica"), _c(f, "grupo")) for f in filas]
    _unicas((m.metrica for m in salida), "metricas_serie")
    if vacios := [m.metrica for m in salida if not m.grupo]:
        raise SemillaInvalida(f"metricas_serie: sin grupo {vacios}")
    return salida


def vinculos(filas: Iterable[Mapping[str, str]]) -> list[SemillaVinculo]:
    salida = []
    for f in filas:
        actor, vinculado, tipo = _c(f, "actor"), _c(f, "vinculado"), _c(f, "tipo")
        if not (actor and vinculado and tipo):
            raise SemillaInvalida("vinculos_actores: cada fila necesita actor, vinculado y tipo")
        donde = f"vínculo {actor} → {vinculado}"
        desde, hasta = _fecha(_c(f, "desde"), donde), _fecha(_c(f, "hasta"), donde)
        if desde and hasta and hasta < desde:
            raise SemillaInvalida(f"{donde}: termina antes de empezar")
        salida.append(SemillaVinculo(actor, vinculado, tipo, desde, hasta, _c(f, "nota")))
    _unicas((f"{v.actor}:{v.tipo}" for v in salida), "vinculos_actores (actor y tipo)")
    return salida


def postulaciones(filas: Iterable[Mapping[str, str]]) -> list[SemillaPostulacion]:
    salida = []
    for f in filas:
        x = SemillaPostulacion(
            _c(f, "encuesta"), _c(f, "escenario"), _c(f, "actor"), _c(f, "postulado_por"), _c(f, "nota")
        )
        if not (x.encuesta and x.escenario and x.actor and x.postulado_por):
            raise SemillaInvalida(
                "postulaciones_encuesta: cada fila necesita encuesta, escenario, actor y postulado_por"
            )
        salida.append(x)
    _unicas((f"{x.encuesta}:{x.escenario}:{x.actor}" for x in salida), "postulaciones_encuesta")
    return salida
