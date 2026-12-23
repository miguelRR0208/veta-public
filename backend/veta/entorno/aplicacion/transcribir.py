"""Bandeja de videos, archivos propios y cola nocturna de transcripción (E10, sesión 4; IC-10, RT-13, RT-18).

Porta `recoleccion/2_videos` (v1 a v4) con las decisiones del 9 nov 2026:
- La bandeja recibe URLs sueltas de YouTube; los metadatos llegan por una tarea del `worker` y los subtítulos
  solo a pedido (triaje: nunca pasan a plata).
- La cola es común a los videos y al audio propio, de uno en uno, en la ventana nocturna (o «Transcribir
  ahora»). El audio descargado vive en una carpeta temporal que se borra al salir, pase lo que pase; la copia
  de un audio propio se borra al terminar, fallar o cancelarse (se conserva solo si la ventana lo pausó: no se
  puede volver a bajar). Los segmentos se guardan en la base conforme salen, para reanudar.
- Al terminar: la transcripción es el original en bronce (origen `transcripcion`) y una versión de su conjunto
  (linaje); el texto pasa anonimizado a plata (ADR-033) en bloques `[hh:mm:ss]` y entra al siguiente lote.
- Un documento propio se rechaza si parece un padrón o una lista de personas (R1, R4); si no, su texto limpio
  va a bronce y a plata como cualquier otra pieza.
"""

import hashlib
import json
import tempfile
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from datetime import time as hora
from pathlib import Path
from zoneinfo import ZoneInfo

from veta.entorno.aplicacion.recolectar import ConfiguracionRecoleccion, diccionario_publico
from veta.entorno.dominio import archivos as reglas_archivos
from veta.entorno.dominio import texto as reglas_texto
from veta.entorno.dominio import transcripcion as reglas
from veta.entorno.dominio.anonimizacion import anonimizar
from veta.entorno.dominio.fragmentos import Fragmento
from veta.entorno.dominio.lotes import TITULAR, numerar
from veta.entorno.dominio.video import Segmento, fragmentos_de_video
from veta.entorno.puertos.recoleccion import RepositorioRecoleccion, TextoPlata
from veta.entorno.puertos.transcripcion import (
    ARCHIVO,
    VIDEO,
    ArchivoNuevo,
    DocumentoNuevo,
    ErrorVideo,
    ExtractorTexto,
    FuenteVideo,
    PorTranscribir,
    RepositorioTranscripcion,
    Transcriptor,
)
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

FUENTE = "F-40"
CONJUNTO_VIDEOS = "Videos transcritos"
CONJUNTO_ARCHIVOS = "Archivos propios"
PREFIJO_ARCHIVO = "a-"
ZONA = ZoneInfo("America/Mexico_City")
GUARDAR_CADA = 20  # segmentos entre guardados del avance
REVISAR_CANCELACION_S = 15.0  # segundos entre consultas del estado (cancelación desde el panel)
TERMINADO = {VIDEO: "transcrito", ARCHIVO: "listo"}  # estado final del video y del archivo (D-77)
MECANISMO = {VIDEO: "youtube", ARCHIVO: "archivo_propio"}

ArmarLotes = Callable[[], tuple[list[str], list[str]]]


def _bitacora(
    accion: str, objeto: str, pk: int | None, usuario_id: int | None, detalle: dict[str, object]
) -> None:
    operacion.registrar_en_bitacora(
        accion, objeto_tipo=objeto, objeto_id=pk, usuario_id=usuario_id, detalle=detalle
    )


def _fecha_hora(fecha: date | None) -> datetime | None:
    return None if fecha is None else datetime.combine(fecha, hora(0, 0), ZONA)


# ---------------------------------------------------------------------------------------------- plata


def _anonimizados(
    fragmentos: Sequence[Fragmento], config: ConfiguracionRecoleccion
) -> tuple[list[Fragmento], list[dict[str, object]], int]:
    dic = diccionario_publico(config)
    salida: list[Fragmento] = []
    marcas: list[dict[str, object]] = []
    reemplazos = 0
    for f in fragmentos:
        r = anonimizar(f.texto, dic, config.reglas_anonimizacion)
        reemplazos += r.reemplazos
        marcas += [{"localizador": f.localizador, "inicio": a, "fin": b} for a, b in r.por_revisar]
        salida.append(Fragmento(f.localizador, r.texto, f.orden, f.dudoso))
    return salida, marcas, reemplazos


def _texto_plata(
    doc_id: str, fragmentos: Sequence[Fragmento], config: ConfiguracionRecoleccion
) -> TextoPlata:
    limpios, marcas, reemplazos = _anonimizados(fragmentos, config)
    return TextoPlata(
        doc_id=doc_id,
        palabras=sum(len(f.texto.split()) for f in limpios if f.localizador != TITULAR),
        tipo_pieza=None,
        relevancia={},
        grupo_boletin=None,
        es_representante=True,
        copias=1,
        medios_copia=(),
        derivada_de=None,
        contencion_derivada=None,
        lineas_plantilla=0,
        personas_anonimizadas=reemplazos,
        por_revisar=tuple(marcas),
        fragmentos=tuple(limpios),
    )


def texto_plata_video(
    doc_id: str, titulo: str, segmentos: Sequence[Segmento], config: ConfiguracionRecoleccion
) -> TextoPlata:
    """El título como en la prensa y un fragmento por bloque `[hh:mm:ss]` (v4_compactar)."""
    bloques = fragmentos_de_video(segmentos, config.parametros)
    fragmentos = [Fragmento(TITULAR, titulo.strip(), 1, False)] + [
        Fragmento(f.localizador, f.texto, f.orden + 1, f.dudoso) for f in bloques
    ]
    return _texto_plata(doc_id, fragmentos, config)


def texto_plata_documento(
    doc_id: str, titulo: str, texto: str, config: ConfiguracionRecoleccion
) -> TextoPlata:
    return _texto_plata(doc_id, numerar(titulo, texto), config)


# ---------------------------------------------------------------------------------------------- bandeja


def agregar_video(
    repo: RepositorioTranscripcion,
    entrada: reglas.EntradaVideo,
    config: ConfiguracionRecoleccion,
    *,
    usuario_id: int | None,
    encolar_metadatos: Callable[[int], object],
) -> int:
    vid = reglas.validar_alta(entrada, repo.catalogos_video(), config.parametros)
    donde = repo.documento_existe(vid)
    if donde == "bandeja":
        raise reglas.VideoInvalido(["url: el video ya está en la bandeja"])
    if donde is not None:
        raise reglas.VideoInvalido(
            [f"url: el video ya existe como documento ({donde}); llegó con un paquete"]
        )
    pk = repo.crear_video(
        vid,
        reglas.url_canonica(vid),
        entrada.tipo,
        entrada.prioridad,
        entrada.actor,
        entrada.modelo,
        usuario_id,
    )
    _bitacora("alta", "bronce.video_cola", pk, usuario_id, {"paso": "video_agregado", "video_id": vid})
    encolar_metadatos(pk)
    return pk


def traer_metadatos(repo: RepositorioTranscripcion, fuente: FuenteVideo, pk: int) -> str | None:
    """Título, canal, fecha y duración; el canal se busca en el catálogo de medios (o entra por clasificar).
    Devuelve el error, si lo hubo (el video queda en `error` con su motivo)."""
    item = repo.por_transcribir(VIDEO, pk)
    if item is None:
        return None
    try:
        m = reglas.metadatos(fuente.metadatos(item.url))
    except (ErrorVideo, reglas.UrlNoValida, red.AccesoDetenido, red.ErrorRed) as error:
        repo.actualizar(VIDEO, pk, estado="error", error=str(error)[:300])
        return str(error)
    repo.guardar_metadatos(pk, m, repo.medio_de_canal(m.canal))
    return None


def traer_subtitulos(repo: RepositorioTranscripcion, fuente: FuenteVideo, pk: int) -> bool:
    """Subtítulos automáticos solo para el triaje: se guardan en bronce y nunca pasan a plata."""
    item = repo.por_transcribir(VIDEO, pk)
    if item is None:
        return False
    try:
        vtt = fuente.subtitulos(item.url)
    except (red.AccesoDetenido, red.ErrorRed):
        vtt = None
    texto = reglas.vtt_a_texto(vtt) if vtt else ""
    ruta = red.guardar_original(f"{item.doc_id}.subtitulos.txt", texto.encode()).ruta if texto else None
    repo.guardar_subtitulos(pk, ruta)
    return ruta is not None


def accion_video(
    repo: RepositorioTranscripcion,
    pk: int,
    accion: str,
    config: ConfiguracionRecoleccion,
    *,
    usuario_id: int | None,
    prioridad: str = "",
    modelo: str = "",
    motivo: str = "",
    motivo_texto: str = "",
    encolar_transcripcion: Callable[[str, int], None] | None = None,
) -> str:
    """Descartar, reintentar, transcribir ahora, cancelar o cambiar prioridad y modelo. Devuelve el estado."""
    item = repo.por_transcribir(VIDEO, pk)
    if item is None:
        raise reglas.VideoInvalido(["video: no existe"])
    nuevo = reglas.transicion(item.estado, accion)
    cambios: dict[str, object] = {"estado": nuevo}
    if accion == "descartar":
        reglas.validar_descarte(motivo, repo.catalogos_video())
        cambios |= {"descarte_motivo": motivo, "descarte_texto": motivo_texto.strip()[:200]}
    elif accion == "cambiar":
        reglas.validar_cambio(prioridad or "media", modelo, repo.catalogos_video(), config.parametros)
        cambios |= {"prioridad": prioridad or "media", "modelo": modelo}
    elif accion in ("reintentar", "transcribir_ahora"):
        cambios |= {"error": ""}
    repo.actualizar(VIDEO, pk, **cambios)
    _bitacora("cambio", "bronce.video_cola", pk, usuario_id, {"paso": f"video_{accion}", "estado": nuevo})
    if accion == "transcribir_ahora" and encolar_transcripcion is not None:
        encolar_transcripcion(VIDEO, pk)
    return nuevo


# ---------------------------------------------------------------------------------------------- archivos


ACCIONES_ARCHIVO = {
    "cancelar": (frozenset({"pendiente", "transcribiendo"}), "cancelado"),
    "transcribir_ahora": (frozenset({"pendiente"}), "pendiente"),
}


def accion_archivo(
    repo: RepositorioTranscripcion,
    pk: int,
    accion: str,
    *,
    usuario_id: int | None,
    encolar_transcripcion: Callable[[str, int], None] | None = None,
) -> str:
    """Cancelar o transcribir ahora un audio propio. Al cancelar uno en cola, su copia se borra de inmediato
    (si se está transcribiendo, la borra el transcriptor al detenerse entre segmentos)."""
    item = repo.por_transcribir(ARCHIVO, pk)
    if item is None or accion not in ACCIONES_ARCHIVO:
        raise reglas.TransicionInvalida("Acción no válida para este archivo")
    desde, nuevo = ACCIONES_ARCHIVO[accion]
    if item.estado not in desde:
        raise reglas.TransicionInvalida(f"Un archivo en estado «{item.estado}» no admite «{accion}»")
    repo.actualizar(ARCHIVO, pk, estado=nuevo)
    if accion == "cancelar" and item.estado == "pendiente":
        _borrar_copia(item)
        repo.actualizar(ARCHIVO, pk, ruta_audio=None)
    _bitacora(
        "cambio", "bronce.archivo_propio", pk, usuario_id, {"paso": f"archivo_{accion}", "estado": nuevo}
    )
    if accion == "transcribir_ahora" and encolar_transcripcion is not None:
        encolar_transcripcion(ARCHIVO, pk)
    return nuevo


def cambiar_modelo_archivo(
    repo: RepositorioTranscripcion,
    pk: int,
    modelo: str,
    config: ConfiguracionRecoleccion,
    *,
    usuario_id: int | None,
) -> None:
    """Cambia el modelo de Whisper de un audio propio que espera en la cola («» = el de por omisión)."""
    item = repo.por_transcribir(ARCHIVO, pk)
    if item is None or item.ruta_audio is None:
        raise reglas.TransicionInvalida("Solo un audio en la cola admite cambiar el modelo")
    if item.estado != "pendiente":
        raise reglas.TransicionInvalida(
            f"Solo se cambia el modelo de un audio pendiente (este está «{item.estado}»)"
        )
    error = reglas.error_de_modelo(modelo, config.parametros.modelos_whisper)
    if error:
        raise reglas.TransicionInvalida(error)
    repo.actualizar(ARCHIVO, pk, modelo=modelo)
    _bitacora(
        "cambio",
        "bronce.archivo_propio",
        pk,
        usuario_id,
        {"paso": "archivo_modelo", "modelo": modelo or "por_omision"},
    )


@dataclass(frozen=True)
class PedidoCola:
    en_cola: int  # videos y audios pendientes
    encolado: bool  # False: la cola está vacía o ya hay una transcripción en marcha
    en_marcha: bool  # ya había una cadena esperando o algo transcribiéndose (DT-64)


def pedir_cola_ahora(
    repo: RepositorioTranscripcion,
    *,
    usuario_id: int | None,
    encolar: Callable[[], None],
    cadena_en_espera: Callable[[], bool],
) -> PedidoCola:
    """«Transcribir la cola ahora» (C-59): encola una corrida que no espera la ventana nocturna. No encola
    nada con la cola vacía ni si ya hay una transcripción en marcha o una cadena esperando (DT-64): la
    cadena sigue sola y un segundo pedido solo agregaría tareas de más."""
    n = len(repo.en_cola())
    en_marcha = repo.transcribiendo() or cadena_en_espera()
    if not n or en_marcha:
        return PedidoCola(n, encolado=False, en_marcha=en_marcha)
    encolar()
    _bitacora("cambio", "transcripcion.cola", None, usuario_id, {"paso": "cola_ahora", "en_cola": n})
    return PedidoCola(n, encolado=True, en_marcha=False)


@dataclass(frozen=True)
class ResultadoArchivo:
    doc_id: str
    clase: str
    palabras: int | None = None
    nombres_por_revisar: int | None = None
    lotes: list[str] = field(default_factory=list)


def _rechazo(usuario_id: int | None, motivos: Sequence[str], formato: str) -> None:
    _bitacora(
        "rechazo", "bronce.archivo_propio", None, usuario_id, {"formato": formato, "motivos": list(motivos)}
    )


def subir_archivo(
    repo: RepositorioTranscripcion,
    plata: RepositorioRecoleccion,
    extractor: ExtractorTexto,
    nombre: str,
    contenido: bytes,
    ficha: reglas_archivos.EntradaFicha,
    config: ConfiguracionRecoleccion,
    *,
    hoy: date,
    usuario_id: int | None,
    armar_lotes: ArmarLotes,
) -> ResultadoArchivo:
    p = config.parametros
    ext = reglas_archivos.extension(nombre)
    try:
        clase = reglas_archivos.clase_de_archivo(nombre, contenido[: reglas_archivos.BYTES_FIRMA])
        reglas_archivos.revisar_tamano(clase, len(contenido), p)
        cat = repo.catalogos_ficha()
        reglas_archivos.validar_ficha(ficha, cat, hoy, modelos=p.modelos_whisper)
    except reglas_archivos.ArchivoInvalido as error:
        _rechazo(usuario_id, error.errores, ext)
        raise
    sha = hashlib.sha256(contenido).hexdigest()
    previo = repo.archivo_por_sha(sha)
    if previo:
        raise reglas_archivos.ArchivoInvalido([f"archivo: ya se subió (documento {previo})"])
    doc_id = PREFIJO_ARCHIVO + sha[:12]
    medio_id = ficha.medio_id if ficha.medio_id is not None else repo.medio_de_canal(ficha.medio_nuevo)
    if medio_id is None:  # pragma: no cover  la ficha ya exige medio
        raise reglas_archivos.ArchivoInvalido(["medio: falta el medio o canal"])
    if ficha.fecha is None:  # pragma: no cover  validar_ficha lo exige
        raise reglas_archivos.ArchivoInvalido(["fecha: falta la fecha"])
    tipos = cat.tipos
    rotulo = tipos[ficha.tipo] if isinstance(tipos, dict) else ficha.tipo
    titulo = reglas_archivos.titulo_de_ficha(rotulo, repo.nombre_medio(medio_id), ficha.fecha)
    base = ArchivoNuevo(
        doc_id=doc_id,
        clase=clase,
        formato=ext,
        sha256=sha,
        medio_id=medio_id,
        fecha=ficha.fecha,
        tipo=ficha.tipo,
        actor=ficha.actor,
        url=ficha.url.strip(),
        procedencia=ficha.procedencia,
        titulo=titulo,
        ruta_audio=None,
        estado="pendiente",
        modelo=ficha.modelo if clase == reglas_archivos.CLASE_AUDIO else "",
    )
    if clase == reglas_archivos.CLASE_AUDIO:
        ruta = red.copias_por_transcribir().guardar(nombre, contenido)
        pk = repo.crear_archivo(_con(base, ruta_audio=ruta), usuario_id)
        _bitacora(
            "alta", "bronce.archivo_propio", pk, usuario_id, {"paso": "archivo_en_cola", "doc_id": doc_id}
        )
        return ResultadoArchivo(doc_id, clase)

    texto = extractor.extraer(nombre, contenido)
    motivos = reglas_archivos.datos_personales(texto, p)
    if motivos:
        _rechazo(usuario_id, motivos, ext)
        raise reglas_archivos.ArchivoInvalido(motivos)
    red.guardar_original(f"{doc_id}.{ext}", contenido)
    limpio = reglas_texto.limpiar(texto, config.limpieza)
    original = red.guardar_original(f"{doc_id}.txt", limpio.encode())
    version = red.registrar_corrida(
        FUENTE,
        CONJUNTO_ARCHIVOS,
        f"{doc_id}.{ext}",
        contenido,
        obtenido_por="archivo_propio",
        ficha={"doc_id": doc_id, "formato": ext, "tipo": ficha.tipo, "procedencia": ficha.procedencia},
    )
    pk = repo.crear_archivo(_con(base, estado=TERMINADO[ARCHIVO]), usuario_id)
    repo.registrar_documento(
        DocumentoNuevo(
            doc_id,
            MECANISMO[ARCHIVO],
            base.url,
            medio_id,
            titulo,
            _fecha_hora(ficha.fecha),
            "archivo",
            original,
            version,
        ),
        ARCHIVO,
        pk,
    )
    tp = texto_plata_documento(doc_id, titulo, limpio, config)
    plata.guardar_plata([tp])
    lotes, _ = armar_lotes()
    _bitacora(
        "alta", "bronce.archivo_propio", pk, usuario_id, {"paso": "archivo_con_texto", "doc_id": doc_id}
    )
    return ResultadoArchivo(doc_id, clase, tp.palabras, len(tp.por_revisar), lotes)


def _con(a: ArchivoNuevo, **cambios: object) -> ArchivoNuevo:
    from dataclasses import replace

    return replace(a, **cambios)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------- cola


@dataclass(frozen=True)
class ResultadoCola:
    clase: str
    id: int
    estado: str
    segmentos: int
    doc_id: str
    lotes: list[str] = field(default_factory=list)


def _borrar_copia(item: PorTranscribir, repo: RepositorioTranscripcion | None = None) -> None:
    if item.clase == ARCHIVO and item.ruta_audio:
        red.copias_por_transcribir().borrar(item.ruta_audio)
        if repo is not None:
            repo.actualizar(ARCHIVO, item.id, ruta_audio=None)


def _elegir(
    repo: RepositorioTranscripcion,
    ventana: reglas.Ventana,
    ahora: datetime,
    clase: str | None,
    pk: int | None,
) -> PorTranscribir | None:
    if clase is not None and pk is not None:
        return repo.por_transcribir(clase, pk)
    if not ventana.contiene(ahora.astimezone(ZONA).time()):
        return None
    s = reglas.siguiente(repo.en_cola())
    return None if s is None else repo.por_transcribir(s.clase, s.id)


def transcribir_uno_de_la_cola(
    repo: RepositorioTranscripcion,
    plata: RepositorioRecoleccion,
    fuente: FuenteVideo,
    transcriptor: Transcriptor,
    config: ConfiguracionRecoleccion,
    *,
    vocabulario: str,
    carpeta_temporal: Path,
    armar_lotes: ArmarLotes,
    reloj: Callable[[], datetime],
    intentados: Collection[tuple[str, int]] = (),
    dormir: Callable[[float], None] = time.sleep,
) -> tuple[reglas.EnCola | None, ResultadoCola | None]:
    """«Transcribir la cola ahora» (C-59): transcribe el siguiente de la cola sin esperar la ventana nocturna.
    Devuelve el elegido (None: la cola está vacía) y su resultado. Una llamada por elemento para que cada
    tarea quede dentro del timeout del clúster; la tarea encadena la siguiente y pasa `intentados`, así
    uno que falla y vuelve a «pendiente» no se repite en bucle."""
    s = reglas.siguiente([c for c in repo.en_cola() if (c.clase, c.id) not in set(intentados)])
    if s is None:
        return None, None
    return s, transcribir_siguiente(
        repo,
        plata,
        fuente,
        transcriptor,
        config,
        vocabulario=vocabulario,
        carpeta_temporal=carpeta_temporal,
        armar_lotes=armar_lotes,
        reloj=reloj,
        clase=s.clase,
        pk=s.id,
        dormir=dormir,
    )


def transcribir_siguiente(
    repo: RepositorioTranscripcion,
    plata: RepositorioRecoleccion,
    fuente: FuenteVideo,
    transcriptor: Transcriptor,
    config: ConfiguracionRecoleccion,
    *,
    vocabulario: str,
    carpeta_temporal: Path,
    armar_lotes: ArmarLotes,
    reloj: Callable[[], datetime],
    clase: str | None = None,
    pk: int | None = None,
    dormir: Callable[[float], None] = time.sleep,
) -> ResultadoCola | None:
    """Transcribe uno: el pedido («Transcribir ahora») o el siguiente de la cola si es hora de la ventana."""
    p = config.parametros
    ventana = reglas.Ventana.de(p)
    ahora = reloj()
    item = _elegir(repo, ventana, ahora, clase, pk)
    if item is None or item.estado != "pendiente":
        return None
    cierre = None if clase is not None else ventana.cierre(ahora.astimezone(ZONA))
    modelo = item.modelo or p.modelo_whisper
    desde = item.reanudar_desde_seg
    previos = [s for s in item.segmentos if s.fin <= desde]
    nuevos: list[Segmento] = []
    revisado = [ahora]

    def continuar(s: Segmento) -> bool:
        nuevos.append(s)
        momento = reloj()
        if len(nuevos) % GUARDAR_CADA == 0:
            repo.guardar_avance(item.clase, item.id, previos + nuevos, s.fin)
        if cierre is not None and momento >= cierre:
            return False
        if (momento - revisado[0]).total_seconds() >= REVISAR_CANCELACION_S:
            revisado[0] = momento
            return repo.estado(item.clase, item.id) != "cancelado"
        return True

    carpeta_temporal.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="veta-audio-", dir=carpeta_temporal) as tmp:
        try:
            if item.clase == VIDEO:
                ultima = repo.ultima_descarga()
                if ultima is not None:
                    espera = p.pausa_entre_videos_seg - (reloj() - ultima).total_seconds()
                    if espera > 0:
                        dormir(espera)
                repo.actualizar(VIDEO, item.id, estado="descargando", audio_bajado_en=reloj(), modelo=modelo)
                audio = fuente.bajar_audio(item.url, Path(tmp))
            else:
                if not item.ruta_audio:
                    raise ErrorVideo("La copia del audio ya no existe; vuelve a subir el archivo")
                audio = red.copias_por_transcribir().ruta_local(item.ruta_audio)
            repo.actualizar(item.clase, item.id, estado="transcribiendo", modelo=modelo)
            r = transcriptor.transcribir(
                audio,
                modelo=modelo,
                desde_seg=desde,
                vocabulario=vocabulario,
                beam_size=p.beam_size,
                continuar=continuar,
                al_conocer_duracion=lambda d: repo.actualizar(item.clase, item.id, duracion_seg=round(d)),
            )
        except Exception as error:  # cualquier falla: el audio se borra y el avance se conserva
            todos = previos + nuevos
            repo.guardar_avance(item.clase, item.id, todos, reglas.reanudar_desde(todos))
            repo.actualizar(
                item.clase, item.id, estado="error", error=str(error)[:300], intentos=item.intentos + 1
            )
            _borrar_copia(item, repo)
            _bitacora(
                "cambio",
                f"bronce.{_tabla(item.clase)}",
                item.id,
                None,
                {"paso": "transcripcion_error", "doc_id": item.doc_id, "error": str(error)[:150]},
            )
            return ResultadoCola(item.clase, item.id, "error", len(nuevos), item.doc_id)

    todos = previos + nuevos  # los del transcriptor ya vienen en tiempos del audio completo
    repo.guardar_avance(item.clase, item.id, todos, reglas.reanudar_desde(todos))
    if not r.completa:
        if repo.estado(item.clase, item.id) == "cancelado":
            _borrar_copia(item, repo)
            estado = "cancelado"
        else:  # fin de la ventana: sigue la noche siguiente desde aquí
            repo.actualizar(item.clase, item.id, estado="pendiente")
            estado = "pendiente"
        _bitacora(
            "cambio",
            f"bronce.{_tabla(item.clase)}",
            item.id,
            None,
            {
                "paso": f"transcripcion_{estado}",
                "doc_id": item.doc_id,
                "hasta_seg": reglas.reanudar_desde(todos),
            },
        )
        return ResultadoCola(item.clase, item.id, estado, len(nuevos), item.doc_id)

    lotes = _registrar_transcripcion(repo, plata, item, todos, r.duracion_seg, r.idioma, modelo, config)
    _borrar_copia(item, repo)
    lotes_nuevos, _ = armar_lotes()
    return ResultadoCola(
        item.clase, item.id, TERMINADO[item.clase], len(nuevos), item.doc_id, lotes + lotes_nuevos
    )


def _tabla(clase: str) -> str:
    return "video_cola" if clase == VIDEO else "archivo_propio"


def _registrar_transcripcion(
    repo: RepositorioTranscripcion,
    plata: RepositorioRecoleccion,
    item: PorTranscribir,
    segmentos: Sequence[Segmento],
    duracion_seg: float,
    idioma: str,
    modelo: str,
    config: ConfiguracionRecoleccion,
) -> list[str]:
    transcripcion = {
        "doc_id": item.doc_id,
        "url": item.url,
        "modelo": modelo,
        "compute_type": "int8",
        "vad_filter": True,
        "idioma": idioma,
        "duracion_seg": duracion_seg,
        "segmentos": [
            {"inicio": s.inicio, "fin": s.fin, "texto": s.texto, "avg_logprob": s.avg_logprob}
            for s in segmentos
        ],
    }
    contenido = json.dumps(transcripcion, ensure_ascii=False, indent=1).encode()
    original = red.guardar_original(f"{item.doc_id}.json", contenido)
    conjunto = CONJUNTO_VIDEOS if item.clase == VIDEO else CONJUNTO_ARCHIVOS
    version = red.registrar_corrida(
        FUENTE,
        conjunto,
        f"{item.doc_id}.json",
        contenido,
        obtenido_por="transcripcion",
        ficha={
            "doc_id": item.doc_id,
            "modelo": modelo,
            "duracion_seg": duracion_seg,
            "segmentos": len(segmentos),
        },
    )
    repo.registrar_documento(
        DocumentoNuevo(
            item.doc_id,
            MECANISMO[item.clase],
            item.url,
            item.medio_id,
            item.titulo,
            _fecha_hora(item.fecha_publicacion),
            "transcripcion",
            original,
            version,
        ),
        item.clase,
        item.id,
    )
    plata.guardar_plata([texto_plata_video(item.doc_id, item.titulo, segmentos, config)])
    repo.actualizar(
        item.clase, item.id, estado=TERMINADO[item.clase], error="", duracion_seg=round(duracion_seg)
    )
    repo.guardar_avance(item.clase, item.id, (), 0.0)  # el texto ya está en bronce: se vacía el avance
    _bitacora(
        "alta",
        f"bronce.{_tabla(item.clase)}",
        item.id,
        None,
        {"paso": "transcripcion_terminada", "doc_id": item.doc_id, "version_id": version},
    )
    return []
