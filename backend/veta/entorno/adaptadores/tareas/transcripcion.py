"""Tareas del video y los archivos propios (E10, sesión 4).

- `traer_metadatos` y `traer_subtitulos` corren en el `worker` normal (segundos).
- `transcribir_cola` (programada cada 15 min) y `transcribir_uno` («Transcribir ahora») corren en el clúster
  `transcriptor` (servicio aparte, un trabajador, con el modelo en su volumen). Fuera de la ventana nocturna,
  `transcribir_cola` no hace nada.
- `transcribir_cola_ahora` («Transcribir la cola ahora», C-59) corre en el mismo clúster: transcribe uno sin
  esperar la ventana y encola la siguiente, así cada tarea queda dentro del timeout (6 h) y la cola se vacía.
"""

from functools import cache
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from django_q.tasks import async_task

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioPrensaOrm
from veta.entorno.adaptadores.orm.repositorio_transcripcion import RepositorioTranscripcionOrm
from veta.entorno.adaptadores.red.youtube import FuenteYoutube
from veta.entorno.adaptadores.tareas.recoleccion import configuracion
from veta.entorno.adaptadores.transcripcion import TranscriptorWhisper
from veta.entorno.aplicacion import recolectar, transcribir
from veta.entorno.puertos.transcripcion import FuenteVideo, Transcriptor
from veta.ingesta.aplicacion import red

CLUSTER = "transcriptor"
_NOMBRE_CADENA = "transcribir-cola-ahora"
_TAREAS = "veta.entorno.adaptadores.tareas.transcripcion"


@cache
def vocabulario() -> str:
    return semillas.leer_texto("vocabulario_whisper.txt").strip()


def fuente_video() -> FuenteVideo:
    node = str(settings.VETA_NODE or "") or None
    return FuenteYoutube(red.cliente_web(), espera_s=float(settings.VETA_RED_ESPERA_S), node=node)


def transcriptor() -> Transcriptor:
    return TranscriptorWhisper(
        Path(settings.VETA_TRANSCRIPCION_MODELOS), hilos=settings.VETA_TRANSCRIPCION_HILOS
    )


def encolar_metadatos(pk: int) -> None:
    async_task(f"{_TAREAS}.traer_metadatos", pk, task_name=f"metadatos-video-{pk}")


def encolar_subtitulos(pk: int) -> None:
    async_task(f"{_TAREAS}.traer_subtitulos", pk, task_name=f"subtitulos-video-{pk}")


def encolar_transcripcion(clase: str, pk: int) -> None:
    async_task(
        f"{_TAREAS}.transcribir_uno", clase, pk, cluster=CLUSTER, task_name=f"transcribir-{clase}-{pk}"
    )


def cadena_en_espera() -> bool:
    """Si ya hay una tarea «Transcribir la cola ahora» esperando en el clúster del transcriptor (DT-64). Un
    paquete de la cola que no se puede leer cuenta como en espera: es lo prudente (no se encola otra
    cadena)."""
    from django_q.models import OrmQ

    for q in OrmQ.objects.filter(key=CLUSTER):
        try:
            if q.name() == _NOMBRE_CADENA:
                return True
        except Exception:  # paquete ilegible (firma de otro proceso o versión)
            return True
    return False


def encolar_cola_ahora() -> None:
    _encadenar([])


def _encadenar(intentados: list[list[object]]) -> None:
    async_task(f"{_TAREAS}.transcribir_cola_ahora", intentados, cluster=CLUSTER, task_name=_NOMBRE_CADENA)


def traer_metadatos(pk: int, fuente: FuenteVideo | None = None) -> str | None:
    return transcribir.traer_metadatos(RepositorioTranscripcionOrm(), fuente or fuente_video(), pk)


def traer_subtitulos(pk: int, fuente: FuenteVideo | None = None) -> bool:
    return transcribir.traer_subtitulos(RepositorioTranscripcionOrm(), fuente or fuente_video(), pk)


def _transcribir(
    clase: str | None, pk: int | None, fuente: FuenteVideo | None, motor: Transcriptor | None
) -> dict[str, object] | None:
    config = configuracion()
    r = transcribir.transcribir_siguiente(
        RepositorioTranscripcionOrm(),
        RepositorioPrensaOrm(),
        fuente or fuente_video(),
        motor or transcriptor(),
        config,
        vocabulario=vocabulario(),
        carpeta_temporal=Path(settings.VETA_TRANSCRIPCION_TMP),
        armar_lotes=recolectar.armar_lotes_con(
            RepositorioCapturaOrm(), config.parametros, timezone.localdate(), None
        ),
        reloj=timezone.now,
        clase=clase,
        pk=pk,
    )
    if r is None:
        return None
    return {"clase": r.clase, "id": r.id, "estado": r.estado, "segmentos": r.segmentos, "lotes": r.lotes}


def transcribir_cola(
    fuente: FuenteVideo | None = None, motor: Transcriptor | None = None
) -> dict[str, object] | None:
    return _transcribir(None, None, fuente, motor)


def transcribir_cola_ahora(
    intentados: list[list[object]] | None = None,
    fuente: FuenteVideo | None = None,
    motor: Transcriptor | None = None,
) -> dict[str, object] | None:
    config = configuracion()
    hechos = [(str(c), int(str(i))) for c, i in (intentados or [])]
    elegido, r = transcribir.transcribir_uno_de_la_cola(
        RepositorioTranscripcionOrm(),
        RepositorioPrensaOrm(),
        fuente or fuente_video(),
        motor or transcriptor(),
        config,
        vocabulario=vocabulario(),
        carpeta_temporal=Path(settings.VETA_TRANSCRIPCION_TMP),
        armar_lotes=recolectar.armar_lotes_con(
            RepositorioCapturaOrm(), config.parametros, timezone.localdate(), None
        ),
        reloj=timezone.now,
        intentados=hechos,
    )
    if elegido is None:
        return None  # la cola quedó vacía: fin de la cadena
    _encadenar([[c, i] for c, i in [*hechos, (elegido.clase, elegido.id)]])
    if r is None:
        return {"clase": elegido.clase, "id": elegido.id, "estado": "sin_cambios"}
    return {"clase": r.clase, "id": r.id, "estado": r.estado, "segmentos": r.segmentos}


def transcribir_uno(
    clase: str, pk: int, fuente: FuenteVideo | None = None, motor: Transcriptor | None = None
) -> dict[str, object] | None:
    return _transcribir(clase, pk, fuente, motor)
