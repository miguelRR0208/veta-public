"""Transcripción con faster-whisper en CPU (prototipo: `v3_transcribir`): int8, español, VAD, `beam_size` y el
vocabulario como `initial_prompt`, sin condicionar en el texto anterior.

- El modelo se lee de un volumen y **nunca se baja aquí**: lo descarga una sola vez el comando
  `descargar_modelo_whisper` (salida deliberada a la red). Al transcribir corre sin red (`local_files_only`).
- Para reanudar, el audio se decodifica (PyAV, que trae faster-whisper; no hace falta ffmpeg) y se corta en
  `desde_seg`; los tiempos se pasan a los del audio completo con el dominio (`transcripcion.desplazar`).
- Se detiene entre segmentos cuando `continuar` devuelve False (cancelación o fin de la ventana): el generador
  de faster-whisper es perezoso, así que dejar de pedir segmentos deja de gastar CPU.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from veta.entorno.dominio.transcripcion import desplazar
from veta.entorno.dominio.video import Segmento
from veta.entorno.puertos.transcripcion import ResultadoTranscripcion

MUESTREO = 16000  # Hz: lo que espera Whisper
_MODELOS: dict[tuple[str, str], Any] = {}  # uno por proceso del transcriptor


def descargar_modelo(modelo: str, raiz: Path) -> Path:
    """Baja el modelo al volumen (comando deliberado; se anota en la bitácora quien lo llama)."""
    from faster_whisper import download_model

    raiz.mkdir(parents=True, exist_ok=True)
    return Path(download_model(modelo, cache_dir=str(raiz)))


class TranscriptorWhisper:
    def __init__(self, raiz_modelos: Path, *, hilos: int = 0) -> None:
        self.raiz = raiz_modelos
        self.hilos = hilos

    def _modelo(self, nombre: str) -> Any:
        clave = (nombre, str(self.raiz))
        if clave not in _MODELOS:
            from faster_whisper import WhisperModel

            _MODELOS[clave] = WhisperModel(
                nombre,
                device="cpu",
                compute_type="int8",
                cpu_threads=self.hilos,
                download_root=str(self.raiz),
                local_files_only=True,
            )
        return _MODELOS[clave]

    def _audio(self, ruta: Path, desde_seg: float) -> Any:
        from faster_whisper import decode_audio

        muestras = decode_audio(str(ruta), sampling_rate=MUESTREO)
        return muestras[int(desde_seg * MUESTREO) :] if desde_seg > 0 else muestras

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
        segmentos, info = self._modelo(modelo).transcribe(
            self._audio(audio, desde_seg),
            language="es",
            vad_filter=True,
            beam_size=beam_size,
            initial_prompt=vocabulario or None,
            condition_on_previous_text=False,
        )
        duracion = round(desde_seg + float(info.duration), 1)
        if al_conocer_duracion is not None:
            al_conocer_duracion(duracion)
        for s in segmentos:
            relativo = Segmento(round(s.start, 2), round(s.end, 2), s.text.strip(), round(s.avg_logprob, 3))
            (segmento,) = desplazar([relativo], desde_seg)
            if not continuar(segmento):
                return ResultadoTranscripcion(duracion, str(info.language), completa=False)
        return ResultadoTranscripcion(duracion, str(info.language), completa=True)
