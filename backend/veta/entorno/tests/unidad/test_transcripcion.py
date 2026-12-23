"""Bandeja de videos y cola nocturna (E10, sesión 4): reglas puras.

Los ids y el texto de los subtítulos se comparan con `tests/datos/prototipo_video.json`, generado con el
código real del prototipo (`comun_videos.id_de` y `v1_subtitulos.vtt_a_texto`) sobre entradas sintéticas.
"""

import csv
import json
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from veta.entorno.dominio import transcripcion as t
from veta.entorno.dominio.parametros import ParametrosInvalidos, ParametrosRecoleccion, leer_parametros
from veta.entorno.dominio.video import Segmento

BACKEND = Path(__file__).resolve().parents[4]
REF: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parents[1] / "datos" / "prototipo_video.json").read_text(encoding="utf-8")
)
MX = ZoneInfo("America/Mexico_City")


def _filas() -> list[dict[str, str]]:
    with (BACKEND / "catalogos" / "discurso" / "parametros.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def p() -> ParametrosRecoleccion:
    return leer_parametros(_filas())


@pytest.fixture(scope="module")
def cat() -> t.CatalogosVideo:
    return t.CatalogosVideo(
        tipos={"entrevista", "discurso"},
        prioridades={"alta", "media", "baja"},
        actores={"lalo", "villegas"},
        motivos_descarte={"no_relevante", "otro"},
    )


# --- URL ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "caso", [c for c in REF["id_de"] if c["id"].startswith("yt-")], ids=lambda c: c["url"]
)
def test_el_id_de_un_video_es_el_del_prototipo(caso: dict[str, str]) -> None:
    assert t.video_id(caso["url"]) == caso["id"]


@pytest.mark.parametrize(
    "caso", [c for c in REF["id_de"] if c["id"].startswith("v-")], ids=lambda c: c["url"]
)
def test_lo_que_no_es_un_video_suelto_de_youtube_se_rechaza(caso: dict[str, str]) -> None:
    # El prototipo les daba un id `v-<huella>`; VETA solo acepta videos sueltos de YouTube (9 nov 2026).
    with pytest.raises(t.UrlNoValida):
        t.video_id(caso["url"])


def test_un_id_valido_en_otro_sitio_no_pasa_por_youtube() -> None:
    url = next(c["url"] for c in REF["id_de"] if c["id"].startswith("yt-"))
    with pytest.raises(t.UrlNoValida):
        t.video_id(url.replace("www.youtube.com", "otro-sitio.example"))


def test_la_url_canonica_quita_lista_y_minuto() -> None:
    con_lista = next(c for c in REF["id_de"] if "list=" in c["url"] and c["id"].startswith("yt-"))
    canonica = t.url_canonica(t.video_id(con_lista["url"]))
    assert "list=" not in canonica and "&" not in canonica
    assert t.video_id(canonica) == con_lista["id"]


# --- Metadatos y subtítulos --------------------------------------------------------------------------------


def test_metadatos_de_yt_dlp() -> None:
    titulo, canal, duracion = "  Entrevista  ", "Canal X", 1234.6
    info = {
        "title": titulo,
        "channel": canal,
        "uploader": "Otro",
        "upload_date": "20261020",
        "duration": duracion,
    }
    m = t.metadatos(info)
    assert m.titulo == titulo.strip()
    assert m.canal == canal
    assert m.fecha_publicacion == date(2026, 10, 20)
    assert m.duracion_seg == round(duracion)


def test_sin_canal_toma_a_quien_subio_y_sin_fecha_queda_vacia() -> None:
    info = {"title": "x", "uploader": "Quien subió", "upload_date": "2026", "duration": None}
    m = t.metadatos(info)
    assert m.canal == info["uploader"]
    assert m.fecha_publicacion is None and m.duracion_seg is None


@pytest.mark.parametrize(
    "info", [{"_type": "playlist"}, {"live_status": "is_live"}, {"live_status": "is_upcoming"}]
)
def test_listas_y_transmisiones_en_curso_no_entran(info: dict[str, str]) -> None:
    with pytest.raises(t.UrlNoValida):
        t.metadatos(info)


@pytest.mark.parametrize("caso", REF["vtt_a_texto"], ids=lambda c: str(len(c["vtt"])))
def test_subtitulos_como_el_prototipo(caso: dict[str, str]) -> None:
    assert t.vtt_a_texto(caso["vtt"]) == caso["texto"]


# --- Alta y estados ----------------------------------------------------------------------------------------


def test_alta_valida(p: ParametrosRecoleccion, cat: t.CatalogosVideo) -> None:
    caso = REF["id_de"][0]
    e = t.EntradaVideo(caso["url"], "entrevista", "media", "lalo", p.modelo_whisper)
    assert t.validar_alta(e, cat, p) == caso["id"]


def test_alta_junta_todos_los_errores(p: ParametrosRecoleccion, cat: t.CatalogosVideo) -> None:
    e = t.EntradaVideo("https://www.youtube.com/@canal", "x", "urgente", "nadie", "large-v3")
    with pytest.raises(t.VideoInvalido) as error:
        t.validar_alta(e, cat, p)
    campos = {x.split(":")[0] for x in error.value.errores}
    assert campos == {"url", "tipo", "prioridad", "actor", "modelo"}


def test_cambio_de_prioridad_y_modelo(p: ParametrosRecoleccion, cat: t.CatalogosVideo) -> None:
    t.validar_cambio("alta", p.modelos_whisper[-1], cat, p)
    with pytest.raises(t.VideoInvalido):
        t.validar_cambio("urgente", "", cat, p)


def test_descarte_con_motivo_de_la_lista(cat: t.CatalogosVideo) -> None:
    t.validar_descarte("no_relevante", cat)
    with pytest.raises(t.VideoInvalido):
        t.validar_descarte("porque_si", cat)


@pytest.mark.parametrize(("accion", "regla"), list(t.TRANSICIONES.items()))
def test_transiciones(accion: str, regla: tuple[frozenset[str], str | None]) -> None:
    desde, destino = regla
    estados = {"pendiente", "descargando", "transcribiendo", "transcrito", "descartado", "error", "cancelado"}
    for estado in estados:
        if estado in desde:
            assert t.transicion(estado, accion) == (destino or estado)
        else:
            with pytest.raises(t.TransicionInvalida):
                t.transicion(estado, accion)


def test_un_video_transcrito_no_se_descarta_ni_se_cancela() -> None:
    for accion in ("descartar", "cancelar", "reintentar"):
        with pytest.raises(t.TransicionInvalida):
            t.transicion("transcrito", accion)


# --- Ventana, cola y reanudación ---------------------------------------------------------------------------


def test_ventana_que_cruza_la_medianoche(p: ParametrosRecoleccion) -> None:
    v = t.Ventana.de(p)
    assert v.inicio > v.fin  # la de la semilla cruza la medianoche
    assert v.contiene(v.inicio) and not v.contiene(v.fin)
    assert v.contiene(time(0, 0))
    medio_dia = time(12, 0)
    assert not v.contiene(medio_dia)
    antes_de_medianoche = datetime.combine(date(2026, 11, 9), v.inicio, MX)
    cierre = v.cierre(antes_de_medianoche)
    assert cierre is not None and cierre.date() == date(2026, 11, 10) and cierre.time() == v.fin
    despues = datetime.combine(date(2026, 11, 10), time(0, 30), MX)
    assert v.cierre(despues) == cierre
    assert v.cierre(datetime.combine(date(2026, 11, 10), medio_dia, MX)) is None
    assert v.minutos() == (24 * 60 - (v.inicio.hour * 60 + v.inicio.minute)) + v.fin.hour * 60 + v.fin.minute


def test_ventana_dentro_del_dia(p: ParametrosRecoleccion) -> None:
    v = t.Ventana.de(replace(p, ventana_inicio="13:00", ventana_fin="15:30"))
    assert v.contiene(time(14, 0)) and not v.contiene(time(15, 30)) and not v.contiene(time(12, 59))
    assert v.minutos() == 150


@pytest.mark.parametrize("hora", ["2230", "25:00", "22:3", "aa:bb"])
def test_la_ventana_mal_escrita_detiene_la_carga(hora: str) -> None:
    filas = [dict(f, valor=hora) if f["parametro"] == "ventana_inicio" else f for f in _filas()]
    with pytest.raises(ParametrosInvalidos):
        leer_parametros(filas)


def test_el_modelo_por_omision_debe_estar_permitido() -> None:
    filas = [dict(f, valor="large-v3") if f["parametro"] == "modelo_whisper" else f for f in _filas()]
    with pytest.raises(ParametrosInvalidos):
        leer_parametros(filas)


def test_la_cola_sigue_primero_lo_que_quedo_a_medias_luego_prioridad_y_antiguedad() -> None:
    base = datetime(2026, 11, 1, tzinfo=MX)
    candidatos = [
        t.EnCola("video", 1, 1, base + timedelta(days=2), 0),
        t.EnCola("video", 2, 2, base, 0),
        t.EnCola("archivo", 3, 1, base + timedelta(days=1), 0),
        t.EnCola("video", 4, 3, base + timedelta(days=5), 120.5),
    ]
    orden = []
    resto = list(candidatos)
    while resto:
        s = t.siguiente(resto)
        assert s is not None
        orden.append(s.id)
        resto.remove(s)
    parcial = [c.id for c in candidatos if c.reanudar_desde_seg > 0]
    completos = sorted(
        (c for c in candidatos if c.reanudar_desde_seg <= 0), key=lambda c: (c.prioridad_orden, c.creado_en)
    )
    assert orden == parcial + [c.id for c in completos]
    assert t.siguiente([]) is None


def test_reanudar_une_los_segmentos_de_dos_noches() -> None:
    previos = [Segmento(0.0, 4.5, "uno", -0.2), Segmento(4.8, 9.0, "dos", -0.3)]
    desde = t.reanudar_desde(previos)
    nuevos = [Segmento(0.0, 3.25, "tres", -0.1), Segmento(3.5, 7.0, "cuatro", -1.5)]
    unidos = t.unir(previos, nuevos, desde)
    assert [s.texto for s in unidos] == [s.texto for s in previos + nuevos]
    assert unidos[len(previos)].inicio == round(nuevos[0].inicio + desde, 2)
    assert unidos[-1].fin == round(nuevos[-1].fin + desde, 2)
    assert t.reanudar_desde(unidos) == unidos[-1].fin
    assert t.reanudar_desde([]) == 0.0


def test_estimacion_de_minutos_y_noches(p: ParametrosRecoleccion) -> None:
    v = t.Ventana.de(p)
    una_hora = 3600
    assert t.minutos_estimados(una_hora, p) == p.minutos_por_hora_audio
    total = t.minutos_estimados(una_hora * 10, p)
    assert t.noches_estimadas(total, v) == -(-total // v.minutos())
    assert t.noches_estimadas(0, v) == 0
