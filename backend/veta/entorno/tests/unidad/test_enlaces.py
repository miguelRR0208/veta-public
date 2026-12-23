"""Liga al original de una cita (E9, sesión 4): YouTube en su minuto y prensa con fragmento de texto."""

from urllib.parse import parse_qs, unquote, urlsplit

from veta.entorno.dominio.enlaces import PALABRAS_FRAGMENTO, enlace_original
from veta.entorno.dominio.video import segundos


def test_youtube_abre_en_el_minuto_citado() -> None:
    url = "https://www.youtube.com/watch?v=abc&t=5"
    liga = enlace_original(url, "00:27:15")
    consulta = parse_qs(urlsplit(liga).query)
    assert consulta["v"] == ["abc"] and consulta["t"] == [str(segundos("00:27:15"))]


def test_prensa_resalta_el_inicio_del_parrafo() -> None:
    parrafo = "El agua es un derecho, y hay que cuidarla - dijo en la gira por los municipios del norte."
    liga = enlace_original("https://a.mx/nota", "§2", parrafo)
    assert liga.startswith("https://a.mx/nota#:~:text=")
    fragmento = liga.split("#:~:text=", 1)[1]
    assert "-" not in fragmento and "," not in fragmento and " " not in fragmento
    assert unquote(fragmento) == " ".join(parrafo.split()[:PALABRAS_FRAGMENTO])


def test_sin_parrafo_o_sin_localizador_conocido_queda_la_liga() -> None:
    assert enlace_original("https://a.mx/nota", "§2", None) == "https://a.mx/nota"
    assert enlace_original("https://a.mx/video", "00:01:00") == "https://a.mx/video"  # no es YouTube
    assert enlace_original("", "§1", "Texto") == ""
