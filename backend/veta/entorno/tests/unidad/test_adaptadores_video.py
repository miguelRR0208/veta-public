"""Adaptadores de IC-10, de la transcripción y del texto de los archivos propios (E10, sesión 4).

`yt_dlp` y `faster_whisper` se sustituyen por módulos falsos: nada sale a la red y no se carga ningún modelo.
"""

import io
import sys
import types
import zipfile
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest

from veta.entorno.adaptadores.red.anuncios import AnunciosNoConectados
from veta.entorno.adaptadores.red.youtube import FORMATO_AUDIO, FuenteYoutube
from veta.entorno.adaptadores.texto_archivos import ExtractorArchivos
from veta.entorno.adaptadores.transcripcion import MUESTREO, TranscriptorWhisper
from veta.entorno.dominio.archivos import ArchivoInvalido
from veta.entorno.dominio.video import Segmento
from veta.entorno.puertos.anuncios import FuenteNoConectada
from veta.entorno.puertos.transcripcion import ErrorVideo
from veta.ingesta.aplicacion.red import AccesoDetenido

URL = "https://www.youtube.com/watch?v=cd9u71UccOg"
BLOQUEADA = "https://bloqueado.example/watch?v=cd9u71UccOg"


class ClienteFalso:
    notas: list[str] = []

    def __init__(self) -> None:
        self.permisos: list[str] = []

    def exigir_permiso(self, url: str) -> None:
        self.permisos.append(url)
        if "bloqueado" in url:
            raise AccesoDetenido("dominio bloqueado", "acceso_no_permitido")


class YdlFalso:
    """Registra las opciones de cada llamada; `comportamiento` decide qué hace."""

    llamadas: list[dict[str, Any]] = []
    comportamiento: dict[str, Any] = {}

    def __init__(self, opciones: dict[str, Any]) -> None:
        self.opciones = opciones
        YdlFalso.llamadas.append(opciones)

    def __enter__(self) -> "YdlFalso":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def extract_info(self, url: str, download: bool = True) -> Mapping[str, Any]:
        if self.opciones.get("writesubtitles"):
            idioma = self.opciones["subtitleslangs"][0]
            vtt = YdlFalso.comportamiento.get("subtitulos", {}).get(idioma)
            if isinstance(vtt, Exception):
                raise vtt
            if vtt:
                Path(self.opciones["outtmpl"].replace("%(ext)s", f"{idioma}.vtt")).write_text(
                    vtt, encoding="utf-8"
                )
            return {}
        error = YdlFalso.comportamiento.get("error")
        if error:
            raise error
        return YdlFalso.comportamiento.get("info", {"title": "x"})

    def download(self, urls: list[str]) -> int:
        error = YdlFalso.comportamiento.get("error")
        if error:
            raise error
        Path(self.opciones["outtmpl"].replace("%(ext)s", "m4a")).write_bytes(b"audio")
        return 0


@pytest.fixture
def ydl(monkeypatch: pytest.MonkeyPatch) -> Iterator[type[YdlFalso]]:
    modulo = types.ModuleType("yt_dlp")
    modulo.YoutubeDL = YdlFalso  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "yt_dlp", modulo)
    YdlFalso.llamadas = []
    YdlFalso.comportamiento = {}
    yield YdlFalso


def _fuente(cliente: ClienteFalso | None = None) -> FuenteYoutube:
    return FuenteYoutube(cliente or ClienteFalso(), espera_s=2.5, node="/usr/local/bin/node")


# --- yt-dlp ------------------------------------------------------------------------------------------------


def test_las_opciones_siguen_las_reglas_de_red(ydl: type[YdlFalso]) -> None:
    f = _fuente()
    o = f.opciones()
    assert o["nocheckcertificate"] is False and o["cookiefile"] is None
    assert o["noplaylist"] is True and o["remote_components"] == []
    assert o["sleep_interval_requests"] == f.espera_s
    assert o["js_runtimes"] == {"node": {"path": f.node}}


def test_metadatos_piden_permiso_y_no_descargan(ydl: type[YdlFalso]) -> None:
    cliente = ClienteFalso()
    info = {"title": "Entrevista", "duration": 60}
    ydl.comportamiento["info"] = info
    assert _fuente(cliente).metadatos(URL) == info
    assert cliente.permisos == [URL]
    assert ydl.llamadas[0]["skip_download"] is True


def test_un_dominio_bloqueado_no_llega_a_yt_dlp(ydl: type[YdlFalso], tmp_path: Path) -> None:
    f = _fuente()
    for llamada in (
        lambda: f.metadatos(BLOQUEADA),
        lambda: f.subtitulos(BLOQUEADA),
        lambda: f.bajar_audio(BLOQUEADA, tmp_path),
    ):
        with pytest.raises(AccesoDetenido):
            llamada()
    assert ydl.llamadas == []


def test_un_fallo_de_yt_dlp_es_error_de_video(ydl: type[YdlFalso], tmp_path: Path) -> None:
    ydl.comportamiento["error"] = RuntimeError("HTTP Error 403")
    with pytest.raises(ErrorVideo):
        _fuente().metadatos(URL)
    with pytest.raises(ErrorVideo):
        _fuente().bajar_audio(URL, tmp_path / "audio")
    assert list((tmp_path / "audio").glob("*")) == []


def test_solo_se_baja_el_audio(ydl: type[YdlFalso], tmp_path: Path) -> None:
    ruta = _fuente().bajar_audio(URL, tmp_path / "a")
    assert ruta.exists() and ruta.parent == tmp_path / "a"
    assert ydl.llamadas[-1]["format"] == FORMATO_AUDIO


def test_subtitulos_prueban_la_pista_original_y_luego_espanol(ydl: type[YdlFalso]) -> None:
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhola\n"
    ydl.comportamiento["subtitulos"] = {"es-orig": None, "es": vtt}
    assert _fuente().subtitulos(URL) == vtt
    assert [c["subtitleslangs"] for c in ydl.llamadas] == [["es-orig"], ["es"]]


def test_sin_subtitulos_o_con_error_429_no_hay_texto(ydl: type[YdlFalso]) -> None:
    ydl.comportamiento["subtitulos"] = {"es-orig": RuntimeError("HTTP Error 429"), "es": None}
    assert _fuente().subtitulos(URL) is None


def _juntar(lista: list[Segmento]) -> Callable[[Segmento], bool]:
    def continuar(s: Segmento) -> bool:
        lista.append(s)
        return True

    return continuar


# --- faster-whisper ----------------------------------------------------------------------------------------


class _Seg:
    def __init__(self, start: float, end: float, text: str, avg_logprob: float) -> None:
        self.start, self.end, self.text, self.avg_logprob = start, end, text, avg_logprob


class _Info:
    duration = 20.0
    language = "es"


@pytest.fixture
def whisper(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    registro: dict[str, Any] = {"pedidos": 0}
    segmentos = [_Seg(0.0, 4.0, " uno ", -0.2), _Seg(4.5, 9.0, "dos", -0.3), _Seg(9.5, 15.0, "tres", -1.2)]

    class Modelo:
        def __init__(self, nombre: str, **kw: Any) -> None:
            registro["modelo"] = (nombre, kw)

        def transcribe(self, audio: Any, **kw: Any) -> tuple[Iterator[_Seg], _Info]:
            registro["audio"], registro["opciones"] = audio, kw

            def generar() -> Iterator[_Seg]:
                for s in segmentos:
                    registro["pedidos"] += 1
                    yield s

            return generar(), _Info()

    modulo = types.ModuleType("faster_whisper")
    modulo.WhisperModel = Modelo  # type: ignore[attr-defined]
    modulo.decode_audio = lambda ruta, sampling_rate: list(range(int(30 * sampling_rate)))  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", modulo)
    registro["segmentos"] = segmentos
    return registro


def test_transcribe_con_los_parametros_del_prototipo(whisper: dict[str, Any], tmp_path: Path) -> None:
    recibidos: list[Segmento] = []
    r = TranscriptorWhisper(tmp_path / "modelos-a").transcribir(
        tmp_path / "audio.m4a",
        modelo="small",
        desde_seg=0,
        vocabulario="Fresnillo, PRI",
        beam_size=5,
        continuar=_juntar(recibidos),
    )
    nombre, kw = whisper["modelo"]
    assert nombre == "small" and kw["compute_type"] == "int8" and kw["device"] == "cpu"
    assert kw["local_files_only"] is True
    o = whisper["opciones"]
    assert o["language"] == "es" and o["vad_filter"] is True and o["beam_size"] == 5
    assert o["condition_on_previous_text"] is False and o["initial_prompt"] == "Fresnillo, PRI"
    assert [s.texto for s in recibidos] == [s.text.strip() for s in whisper["segmentos"]]
    assert r.completa and r.duracion_seg == _Info.duration and r.idioma == _Info.language


def test_reanuda_cortando_el_audio_y_desplazando_los_tiempos(whisper: dict[str, Any], tmp_path: Path) -> None:
    desde = 12.5
    recibidos: list[Segmento] = []
    r = TranscriptorWhisper(tmp_path / "modelos-b").transcribir(
        tmp_path / "audio.m4a",
        modelo="base",
        desde_seg=desde,
        vocabulario="",
        beam_size=5,
        continuar=_juntar(recibidos),
    )
    assert len(whisper["audio"]) == 30 * MUESTREO - int(desde * MUESTREO)
    assert recibidos[0].inicio == round(whisper["segmentos"][0].start + desde, 2)
    assert r.duracion_seg == round(desde + _Info.duration, 1)
    assert whisper["opciones"]["initial_prompt"] is None


def test_se_detiene_entre_segmentos(whisper: dict[str, Any], tmp_path: Path) -> None:
    alto = 2
    recibidos: list[Segmento] = []

    def continuar(s: Segmento) -> bool:
        recibidos.append(s)
        return len(recibidos) < alto

    r = TranscriptorWhisper(tmp_path / "modelos-c").transcribir(
        tmp_path / "audio.m4a", modelo="small", desde_seg=0, vocabulario="", beam_size=5, continuar=continuar
    )
    assert not r.completa
    assert len(recibidos) == alto and whisper["pedidos"] == alto  # no pidió más segmentos al modelo


# --- Texto de los documentos propios ---------------------------------------------------------------------


def _docx(parrafos: list[str]) -> bytes:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    cuerpo = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in parrafos)
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{w}"><w:body>{cuerpo}</w:body></w:document>'
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as z:
        z.writestr("word/document.xml", xml)
    return salida.getvalue()


def _pdf(texto: str | None) -> bytes:
    """PDF mínimo de una página; sin texto si `texto` es None (como un escaneo)."""
    contenido = f"BT /F1 12 Tf 72 720 Td ({texto}) Tj ET".encode("latin-1") if texto else b""
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(contenido) + contenido + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    salida = bytearray(b"%PDF-1.4\n")
    posiciones = []
    for i, o in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objetos) + 1, xref)
    return bytes(salida)


def test_texto_de_docx_txt_y_pdf() -> None:
    e = ExtractorArchivos()
    parrafos = ["Primer párrafo de la entrevista.", "Segundo párrafo."]
    assert e.extraer("entrevista.docx", _docx(parrafos)) == "\n\n".join(parrafos)
    texto = "Nota en español con acentos."
    assert e.extraer("nota.txt", texto.encode("utf-8-sig")) == texto
    assert e.extraer("nota.txt", texto.encode("cp1252")) == texto
    frase = "Propuesta para el campo"
    assert frase in e.extraer("boletin.pdf", _pdf(frase))


def test_documentos_sin_texto_o_danados_se_rechazan() -> None:
    e = ExtractorArchivos()
    for nombre, contenido in (
        ("escaneo.pdf", _pdf(None)),
        ("vacio.docx", _docx([])),
        ("roto.docx", b"PK\x03\x04no es un zip"),
        ("roto.pdf", b"%PDF-1.4 basura"),
        ("vacio.txt", b"   \n"),
    ):
        with pytest.raises(ArchivoInvalido):
            e.extraer(nombre, contenido)


def test_ic12_queda_sin_conectar() -> None:
    from datetime import date

    with pytest.raises(FuenteNoConectada):
        AnunciosNoConectados().buscar("lalo", ("Lalo Arriaga",), date(2026, 10, 1), date(2026, 10, 31))
