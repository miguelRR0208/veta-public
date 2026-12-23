"""Bandeja de videos y cola nocturna de transcripción (IC-10; E10, sesión 4): reglas puras.

Portado de `recoleccion/2_videos`: `comun_videos.id_de` (id `yt-<id>`), `v1_subtitulos.vtt_a_texto` y la
lectura de metadatos, y el orden de `v2_audio` y `v3_transcribir` (solo el audio, de uno en uno, en CPU).

Diferencias con el prototipo, decididas el 9 nov 2026:
- Solo YouTube y solo un video: una lista de reproducción sola, un canal u otro sitio se rechazan (el
  prototipo les daba un id `v-<huella>`). La URL se guarda en su forma canónica (sin `list`, `t` ni `si`).
- Una transmisión en curso o programada no entra: no hay audio completo que transcribir.
- La transcripción corre en una ventana nocturna; si no termina, se guarda el avance (segundo del audio hasta
  el que hay segmentos) y la noche siguiente sigue desde ahí con un audio nuevo (el anterior ya se borró).
"""

import math
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from urllib.parse import urlsplit

from veta.entorno.dominio.parametros import ParametrosRecoleccion
from veta.entorno.dominio.video import Segmento

PREFIJO = "yt-"
_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"})
_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|live/)([\w-]{11})")  # comun_videos.id_de

ACTIVOS = frozenset({"descargando", "transcribiendo"})
# Acción del operador → (estados desde los que se puede, estado al que pasa; None = no cambia el estado).
TRANSICIONES: dict[str, tuple[frozenset[str], str | None]] = {
    "descartar": (frozenset({"pendiente", "error", "cancelado"}), "descartado"),
    "reintentar": (frozenset({"error", "cancelado"}), "pendiente"),
    "transcribir_ahora": (frozenset({"pendiente", "error", "cancelado"}), "pendiente"),
    "cancelar": (frozenset({"pendiente", "descargando", "transcribiendo"}), "cancelado"),
    "cambiar": (frozenset({"pendiente", "error", "cancelado"}), None),
}


class UrlNoValida(ValueError):
    pass


class VideoInvalido(ValueError):
    """El alta o el cambio no se puede guardar; `errores` dice qué campo y por qué (todos juntos)."""

    def __init__(self, errores: Sequence[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = tuple(errores)


class TransicionInvalida(ValueError):
    pass


# --- URL y metadatos ------------------------------------------------------------------------------------


def video_id(url: str) -> str:
    """`yt-<id>` de un video suelto de YouTube; si no lo es, `UrlNoValida` con el motivo."""
    limpia = url.strip()
    partes = urlsplit(limpia)
    if partes.scheme not in ("http", "https") or (partes.hostname or "").lower() not in _HOSTS:
        raise UrlNoValida("Solo se aceptan videos de YouTube (youtube.com o youtu.be)")
    m = _ID.search(limpia)
    if not m:
        raise UrlNoValida(
            "La URL no es de un solo video: las listas de reproducción y los canales no se aceptan"
        )
    return PREFIJO + m.group(1)


def url_canonica(vid: str) -> str:
    return f"https://www.youtube.com/watch?v={vid.removeprefix(PREFIJO)}"


@dataclass(frozen=True)
class Metadatos:
    titulo: str
    canal: str
    fecha_publicacion: date | None
    duracion_seg: int | None


def metadatos(info: Mapping[str, object]) -> Metadatos:
    """Lo que trae yt-dlp sin descargar (v1_subtitulos): título, canal (o quien subió), fecha y duración."""
    if info.get("_type") in ("playlist", "multi_video"):
        raise UrlNoValida("La URL es una lista de reproducción, no un video")
    if info.get("live_status") in ("is_live", "is_upcoming"):
        raise UrlNoValida("Es una transmisión en curso o programada; agrégala cuando termine")
    f = str(info.get("upload_date") or "")
    fecha = None
    if len(f) == 8 and f.isdigit():
        try:
            fecha = date(int(f[:4]), int(f[4:6]), int(f[6:]))
        except ValueError:
            fecha = None
    d = info.get("duration")
    duracion = round(d) if isinstance(d, int | float) and not isinstance(d, bool) and d >= 0 else None
    return Metadatos(
        titulo=str(info.get("title") or "").strip(),
        canal=str(info.get("channel") or info.get("uploader") or "").strip(),
        fecha_publicacion=fecha,
        duracion_seg=duracion,
    )


def vtt_a_texto(vtt: str) -> str:
    """VTT → líneas `[hh:mm:ss] texto` (v1_subtitulos). Los subtítulos automáticos repiten en cada bloque el
    renglón anterior (efecto «rodante»); cada renglón se escribe una sola vez, con su primer minuto. Solo
    sirven para el triaje: nunca son la fuente del texto."""
    salida: list[str] = []
    recientes: list[str] = []
    for bloque in vtt.split("\n\n"):
        m = re.search(r"(\d{2}:\d{2}:\d{2})\.\d{3} -->", bloque)
        if not m:
            continue
        for linea in bloque.splitlines()[1:]:
            if "-->" in linea:
                continue
            t = " ".join(re.sub(r"<[^>]+>", "", linea).split())
            if t and t not in recientes:
                salida.append(f"[{m.group(1)}] {t}")
                recientes = [*recientes, t][-4:]
    return "\n".join(salida)


# --- Alta, cambios y estados ----------------------------------------------------------------------------


@dataclass(frozen=True)
class CatalogosVideo:
    tipos: Collection[str]
    prioridades: Collection[str]
    actores: Collection[str]
    motivos_descarte: Collection[str]


@dataclass(frozen=True)
class EntradaVideo:
    url: str
    tipo: str
    prioridad: str
    actor: str = ""  # vacío: sin actor principal
    modelo: str = ""  # vacío: el de los parámetros


def validar_alta(e: EntradaVideo, cat: CatalogosVideo, p: ParametrosRecoleccion) -> str:
    """Devuelve el `video_id`; si algo falla, `VideoInvalido` con todos los errores."""
    errores: list[str] = []
    vid = ""
    try:
        vid = video_id(e.url)
    except UrlNoValida as error:
        errores.append(f"url: {error}")
    errores += _errores_campos(e.tipo, e.prioridad, e.actor, e.modelo, cat, p)
    if errores:
        raise VideoInvalido(errores)
    return vid


def validar_cambio(
    prioridad: str,
    modelo: str,
    cat: CatalogosVideo,
    p: ParametrosRecoleccion,
    tipo: str = "",
    actor: str = "",
) -> None:
    errores = _errores_campos(tipo, prioridad, actor, modelo, cat, p, tipo_obligatorio=False)
    if errores:
        raise VideoInvalido(errores)


def error_de_modelo(modelo: str, permitidos: Collection[str]) -> str | None:
    """Modelo de Whisper de un video o un audio propio: vacío (= el de por omisión) o uno permitido."""
    if modelo and modelo not in permitidos:
        return f"modelo: «{modelo}» no es un modelo permitido ({', '.join(permitidos)})"
    return None


def _errores_campos(
    tipo: str,
    prioridad: str,
    actor: str,
    modelo: str,
    cat: CatalogosVideo,
    p: ParametrosRecoleccion,
    *,
    tipo_obligatorio: bool = True,
) -> list[str]:
    errores: list[str] = []
    if (tipo or tipo_obligatorio) and tipo not in cat.tipos:
        errores.append(f"tipo: «{tipo}» no es un tipo de video válido")
    if prioridad not in cat.prioridades:
        errores.append(f"prioridad: «{prioridad}» no es una prioridad válida")
    if actor and actor not in cat.actores:
        errores.append(f"actor: «{actor}» no está en el catálogo de actores")
    error_modelo = error_de_modelo(modelo, p.modelos_whisper)
    if error_modelo:
        errores.append(error_modelo)
    return errores


def validar_descarte(motivo: str, cat: CatalogosVideo) -> None:
    if motivo not in cat.motivos_descarte:
        raise VideoInvalido([f"motivo: «{motivo}» no es un motivo de descarte válido"])


def transicion(estado: str, accion: str) -> str:
    """Estado al que pasa un video por una acción del operador (el mismo si la acción no lo cambia)."""
    if accion not in TRANSICIONES:
        raise TransicionInvalida(f"Acción desconocida: {accion}")
    desde, destino = TRANSICIONES[accion]
    if estado not in desde:
        raise TransicionInvalida(f"Un video en estado «{estado}» no admite «{accion}»")
    return destino or estado


# --- Cola nocturna --------------------------------------------------------------------------------------


def _hora(texto: str) -> time:
    h, m = (int(x) for x in texto.split(":"))
    return time(h, m)


@dataclass(frozen=True)
class Ventana:
    inicio: time
    fin: time

    @classmethod
    def de(cls, p: ParametrosRecoleccion) -> "Ventana":
        return cls(_hora(p.ventana_inicio), _hora(p.ventana_fin))

    def contiene(self, t: time) -> bool:
        t = t.replace(second=0, microsecond=0, tzinfo=None)
        if self.inicio < self.fin:
            return self.inicio <= t < self.fin
        return t >= self.inicio or t < self.fin  # cruza la medianoche

    def cierre(self, ahora: datetime) -> datetime | None:
        """Momento en que termina la ventana en curso (con la zona de `ahora`); None si está fuera."""
        if not self.contiene(ahora.time()):
            return None
        fin = ahora.replace(hour=self.fin.hour, minute=self.fin.minute, second=0, microsecond=0)
        return fin if fin > ahora else fin + timedelta(days=1)

    def minutos(self) -> int:
        a = self.inicio.hour * 60 + self.inicio.minute
        b = self.fin.hour * 60 + self.fin.minute
        return (b - a) % (24 * 60)


@dataclass(frozen=True)
class EnCola:
    """Lo que la cola necesita para elegir: un video de la bandeja o un audio propio."""

    clase: str  # video | archivo
    id: int
    prioridad_orden: int  # orden de D-prioridad: alta primero
    creado_en: datetime
    reanudar_desde_seg: float


def siguiente(candidatos: Sequence[EnCola]) -> EnCola | None:
    """El que sigue: primero lo que quedó a medias (ya se invirtió cómputo en él), luego por prioridad y
    por antigüedad en la bandeja."""
    if not candidatos:
        return None
    return min(candidatos, key=lambda c: (c.reanudar_desde_seg <= 0, c.prioridad_orden, c.creado_en, c.id))


def desplazar(segmentos: Sequence[Segmento], desde: float) -> list[Segmento]:
    """Los tiempos de un audio cortado en `desde` pasan a tiempos del audio completo."""
    return [
        Segmento(round(s.inicio + desde, 2), round(s.fin + desde, 2), s.texto, s.avg_logprob)
        for s in segmentos
    ]


def unir(previos: Sequence[Segmento], nuevos: Sequence[Segmento], desde: float) -> list[Segmento]:
    """Segmentos de noches anteriores (hasta `desde`) más los de esta noche, ya desplazados."""
    return [s for s in previos if s.fin <= desde] + desplazar(nuevos, desde)


def reanudar_desde(segmentos: Sequence[Segmento]) -> float:
    return max((s.fin for s in segmentos), default=0.0)


def minutos_estimados(duracion_seg: int, p: ParametrosRecoleccion) -> int:
    """Cómputo estimado para un audio (se toma el extremo alto del prototipo: de 30 a 60 min por hora)."""
    return math.ceil(max(duracion_seg, 0) / 3600 * p.minutos_por_hora_audio)


def noches_estimadas(minutos: int, ventana: Ventana) -> int:
    return math.ceil(minutos / ventana.minutos()) if minutos > 0 else 0
