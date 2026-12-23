# ruff: noqa: F811  (el fixture `entorno` se importa de test_recoleccion_prensa)
"""Bandeja de videos, archivos propios y cola de transcripción contra PostGIS (E10, sesión 4).

yt-dlp y Whisper se sustituyen por falsos: nada sale a la red y no se carga ningún modelo. Textos sintéticos;
los datos personales de la prueba de rechazo son inventados.
"""

from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from veta.entorno.adaptadores.orm.discurso import DocumentoTexto, Medio
from veta.entorno.adaptadores.orm.recoleccion import ArchivoPropio, DocumentoCrudo, LoteDocumento, VideoCola
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioPrensaOrm
from veta.entorno.adaptadores.orm.repositorio_transcripcion import RepositorioTranscripcionOrm
from veta.entorno.adaptadores.texto_archivos import ExtractorArchivos
from veta.entorno.aplicacion import recolectar
from veta.entorno.aplicacion import transcribir as casos
from veta.entorno.dominio import archivos as reglas_archivos
from veta.entorno.dominio import transcripcion as reglas
from veta.entorno.dominio.video import Segmento, hms
from veta.entorno.puertos.transcripcion import ARCHIVO, VIDEO, ResultadoTranscripcion
from veta.entorno.tests.integracion.test_recoleccion_prensa import entorno  # noqa: F401
from veta.ingesta.aplicacion import red

pytestmark = pytest.mark.django_db(transaction=True)

MX = ZoneInfo("America/Mexico_City")
URL = "https://www.youtube.com/watch?v=cd9u71UccOg&list=PL1"
VID = "yt-cd9u71UccOg"
NOCHE = datetime(2026, 11, 9, 23, 0, tzinfo=MX)
HOY = date(2026, 11, 9)
INFO = {
    "title": "Entrevista a Candidato A",
    "channel": "Canal Nuevo",
    "upload_date": "20261020",
    "duration": 600,
}
SEGMENTOS = [
    Segmento(0.0, 6.0, "Candidato A habló del agua en el municipio y de los pozos que faltan.", -0.2),
    Segmento(7.5, 14.0, "Dijo que el campo necesita crédito con plazos que sí se puedan pagar.", -0.3),
    Segmento(15.6, 22.0, "¿Y la seguridad?", -0.4),
    Segmento(22.4, 30.0, "Respondió que la policía municipal necesita más elementos y mejor salario.", -0.2),
]


class FuenteFalsa:
    def __init__(self) -> None:
        self.audios: list[Path] = []

    def metadatos(self, url: str) -> dict[str, object]:
        return dict(INFO)

    def subtitulos(self, url: str) -> str | None:
        return "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhola a todos\n"

    def bajar_audio(self, url: str, carpeta: Path) -> Path:
        ruta = carpeta / "audio.m4a"
        ruta.write_bytes(b"audio sintetico")
        self.audios.append(ruta)
        return ruta


class TranscriptorFalso:
    """Entrega los segmentos desde `desde_seg`; `al_segmento` corre tras cada uno (para simular cortes)."""

    def __init__(
        self, segmentos: Sequence[Segmento] = SEGMENTOS, al_segmento: Callable[[int], None] | None = None
    ) -> None:
        self.segmentos = segmentos
        self.al_segmento = al_segmento
        self.desde: list[float] = []
        self.audio_existia: list[bool] = []

    def transcribir(self, audio: Path, **kw: Any) -> ResultadoTranscripcion:
        self.desde.append(kw["desde_seg"])
        if kw.get("al_conocer_duracion"):
            kw["al_conocer_duracion"](self.segmentos[-1].fin)
        self.audio_existia.append(audio.exists())
        for i, s in enumerate(x for x in self.segmentos if x.inicio >= kw["desde_seg"]):
            if self.al_segmento:
                self.al_segmento(i)
            if not kw["continuar"](s):
                return ResultadoTranscripcion(self.segmentos[-1].fin, "es", completa=False)
        return ResultadoTranscripcion(self.segmentos[-1].fin, "es", completa=True)


class Reloj:
    def __init__(self, inicio: datetime) -> None:
        self.ahora = inicio

    def __call__(self) -> datetime:
        return self.ahora


def _repo() -> RepositorioTranscripcionOrm:
    return RepositorioTranscripcionOrm()


def _agregar(e: dict[str, Any], fuente: FuenteFalsa) -> int:
    repo = _repo()
    entrada = reglas.EntradaVideo(URL, "entrevista", "media", "candidato_a")
    return casos.agregar_video(
        repo,
        entrada,
        e["config"],
        usuario_id=None,
        encolar_metadatos=lambda pk: casos.traer_metadatos(repo, fuente, pk),
    )


def _transcribir(
    e: dict[str, Any], fuente: FuenteFalsa, motor: TranscriptorFalso, reloj: Reloj, **kw: Any
) -> casos.ResultadoCola | None:
    config = e["config"]
    return casos.transcribir_siguiente(
        _repo(),
        RepositorioPrensaOrm(),
        fuente,
        motor,
        config,
        vocabulario="Candidato A",
        carpeta_temporal=e["bronce"].parent / "tmp-audio",
        armar_lotes=recolectar.armar_lotes_con(RepositorioCapturaOrm(), config.parametros, HOY, None),
        reloj=reloj,
        dormir=lambda s: None,
        **kw,
    )


def test_agregar_trae_metadatos_y_no_repite(entorno: dict[str, Any]) -> None:
    pk = _agregar(entorno, FuenteFalsa())
    v = VideoCola.objects.get(pk=pk)
    assert (v.video_id, v.url) == (VID, reglas.url_canonica(VID))
    assert (v.titulo, v.canal, v.duracion_seg) == (INFO["title"], INFO["channel"], INFO["duration"])
    assert v.fecha_publicacion == date(2026, 10, 20) and v.estado_id == "pendiente"
    assert v.medio_id is not None
    medio = Medio.objects.get(pk=v.medio_id)
    assert medio.nombre == INFO["channel"] and medio.por_clasificar
    with pytest.raises(reglas.VideoInvalido):
        _agregar(entorno, FuenteFalsa())


def test_transcribe_en_la_ventana_borra_el_audio_y_entra_a_un_lote(entorno: dict[str, Any]) -> None:
    fuente, motor = FuenteFalsa(), TranscriptorFalso()
    pk = _agregar(entorno, fuente)
    r = _transcribir(entorno, fuente, motor, Reloj(NOCHE))
    assert r is not None and (r.clase, r.id, r.estado) == (VIDEO, pk, "transcrito")
    assert motor.audio_existia == [True]
    assert all(not a.exists() for a in fuente.audios)  # el audio no queda en ningún lado
    crudo = DocumentoCrudo.objects.get(doc_id=VID)
    assert (crudo.mecanismo_id, crudo.origen_texto_id, crudo.estado_texto_id) == (
        "youtube",
        "transcripcion",
        "ok",
    )
    assert crudo.version is not None and crudo.version.conjunto.nombre == casos.CONJUNTO_VIDEOS
    assert b'"segmentos"' in red.leer_original(crudo.texto_ruta or "")
    texto = DocumentoTexto.objects.get(documento_crudo=crudo)
    localizadores = list(texto.fragmentos.order_by("orden").values_list("localizador", flat=True))
    assert localizadores[1] == hms(SEGMENTOS[0].inicio)
    assert LoteDocumento.objects.filter(documento_texto=texto, solo_titular=False).exists()
    v = VideoCola.objects.get(pk=pk)
    assert v.documento_crudo_id == crudo.pk and v.segmentos_parciales == []


def test_fuera_de_la_ventana_no_hace_nada(entorno: dict[str, Any]) -> None:
    fuente = FuenteFalsa()
    _agregar(entorno, fuente)
    assert _transcribir(entorno, fuente, TranscriptorFalso(), Reloj(NOCHE.replace(hour=12))) is None
    assert fuente.audios == []


def test_el_fin_de_la_ventana_pausa_y_la_noche_siguiente_reanuda(entorno: dict[str, Any]) -> None:
    fuente = FuenteFalsa()
    pk = _agregar(entorno, fuente)
    v = reglas.Ventana.de(entorno["config"].parametros)
    casi_cierre = (
        NOCHE.replace(hour=v.fin.hour, minute=v.fin.minute) + timedelta(days=1) - timedelta(minutes=5)
    )
    reloj = Reloj(casi_cierre)
    cortar_en = 2

    def avanzar(i: int) -> None:
        if i == cortar_en - 1:
            reloj.ahora = casi_cierre + timedelta(minutes=10)  # ya pasó el cierre

    r = _transcribir(entorno, fuente, TranscriptorFalso(al_segmento=avanzar), reloj)
    assert r is not None and r.estado == "pendiente"
    fila = VideoCola.objects.get(pk=pk)
    assert float(fila.reanudar_desde_seg or 0) == SEGMENTOS[cortar_en - 1].fin
    assert len(fila.segmentos_parciales) == cortar_en
    assert all(not a.exists() for a in fuente.audios)

    motor = TranscriptorFalso()
    r = _transcribir(entorno, fuente, motor, Reloj(NOCHE + timedelta(days=1)))
    assert r is not None and r.estado == "transcrito"
    assert motor.desde == [SEGMENTOS[cortar_en - 1].fin]
    texto = DocumentoTexto.objects.get(documento_crudo__doc_id=VID)
    unidos = " ".join(texto.fragmentos.values_list("texto", flat=True))
    assert all(s.texto.split()[-1] in unidos for s in SEGMENTOS)


def test_un_error_borra_el_audio_y_conserva_el_avance(entorno: dict[str, Any]) -> None:
    fuente = FuenteFalsa()
    pk = _agregar(entorno, fuente)

    def fallar(i: int) -> None:
        if i == 2:
            raise RuntimeError("sin memoria")

    r = _transcribir(entorno, fuente, TranscriptorFalso(al_segmento=fallar), Reloj(NOCHE))
    assert r is not None and r.estado == "error"
    fila = VideoCola.objects.get(pk=pk)
    assert fila.intentos == 1 and "sin memoria" in fila.error and len(fila.segmentos_parciales) == 2
    assert all(not a.exists() for a in fuente.audios)
    assert casos.accion_video(_repo(), pk, "reintentar", entorno["config"], usuario_id=None) == "pendiente"


def test_cancelar_desde_el_panel_detiene_entre_segmentos(entorno: dict[str, Any]) -> None:
    fuente = FuenteFalsa()
    pk = _agregar(entorno, fuente)
    reloj = Reloj(NOCHE)

    def cancelar(i: int) -> None:
        if i == 1:
            casos.accion_video(_repo(), pk, "cancelar", entorno["config"], usuario_id=None)
            reloj.ahora = NOCHE + timedelta(seconds=casos.REVISAR_CANCELACION_S + 1)

    r = _transcribir(entorno, fuente, TranscriptorFalso(al_segmento=cancelar), reloj)
    assert r is not None and r.estado == "cancelado"
    assert VideoCola.objects.get(pk=pk).estado_id == "cancelado"
    assert not DocumentoCrudo.objects.filter(doc_id=VID).exists()


def test_descartar_exige_motivo_de_la_lista(entorno: dict[str, Any]) -> None:
    pk = _agregar(entorno, FuenteFalsa())
    with pytest.raises(reglas.VideoInvalido):
        casos.accion_video(_repo(), pk, "descartar", entorno["config"], usuario_id=None, motivo="porque")
    casos.accion_video(_repo(), pk, "descartar", entorno["config"], usuario_id=None, motivo="no_relevante")
    assert VideoCola.objects.get(pk=pk).estado_id == "descartado"


def test_subtitulos_solo_para_el_triaje(entorno: dict[str, Any]) -> None:
    pk = _agregar(entorno, FuenteFalsa())
    assert casos.traer_subtitulos(_repo(), FuenteFalsa(), pk)
    v = VideoCola.objects.get(pk=pk)
    assert v.subtitulos_triaje and v.subtitulos_ruta
    assert b"hola a todos" in red.leer_original(v.subtitulos_ruta)
    assert not DocumentoTexto.objects.filter(documento_crudo__doc_id=VID).exists()


# --- Archivos propios -------------------------------------------------------------------------------------


def _ficha(**cambios: object) -> reglas_archivos.EntradaFicha:
    medio = Medio.objects.get(clave="diario_uno")
    base: dict[str, object] = {
        "medio_id": medio.pk,
        "medio_nuevo": "",
        "fecha": HOY,
        "tipo": "entrevista",
        "actor": "candidato_a",
        "url": "",
        "procedencia": "operador",
    }
    base.update(cambios)
    return reglas_archivos.EntradaFicha(**base)  # type: ignore[arg-type]


def _subir(e: dict[str, Any], nombre: str, contenido: bytes, **ficha: object) -> casos.ResultadoArchivo:
    config = e["config"]
    return casos.subir_archivo(
        _repo(),
        RepositorioPrensaOrm(),
        ExtractorArchivos(),
        nombre,
        contenido,
        _ficha(**ficha),
        config,
        hoy=HOY,
        usuario_id=None,
        armar_lotes=recolectar.armar_lotes_con(RepositorioCapturaOrm(), config.parametros, HOY, None),
    )


DOCUMENTO = "\n".join(s.texto for s in SEGMENTOS)


def test_documento_propio_con_ficha_entra_a_plata_y_a_un_lote(entorno: dict[str, Any]) -> None:
    r = _subir(entorno, "entrevista.txt", DOCUMENTO.encode())
    archivo = ArchivoPropio.objects.get(doc_id=r.doc_id)
    assert (archivo.clase, archivo.estado_id, archivo.ruta_audio) == ("documento", "listo", None)
    crudo = DocumentoCrudo.objects.get(doc_id=r.doc_id)
    assert (crudo.mecanismo_id, crudo.origen_texto_id) == ("archivo_propio", "archivo")
    assert crudo.version is not None and crudo.version.conjunto.nombre == casos.CONJUNTO_ARCHIVOS
    texto = DocumentoTexto.objects.get(documento_crudo=crudo)
    assert texto.palabras == r.palabras == len(DOCUMENTO.split())
    assert LoteDocumento.objects.filter(documento_texto=texto).exists() and r.lotes
    with pytest.raises(reglas_archivos.ArchivoInvalido):  # el mismo archivo otra vez
        _subir(entorno, "otra_vez.txt", DOCUMENTO.encode())


def test_documento_con_claves_personales_se_rechaza_sin_guardar_nada(entorno: dict[str, Any]) -> None:
    Version = apps.get_model("ingesta", "Version")
    versiones = Version.objects.count()
    with pytest.raises(reglas_archivos.ArchivoInvalido):
        _subir(entorno, "lista.txt", (DOCUMENTO + "\nGOMA720315HZSNRD09").encode())
    assert ArchivoPropio.objects.count() == 0 and Version.objects.count() == versiones


def test_ficha_incompleta_no_se_acepta(entorno: dict[str, Any]) -> None:
    with pytest.raises(reglas_archivos.ArchivoInvalido):
        _subir(entorno, "nota.txt", DOCUMENTO.encode(), actor="", procedencia="")
    assert ArchivoPropio.objects.count() == 0


def test_audio_propio_va_a_la_cola_y_su_copia_se_borra(entorno: dict[str, Any]) -> None:
    r = _subir(entorno, "entrevista.mp3", b"ID3" + b"\x00" * 64, medio_id=None, medio_nuevo="Radio Propia")
    archivo = ArchivoPropio.objects.get(doc_id=r.doc_id)
    assert archivo.estado_id == "pendiente" and archivo.ruta_audio
    copia = red.copias_por_transcribir().ruta_local(archivo.ruta_audio)
    assert copia.exists() and Medio.objects.get(pk=archivo.medio_id).por_clasificar
    motor = TranscriptorFalso()
    resultado = _transcribir(entorno, FuenteFalsa(), motor, Reloj(NOCHE))
    assert resultado is not None and (resultado.clase, resultado.estado) == (ARCHIVO, "listo")
    assert motor.audio_existia == [True] and not copia.exists()
    crudo = DocumentoCrudo.objects.get(doc_id=r.doc_id)
    assert (crudo.mecanismo_id, crudo.origen_texto_id) == ("archivo_propio", "transcripcion")


def test_audio_propio_guarda_el_modelo_elegido_y_se_puede_cambiar(entorno: dict[str, Any]) -> None:
    r = _subir(entorno, "foro.mp3", b"ID3" + b"\x01" * 64, modelo="medium")
    archivo = ArchivoPropio.objects.get(doc_id=r.doc_id)
    assert archivo.modelo == "medium"
    item = _repo().por_transcribir(ARCHIVO, archivo.pk)  # lo que lee el transcriptor
    assert item is not None and item.modelo == "medium"
    casos.cambiar_modelo_archivo(_repo(), archivo.pk, "base", entorno["config"], usuario_id=None)
    archivo.refresh_from_db()
    assert archivo.modelo == "base"
    with pytest.raises(reglas.TransicionInvalida):
        casos.cambiar_modelo_archivo(_repo(), archivo.pk, "enorme", entorno["config"], usuario_id=None)
    ArchivoPropio.objects.filter(pk=archivo.pk).update(estado_id="transcribiendo")
    with pytest.raises(reglas.TransicionInvalida):
        casos.cambiar_modelo_archivo(_repo(), archivo.pk, "small", entorno["config"], usuario_id=None)
    with pytest.raises(reglas_archivos.ArchivoInvalido):
        _subir(entorno, "otro.mp3", b"ID3" + b"\x02" * 64, modelo="enorme")


def test_transcribir_toda_la_cola_de_dia_sin_esperar_la_ventana(entorno: dict[str, Any]) -> None:
    a = _subir(entorno, "uno.mp3", b"ID3" + b"\x03" * 64)
    b = _subir(entorno, "dos.mp3", b"ID3" + b"\x04" * 64)
    de_dia = Reloj(datetime(2026, 11, 9, 12, 0, tzinfo=MX))
    assert _transcribir(entorno, FuenteFalsa(), TranscriptorFalso(), de_dia) is None  # la cola normal espera
    config = entorno["config"]
    intentados: list[tuple[str, int]] = []
    hechos: list[str] = []
    while True:  # lo que hace la cadena de tareas, una llamada por elemento
        elegido, r = casos.transcribir_uno_de_la_cola(
            _repo(),
            RepositorioPrensaOrm(),
            FuenteFalsa(),
            TranscriptorFalso(),
            config,
            vocabulario="Candidato A",
            carpeta_temporal=entorno["bronce"].parent / "tmp-audio",
            armar_lotes=recolectar.armar_lotes_con(RepositorioCapturaOrm(), config.parametros, HOY, None),
            reloj=de_dia,
            intentados=intentados,
            dormir=lambda s: None,
        )
        if elegido is None:
            break
        intentados.append((elegido.clase, elegido.id))
        assert r is not None
        hechos.append(r.doc_id)
    assert sorted(hechos) == sorted([a.doc_id, b.doc_id])
    assert set(ArchivoPropio.objects.values_list("estado_id", flat=True)) == {"listo"}
    assert _repo().en_cola() == []
    llamadas: list[int] = []

    def pedir(en_espera: bool = False) -> casos.PedidoCola:
        return casos.pedir_cola_ahora(
            _repo(), usuario_id=None, encolar=lambda: llamadas.append(1), cadena_en_espera=lambda: en_espera
        )

    assert pedir() == casos.PedidoCola(0, encolado=False, en_marcha=False)  # cola vacía: nada
    c = _subir(entorno, "tres.mp3", b"ID3" + b"\x07" * 64)
    assert pedir(en_espera=True) == casos.PedidoCola(1, encolado=False, en_marcha=True)  # DT-64
    ArchivoPropio.objects.filter(doc_id=a.doc_id).update(estado_id="transcribiendo")
    assert pedir().en_marcha and llamadas == []
    # Revisión del 10 dic: un «transcribiendo» sin avance en 30 min es un huérfano y no bloquea el botón.
    ArchivoPropio.objects.filter(doc_id=a.doc_id).update(actualizado_en=timezone.now() - timedelta(hours=1))
    assert not _repo().transcribiendo()
    ArchivoPropio.objects.filter(doc_id=a.doc_id).update(estado_id="listo")
    assert pedir() == casos.PedidoCola(1, encolado=True, en_marcha=False) and llamadas == [1]
    assert ArchivoPropio.objects.get(doc_id=c.doc_id).estado_id == "pendiente"


def test_la_duracion_se_guarda_al_empezar_para_el_porcentaje(entorno: dict[str, Any]) -> None:
    r = _subir(entorno, "largo.mp3", b"ID3" + b"\x08" * 64)
    vistas: list[int | None] = []
    motor = TranscriptorFalso(
        al_segmento=lambda i: vistas.append(ArchivoPropio.objects.get(doc_id=r.doc_id).duracion_seg)
    )
    _transcribir(entorno, FuenteFalsa(), motor, Reloj(NOCHE))
    assert vistas and vistas[0] == round(SEGMENTOS[-1].fin)  # ya se conoce durante la transcripción


# --- Panel (en pruebas, Django-Q corre las tareas en el mismo proceso) -----------------------------------


def test_panel_bandeja_y_archivos(
    entorno: dict[str, Any], cliente_verificado: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    from veta.entorno.adaptadores.tareas import transcripcion as tareas

    monkeypatch.setattr(tareas, "fuente_video", FuenteFalsa)
    monkeypatch.setattr(tareas, "transcriptor", TranscriptorFalso)
    lista = cliente_verificado.get(reverse("admin:entorno_videocola_changelist"))
    assert lista.status_code == 200 and "Ventana de transcripción" in lista.content.decode()
    alta = {"url": URL, "tipo": "entrevista", "prioridad": "media", "actor": "candidato_a"}
    assert cliente_verificado.post(reverse("admin:entorno_videocola_agregar"), alta).status_code == 302
    v = VideoCola.objects.get(video_id=VID)
    assert v.titulo == INFO["title"]
    ficha = reverse("admin:entorno_videocola_ficha", args=[v.pk])
    assert "Abrir en YouTube" in cliente_verificado.get(ficha).content.decode()
    cliente_verificado.post(ficha, {"accion": "subtitulos"})
    cliente_verificado.post(ficha, {"accion": "cambiar", "prioridad": "alta", "modelo": ""})
    cliente_verificado.post(ficha, {"accion": "transcribir_ahora"})
    v.refresh_from_db()
    assert v.subtitulos_triaje and v.prioridad_id == "alta" and v.estado_id == "transcrito"
    assert "Subtítulos automáticos" in cliente_verificado.get(ficha).content.decode()

    archivos = cliente_verificado.get(reverse("admin:entorno_archivopropio_changelist"))
    assert archivos.status_code == 200 and "Subir archivo" in archivos.content.decode()
    assert "listas_buscables.js" in archivos.content.decode()  # C-58: listas buscables en todo el panel
    subir = cliente_verificado.get(reverse("admin:entorno_archivopropio_subir")).content.decode()
    assert "Modelo de transcripción" in subir and ">Diario Uno<" in subir  # C-57: nombre del medio
    datos = {
        "archivo": SimpleUploadedFile("nota.txt", DOCUMENTO.encode()),
        "medio": Medio.objects.get(clave="diario_uno").pk,
        "fecha": HOY.isoformat(),
        "tipo": "entrevista",
        "actor": "candidato_a",
        "procedencia": "operador",
    }
    assert cliente_verificado.post(reverse("admin:entorno_archivopropio_subir"), datos).status_code == 302
    archivo = ArchivoPropio.objects.get()
    assert archivo.estado_id == "listo"
    url = reverse("admin:entorno_archivopropio_ficha", args=[archivo.pk])
    assert cliente_verificado.get(url).status_code == 200
    # C-59: «Transcribir la cola ahora» desde las dos listas: la cadena de tareas vacía la cola de día
    _subir(entorno, "cola1.mp3", b"ID3" + b"\x05" * 64)
    _subir(entorno, "cola2.mp3", b"ID3" + b"\x06" * 64)
    assert len(_repo().en_cola()) == 2
    assert (
        "Transcribir la cola ahora"
        in cliente_verificado.get(reverse("admin:entorno_archivopropio_changelist")).content.decode()
    )
    for nombre in (
        "admin:entorno_archivopropio_transcribir_cola",
        "admin:entorno_videocola_transcribir_cola",
    ):
        assert cliente_verificado.post(reverse(nombre)).status_code == 302
    assert _repo().en_cola() == []
    assert set(ArchivoPropio.objects.filter(clase="audio").values_list("estado_id", flat=True)) == {"listo"}
