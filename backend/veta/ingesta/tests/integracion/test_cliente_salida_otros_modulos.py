"""E10, sesión 3: el cliente HTTP común también envía (POST) y dice lo que permite `robots.txt`; otros módulos
lo obtienen, junto con el almacén de bronce, por `ingesta.aplicacion.red` (patrón de ADR-039)."""

import hashlib
from pathlib import Path

import pytest
from django.test import override_settings

from veta.ingesta.adaptadores.orm.bronce import DominioBloqueado
from veta.ingesta.aplicacion import red
from veta.ingesta.tests.servidor_local import Ruta, servidor_local

pytestmark = pytest.mark.django_db


def test_enviar_hace_post_con_el_cuerpo_y_respeta_las_reglas() -> None:
    cuerpo = b"f.req=%5B%5D"
    with servidor_local() as s:
        s.agregar({"/batch": Ruta(b"respuesta")})
        cliente = red.cliente_web(0)
        respuesta = cliente.enviar(s.url("/batch"), cuerpo, encabezados={"Content-Type": "text/plain"})
        pedidas = s.pedidas("/batch")
    assert respuesta.codigo == 200
    assert respuesta.cuerpo == b"respuesta"
    assert [p.cuerpo for p in pedidas] == [cuerpo]
    assert pedidas[0].encabezados["user-agent"] == cliente.agente  # type: ignore[attr-defined]


def test_enviar_a_un_dominio_bloqueado_se_detiene_sin_peticion() -> None:
    DominioBloqueado.objects.create(dominio="127.0.0.1", motivo="prueba", activo=True)
    with servidor_local() as s:
        with pytest.raises(red.AccesoDetenido):
            red.cliente_web(0).enviar(s.url("/batch"), b"x")
        assert s.pedidas("/batch") == []


@pytest.mark.parametrize(
    ("robots", "esperado"), [("User-agent: *\nDisallow:\n", True), ("User-agent: *\nDisallow: /\n", False)]
)
def test_permitido_por_robots_solo_informa(robots: str, esperado: bool) -> None:
    with servidor_local(robots) as s:
        s.agregar({"/nota": Ruta(b"<html></html>")})
        cliente = red.cliente_web(0)
        assert cliente.permitido_por_robots(s.url("/nota")) is esperado
        assert cliente.obtener(s.url("/nota")).codigo == 200


def test_guardar_original_por_huella(tmp_path: Path) -> None:
    contenido = b"texto pegado"
    with override_settings(VETA_BRONCE_DIR=tmp_path):
        guardado = red.guardar_original("p-abc.txt", contenido)
        otra_vez = red.guardar_original("p-abc.txt", contenido)
    assert guardado.sha256 == hashlib.sha256(contenido).hexdigest()
    assert (tmp_path / guardado.ruta).read_bytes() == contenido
    assert otra_vez.ruta == guardado.ruta
    assert not (tmp_path / ".temporal").exists()
