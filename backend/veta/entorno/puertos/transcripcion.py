"""Puertos del video (IC-10), la transcripción y los archivos propios (E10, sesión 4)."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

from veta.entorno.dominio.archivos import CatalogosFicha
from veta.entorno.dominio.transcripcion import CatalogosVideo, EnCola, Metadatos
from veta.entorno.dominio.video import Segmento
from veta.ingesta.aplicacion.red import ArchivoGuardado


class ErrorVideo(Exception):
    """yt-dlp no pudo traer los metadatos, los subtítulos o el audio (sin datos de personas en el mensaje)."""


class FuenteVideo(Protocol):
    """yt-dlp detrás de un puerto: si el abogado lo pide (L-15), se cambia el adaptador sin tocar el resto."""

    def metadatos(self, url: str) -> Mapping[str, object]:
        """Lo que trae yt-dlp sin descargar nada (`ErrorVideo` si falla)."""
        ...

    def subtitulos(self, url: str) -> str | None:
        """VTT de los subtítulos automáticos en español (solo triaje); None si no hay o fallan."""
        ...

    def bajar_audio(self, url: str, carpeta: Path) -> Path:
        """Solo el audio, a `carpeta` (`ErrorVideo` si falla). Quien llama lo borra al terminar."""
        ...


@dataclass(frozen=True)
class ResultadoTranscripcion:
    duracion_seg: float  # del audio completo (incluye lo transcrito en noches anteriores)
    idioma: str
    completa: bool  # False si se detuvo (cancelación o fin de la ventana)


class Transcriptor(Protocol):
    def transcribir(
        self,
        audio: Path,
        *,
        modelo: str,
        desde_seg: float,
        vocabulario: str,
        beam_size: int,
        continuar: Callable[[Segmento], bool],
        al_conocer_duracion: Callable[[float], None] | None = None,
    ) -> ResultadoTranscripcion:
        """Transcribe desde `desde_seg`; entrega cada segmento (en tiempos del audio completo) a
        `continuar`, que devuelve False para detenerse entre segmentos. `al_conocer_duracion` recibe la
        duración del audio completo antes del primer segmento (para mostrar el porcentaje, C-60)."""
        ...


class ExtractorTexto(Protocol):
    def extraer(self, nombre: str, contenido: bytes) -> str:
        """Texto de un documento propio (PDF, texto o docx); `ArchivoInvalido` si no tiene texto."""
        ...


# --- Repositorio de la bandeja, los archivos propios y la cola ---------------------------------------------

VIDEO, ARCHIVO = "video", "archivo"  # clases de la cola (`EnCola.clase`)


@dataclass(frozen=True)
class PorTranscribir:
    """Un video de la bandeja o un audio propio, con lo que la cola necesita para transcribirlo."""

    clase: str
    id: int
    doc_id: str
    estado: str
    url: str  # del video; la de origen del archivo, si existe
    titulo: str
    medio_id: int | None
    fecha_publicacion: date | None
    duracion_seg: int | None
    tipo: str
    actor: str  # vacío: sin actor principal
    modelo: str  # vacío: el de los parámetros
    intentos: int
    reanudar_desde_seg: float
    segmentos: tuple[Segmento, ...]
    ruta_audio: str | None = None  # copia del audio propio en bronce (solo archivos)


@dataclass(frozen=True)
class ArchivoNuevo:
    doc_id: str
    clase: str  # audio | documento
    formato: str  # extensión
    sha256: str
    medio_id: int
    fecha: date
    tipo: str
    actor: str
    url: str
    procedencia: str
    titulo: str
    ruta_audio: str | None  # copia por transcribir (audio)
    estado: str
    modelo: str = ""  # modelo de Whisper elegido para el audio; vacío = el de por omisión


@dataclass(frozen=True)
class DocumentoNuevo:
    """Lo que entra a `bronce.documento_crudo` cuando VETA ya tiene el texto (transcripción o documento)."""

    doc_id: str
    mecanismo: str  # youtube | archivo_propio
    url: str
    medio_id: int | None
    titulo: str
    fecha_publicacion: datetime | None
    origen_texto: str  # transcripcion | archivo
    original: ArchivoGuardado
    version_id: int


class RepositorioTranscripcion(Protocol):
    def catalogos_video(self) -> CatalogosVideo: ...

    def catalogos_ficha(self) -> CatalogosFicha: ...

    def documento_existe(self, doc_id: str) -> str | None:
        """Dónde existe ya un documento con ese id (`bandeja`, `bronce` u `oro`); None si no existe."""
        ...

    def crear_video(
        self,
        video_id: str,
        url: str,
        tipo: str,
        prioridad: str,
        actor: str,
        modelo: str,
        usuario_id: int | None,
    ) -> int: ...

    def guardar_metadatos(self, pk: int, m: Metadatos, medio_id: int | None) -> None: ...

    def guardar_subtitulos(self, pk: int, ruta: str | None) -> None: ...

    def medio_de_canal(self, nombre: str) -> int | None:
        """Medio del catálogo con ese nombre; si no hay, uno nuevo «por clasificar» (None sin nombre)."""
        ...

    def actualizar(self, clase: str, pk: int, **campos: object) -> None: ...

    def nombre_medio(self, medio_id: int) -> str: ...

    def archivo_por_sha(self, sha256: str) -> str | None: ...

    def crear_archivo(self, a: ArchivoNuevo, usuario_id: int | None) -> int: ...

    def por_transcribir(self, clase: str, pk: int) -> PorTranscribir | None: ...

    def en_cola(self) -> list[EnCola]: ...

    def transcribiendo(self) -> bool:
        """Si hay un video o un audio propio descargándose o transcribiéndose en este momento."""
        ...

    def estado(self, clase: str, pk: int) -> str: ...

    def guardar_avance(self, clase: str, pk: int, segmentos: Sequence[Segmento], desde: float) -> None: ...

    def ultima_descarga(self) -> datetime | None: ...

    def registrar_documento(self, d: DocumentoNuevo, clase: str, pk: int) -> None:
        """Crea el documento en bronce y lo liga al video o al archivo (en una transacción)."""
        ...
