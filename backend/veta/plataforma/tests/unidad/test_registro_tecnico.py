"""Unidad: registro técnico en JSON a la salida estándar (ADR-029).

Cada línea es un objeto JSON con momento UTC, nivel, registrador y mensaje; lleva los ids de correlación
(petición, tarea y campaña) cuando existen; y nunca lleva datos personales, ni en el mensaje ni en la
traza de un error (R9).
"""

import json
import logging
import logging.config
import re

import pytest
from django.http import HttpRequest, HttpResponse

from veta.compartido.datos_personales import MARCA
from veta.plataforma.adaptadores.registro import contexto
from veta.plataforma.adaptadores.registro.formato import FiltroContexto, FormateadorJson
from veta.plataforma.adaptadores.registro.middleware import IdPeticionMiddleware


def _registro(mensaje: str, *args: object, nivel: int = logging.INFO, exc: bool = False) -> logging.LogRecord:
    info = None
    if exc:
        try:
            raise ValueError("falló con a@b.mx")
        except ValueError:
            import sys

            info = sys.exc_info()
    r = logging.LogRecord("veta.prueba", nivel, __file__, 10, mensaje, args, info)
    FiltroContexto().filter(r)
    return r


def _json(r: logging.LogRecord) -> dict[str, object]:
    salida: dict[str, object] = json.loads(FormateadorJson().format(r))
    return salida


@pytest.fixture(autouse=True)
def _contexto_limpio() -> None:
    contexto.limpiar()


class TestFormato:
    def test_una_linea_json_con_campos_basicos(self) -> None:
        linea = FormateadorJson().format(_registro("carga %s lista", "EIC2025"))
        assert "\n" not in linea
        d = json.loads(linea)
        assert (d["nivel"], d["registrador"], d["mensaje"]) == ("INFO", "veta.prueba", "carga EIC2025 lista")
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", str(d["momento"]))

    def test_retira_datos_personales_del_mensaje_y_sus_argumentos(self) -> None:
        d = _json(_registro("contacto %s, tel 4921234567", "persona@ejemplo.com"))
        assert d["mensaje"] == f"contacto {MARCA}, tel {MARCA}"

    def test_la_traza_del_error_va_limpia(self) -> None:
        d = _json(_registro("error", nivel=logging.ERROR, exc=True))
        assert "ValueError" in str(d["error"])
        assert "a@b.mx" not in str(d["error"])
        assert MARCA in str(d["error"])

    def test_sin_contexto_no_aparecen_ids(self) -> None:
        d = _json(_registro("x"))
        assert not {"id_peticion", "id_tarea", "campana_id"} & set(d)

    def test_con_contexto_aparecen_los_ids(self) -> None:
        contexto.fijar(id_peticion="abc123", campana_id=7, id_tarea="t-1")
        d = _json(_registro("x"))
        assert (d["id_peticion"], d["campana_id"], d["id_tarea"]) == ("abc123", 7, "t-1")

    def test_campos_extra_permitidos_y_limpios(self) -> None:
        r = _registro("petición")
        r.ruta = "/api/ficha/persona@ejemplo.com"  # type: ignore[attr-defined]
        r.estado = 200  # type: ignore[attr-defined]
        r.secreto = "no debe salir"  # type: ignore[attr-defined]
        d = _json(r)
        assert d["ruta"] == f"/api/ficha/{MARCA}"
        assert d["estado"] == 200
        assert "secreto" not in d


class TestMiddleware:
    def _correr(self, request: HttpRequest, vista: object = None) -> HttpResponse:
        def vista_por_defecto(r: HttpRequest) -> HttpResponse:
            HttpResponse.contexto_visto = contexto.actual()  # type: ignore[attr-defined]
            return HttpResponse("ok", status=201)

        return IdPeticionMiddleware(vista or vista_por_defecto)(request)  # type: ignore[arg-type]

    def test_asigna_un_id_y_lo_devuelve_en_la_cabecera(self) -> None:
        r = HttpRequest()
        r.method, r.path = "GET", "/api/sesion"
        respuesta = self._correr(r)
        assert re.fullmatch(r"[0-9a-f]{32}", respuesta["X-Request-ID"])
        assert HttpResponse.contexto_visto["id_peticion"] == respuesta["X-Request-ID"]  # type: ignore[attr-defined]

    def test_respeta_un_id_entrante_valido_y_reemplaza_uno_invalido(self) -> None:
        bueno = HttpRequest()
        bueno.method, bueno.path = "GET", "/"
        bueno.META["HTTP_X_REQUEST_ID"] = "a" * 32
        assert self._correr(bueno)["X-Request-ID"] == "a" * 32
        malo = HttpRequest()
        malo.method, malo.path = "GET", "/"
        malo.META["HTTP_X_REQUEST_ID"] = "<script>persona@ejemplo.com"
        assert re.fullmatch(r"[0-9a-f]{32}", self._correr(malo)["X-Request-ID"])

    def test_limpia_el_contexto_al_terminar_aunque_falle(self) -> None:
        r = HttpRequest()
        r.method, r.path = "GET", "/"

        def falla(_: HttpRequest) -> HttpResponse:
            raise RuntimeError("x")

        with pytest.raises(RuntimeError):
            self._correr(r, falla)
        assert contexto.actual() == {}

    def test_registra_la_peticion_sin_la_cadena_de_consulta(self, caplog: pytest.LogCaptureFixture) -> None:
        r = HttpRequest()
        r.method, r.path = "GET", "/api/ficha/32010"
        r.META["QUERY_STRING"] = "correo=persona@ejemplo.com"
        with caplog.at_level(logging.INFO, logger="veta.peticion"):
            self._correr(r)
        registro = next(x for x in caplog.records if x.name == "veta.peticion")
        assert (registro.metodo, registro.ruta, registro.estado) == ("GET", "/api/ficha/32010", 201)  # type: ignore[attr-defined]
        assert registro.duracion_ms >= 0  # type: ignore[attr-defined]
        assert "persona@ejemplo.com" not in registro.getMessage()


def test_la_configuracion_de_logging_de_los_settings_es_valida() -> None:
    from config.settings.base import LOGGING

    logging.config.dictConfig(LOGGING)
    raiz = logging.getLogger()
    assert any(isinstance(h.formatter, FormateadorJson) for h in raiz.handlers)


def test_con_id_tarea_fija_el_id_durante_la_tarea_y_lo_limpia() -> None:
    vistos: list[dict[str, object]] = []

    @contexto.con_id_tarea("despachar_outbox")
    def tarea(x: int) -> int:
        vistos.append(contexto.actual())
        return x * 2

    assert tarea(3) == 6
    assert re.fullmatch(r"despachar_outbox:[0-9a-f]{12}", str(vistos[0]["id_tarea"]))
    assert contexto.actual() == {}


def test_fijar_ignora_valores_nulos_y_conserva_los_anteriores() -> None:
    contexto.fijar(id_peticion="p1")
    contexto.fijar(campana_id=None)
    contexto.fijar(campana_id=4)
    assert contexto.actual() == {"id_peticion": "p1", "campana_id": 4}
