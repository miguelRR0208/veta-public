"""IC-10 con yt-dlp (ADR-034), con las opciones del prototipo (`v1_subtitulos` y `v2_audio`).

yt-dlp hace sus propias peticiones, fuera del cliente HTTP común. Para que sigan sus reglas:
- Antes de cada llamada se pide permiso al cliente común (`exigir_permiso`): esquema y dominios bloqueados.
- La verificación de certificados queda siempre activa (`nocheckcertificate=False`). yt-dlp verifica con su
  paquete de raíces (certifi) y no admite agregar el paquete de intermedios de E6; los servidores de YouTube
  envían la cadena completa, así que no hace falta.
- Sin cookies, sin cuentas, sin listas de reproducción, sin componentes remotos (los scripts de los retos de
  YouTube vienen en el paquete `yt-dlp-ejs` fijado, y corren con el `node` de la imagen), con espera entre
  peticiones. Solo `bestaudio`: nunca se baja el video.
"""

import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

from veta.entorno.puertos.transcripcion import ErrorVideo

FORMATO_AUDIO = "bestaudio[ext=m4a]/bestaudio"  # v2_audio
IDIOMAS_SUBTITULOS = (["es-orig"], ["es"])  # pista original (automática) y, de respaldo, español


class Permiso(Protocol):
    """Lo único que se usa del cliente común (`ingesta.aplicacion.red.ClienteWeb`)."""

    def exigir_permiso(self, url: str) -> None: ...


class FuenteYoutube:
    def __init__(self, cliente: Permiso, *, espera_s: float, node: str | None = None) -> None:
        self.cliente = cliente
        self.espera_s = espera_s
        self.node = node

    def opciones(self, **extra: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "quiet": True,
            "noprogress": True,
            "no_warnings": True,
            "noplaylist": True,
            "nocheckcertificate": False,
            "cookiefile": None,
            "remote_components": [],
            "sleep_interval_requests": self.espera_s,
            "extractor_args": {"youtube": {"lang": ["es"]}},  # títulos originales, no traducidos
        }
        if self.node:
            base["js_runtimes"] = {"node": {"path": self.node}}
        base.update(extra)
        return base

    def _ydl(self, opciones: Mapping[str, Any]) -> Any:
        from yt_dlp import YoutubeDL  # solo en las imágenes que lo traen (worker y transcriptor)

        return YoutubeDL(dict(opciones))

    def metadatos(self, url: str) -> Mapping[str, object]:
        self.cliente.exigir_permiso(url)
        try:
            with self._ydl(self.opciones(skip_download=True)) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as error:
            raise ErrorVideo(f"No se pudieron leer los datos del video: {str(error)[:150]}") from error
        if not isinstance(info, Mapping):
            raise ErrorVideo("yt-dlp no devolvió los datos del video")
        return info

    def subtitulos(self, url: str) -> str | None:
        self.cliente.exigir_permiso(url)
        with tempfile.TemporaryDirectory(prefix="veta-subs-") as carpeta:
            for idiomas in IDIOMAS_SUBTITULOS:
                opciones = self.opciones(
                    skip_download=True,
                    writesubtitles=True,
                    writeautomaticsub=True,
                    subtitleslangs=idiomas,
                    subtitlesformat="vtt",
                    sleep_interval_subtitles=3,
                    outtmpl=str(Path(carpeta) / "subs.%(ext)s"),
                )
                try:
                    with self._ydl(opciones) as ydl:
                        ydl.extract_info(url, download=True)
                except Exception:  # noqa: S112  sin subtítulos (p. ej. HTTP 429): el triaje sigue por título
                    continue
                vtts = sorted(Path(carpeta).glob("*.vtt"))
                if vtts:
                    return vtts[0].read_text(encoding="utf-8")
        return None

    def bajar_audio(self, url: str, carpeta: Path) -> Path:
        self.cliente.exigir_permiso(url)
        carpeta.mkdir(parents=True, exist_ok=True)
        opciones = self.opciones(format=FORMATO_AUDIO, outtmpl=str(carpeta / "audio.%(ext)s"))
        try:
            with self._ydl(opciones) as ydl:
                ydl.download([url])
        except Exception as error:
            raise ErrorVideo(f"No se pudo bajar el audio: {str(error)[:150]}") from error
        archivos = sorted(p for p in carpeta.glob("audio.*") if not p.name.endswith(".part"))
        if not archivos:
            raise ErrorVideo("yt-dlp terminó sin dejar el audio")
        return archivos[0]
