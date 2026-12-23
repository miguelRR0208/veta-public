"""Unidad: reglas de la salida a la red (E6, RT-06, R1): esquema, bloqueos, robots.txt y secretos."""

import pytest

from veta.ingesta.dominio import red

AGENTE = "VETA/0.1 (prueba)"


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://ieez.org.mx/archivo.xlsx", "ieez.org.mx"),
        ("https://www.ieez.org.mx/x", "ieez.org.mx"),
        ("https://sub.ieez.org.mx/x", "ieez.org.mx"),
        ("https://IEEZ.org.mx./x", "ieez.org.mx"),
        ("https://noieez.org.mx/x", None),
        ("https://ieez.org.mx.ejemplo.com/x", None),
        ("https://www.inegi.org.mx/x", None),
    ],
)
def test_dominio_bloqueado_cuenta_subdominios_y_nada_mas(url: str, esperado: str | None) -> None:
    assert red.dominio_bloqueado(url, ["www.ieez.org.mx"]) == esperado


def test_solo_https_y_http_local_cuando_se_permite() -> None:
    assert red.esquema_permitido("https://www.banxico.org.mx/x")
    assert not red.esquema_permitido("http://www.banxico.org.mx/x")
    assert not red.esquema_permitido("ftp://ejemplo.mx/x")
    assert not red.esquema_permitido("http://127.0.0.1:8000/x")
    assert red.esquema_permitido("http://127.0.0.1:8000/x", permitir_local=True)
    assert not red.esquema_permitido("http://ejemplo.mx/x", permitir_local=True)


@pytest.mark.parametrize(
    ("codigo", "prohibido", "con_texto"),
    [(200, False, True), (404, False, False), (410, False, False), (500, True, False), (None, True, False)],
)
def test_robots_segun_rfc_9309(codigo: int | None, prohibido: bool, con_texto: bool) -> None:
    robots = red.interpretar_robots(codigo, "User-agent: *\nDisallow:\n")
    assert robots.todo_prohibido is prohibido
    assert (robots.texto is not None) is con_texto


def test_robots_permite_y_prohibe_por_ruta_y_agente() -> None:
    texto = "User-agent: *\nDisallow: /privado/\n\nUser-agent: VETA\nDisallow: /solo-veta/\n"
    robots = red.interpretar_robots(200, texto)
    assert red.robots_permite(robots, AGENTE, "https://ejemplo.mx/datos/a.csv")
    assert not red.robots_permite(robots, AGENTE, "https://ejemplo.mx/solo-veta/a.csv")
    assert red.robots_permite(red.interpretar_robots(404, None), AGENTE, "https://ejemplo.mx/privado/x")
    assert not red.robots_permite(red.interpretar_robots(503, None), AGENTE, "https://ejemplo.mx/x")


def test_robots_que_prohibe_todo() -> None:
    robots = red.interpretar_robots(200, "User-agent: *\nDisallow: /\n")
    assert not red.robots_permite(robots, AGENTE, "https://ejemplo.mx/datos.csv")


def test_url_de_robots() -> None:
    assert red.url_robots("https://a.mx:8443/x/y?z=1") == "https://a.mx:8443/robots.txt"


def test_ocultar_secretos() -> None:
    url = "https://inegi.org.mx/INDICATOR/1/es/00/true/BISE/2.0/abc-123?type=json"
    oculto = red.ocultar_secretos(url, ["abc-123", ""])
    assert "abc-123" not in oculto
    assert oculto.endswith(f"/2.0/{red.OCULTO}?type=json")


def test_crawl_delay_y_uri() -> None:
    robots = red.interpretar_robots(200, "User-agent: *\nDisallow: /api/\nCrawl-Delay: 10\n")
    assert red.retraso_robots(robots, AGENTE) == 10.0
    assert not red.robots_permite(robots, AGENTE, "https://www.datos.gob.mx/api/3/action/x")
    assert red.retraso_robots(red.interpretar_robots(404, None), AGENTE) is None
    assert red.a_uri("https://www.cnbv.gob.mx/Inclusión/a b.xlsx?x=á") == (
        "https://www.cnbv.gob.mx/Inclusi%C3%B3n/a%20b.xlsx?x=%C3%A1"
    )
    ya = "https://www.cnbv.gob.mx/Inclusi%C3%B3n/x.xlsx?f=%7B%22a%22%3A1%7D"
    assert red.a_uri(ya) == ya
