"""IC-09 (E10, sesión 3): reglas puras de la prensa y el adaptador con un cliente falso. Nada sale a la red.

Las respuestas son sintéticas con la forma de las reales (RSS de Google News, `batchexecute`, API de
WordPress): no llevan textos de terceros ni datos de personas. Los valores esperados salen de los mismos datos
de entrada.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from urllib.parse import parse_qs, urlsplit

import pytest

from veta.entorno.adaptadores.red.prensa import FuentePrensaWeb
from veta.entorno.dominio import prensa
from veta.entorno.dominio.prensa import PrensaBloqueada
from veta.ingesta.aplicacion.red import ErrorRed

MEDIO = "Diario de Prueba"
NOTAS = [
    ("Inauguran pozo de agua en un municipio", datetime(2026, 10, 3, 15, 30, tzinfo=UTC), "CBMiAAA"),
    ("Debate sobre el fondo minero", datetime(2026, 10, 5, 9, 0, tzinfo=UTC), "CBMiBBB"),
]
URL_MEDIO = "https://diario.example/2026/10/03/pozo"


def _rss(notas: list[tuple[str, datetime, str]]) -> bytes:
    items = "".join(
        f"<item><title>{t} - {MEDIO}</title><link>https://news.google.com/rss/articles/{a}?oc=5</link>"
        f"<pubDate>{format_datetime(f)}</pubDate><source url='https://diario.example'>{MEDIO}</source></item>"
        for t, f, a in notas
    )
    return f"<?xml version='1.0'?><rss><channel>{items}</channel></rss>".encode()


def _batch(url: str) -> bytes:
    interno = json.dumps(["garturlres", url, 1])
    externo = [
        ["wrb.fr", "Fbv4je", interno, None, None, None, "generic"],
        ["di", 10],
        ["af.httprm", 10, "x", 1],
    ]
    return (")]}'\n\n" + json.dumps(externo)).encode()


@dataclass
class _Respuesta:
    url: str
    codigo: int
    cuerpo: bytes | None
    encabezados: Mapping[str, str] = field(default_factory=dict)

    def encabezado(self, nombre: str) -> str | None:
        return self.encabezados.get(nombre.lower())


class ClienteFalso:
    def exigir_permiso(self, url: str) -> None:
        return None

    def __init__(self, respuestas: Mapping[str, _Respuesta], robots: bool = True) -> None:
        self.respuestas = respuestas
        self.robots = robots
        self.notas: list[str] = []
        self.pedidas: list[tuple[str, str, bytes | None]] = []

    def _buscar(self, url: str) -> _Respuesta:
        for prefijo, respuesta in self.respuestas.items():
            if url.startswith(prefijo):
                return respuesta
        return _Respuesta(url, 404, b"")

    def obtener(self, url: str, *, encabezados: Mapping[str, str] | None = None) -> _Respuesta:
        self.pedidas.append(("GET", url, None))
        return self._buscar(url)

    def enviar(self, url: str, datos: bytes, *, encabezados: Mapping[str, str] | None = None) -> _Respuesta:
        self.pedidas.append(("POST", url, datos))
        return self._buscar(url)

    def permitido_por_robots(self, url: str) -> bool:
        return self.robots


# ------------------------------------------------------------------------------------------- reglas puras


def test_tramos_cubren_el_rango_sin_huecos_ni_traslapes() -> None:
    desde, hasta, dias = date(2026, 9, 20), date(2026, 10, 30), 7
    partes = prensa.tramos(desde, hasta, dias)
    assert partes[0][0] == desde and partes[-1][1] == hasta
    assert all(a < b <= a + timedelta(days=dias) for a, b in partes)
    assert all(partes[i][1] == partes[i + 1][0] for i in range(len(partes) - 1))
    assert prensa.tramos(hasta, hasta, dias) == []


def test_url_de_busqueda_lleva_el_tramo() -> None:
    url = prensa.url_busqueda_gn('"Eduardo Arriaga"', date(2026, 10, 1), date(2026, 10, 8))
    q = parse_qs(urlsplit(url).query)["q"][0]
    assert q == '"Eduardo Arriaga" after:2026-10-01 before:2026-10-08'


def test_rss_quita_el_medio_del_titulo_y_pasa_la_fecha_a_utc() -> None:
    piezas = prensa.leer_rss_gn(_rss(NOTAS))
    assert [(p.titulo, p.medio, p.fecha_publicacion) for p in piezas] == [(t, MEDIO, f) for t, f, _ in NOTAS]
    assert [prensa.id_articulo_gn(p.enlace_agregador) for p in piezas] == [a for _, _, a in NOTAS]
    assert {p.mecanismo for p in piezas} == {"google_news"}


def test_resolucion_sin_firmas_o_respuesta_rara_no_inventa_url() -> None:
    assert prensa.peticion_resolver_gn("<html></html>", "CBMiAAA") is None
    assert prensa.leer_resolucion_gn(b"no es json") == ""


def test_wp_desescapa_el_titulo_y_conserva_el_cuerpo() -> None:
    entradas = [
        {
            "id": 1,
            "date": "2026-10-03T10:00:00",
            "link": URL_MEDIO,
            "title": {"rendered": "Agua &#8220;ya&#8221; en el pozo"},
            "content": {"rendered": "<p>uno</p>"},
        }
    ]
    (pieza,) = prensa.leer_wp(json.dumps(entradas).encode(), MEDIO)
    assert pieza.titulo == "Agua “ya” en el pozo"
    assert pieza.html == entradas[0]["content"]["rendered"]  # type: ignore[index]
    assert pieza.fecha_publicacion == datetime.fromisoformat(str(entradas[0]["date"]))
    assert pieza.url == URL_MEDIO and pieza.mecanismo == "wordpress"


@pytest.mark.parametrize("codigo", sorted(prensa.CODIGOS_BLOQUEO))
def test_codigos_de_bloqueo(codigo: int) -> None:
    assert prensa.es_bloqueo(codigo, b"")


def test_verificacion_humana_es_bloqueo_y_un_200_normal_no() -> None:
    assert prensa.es_bloqueo(200, b"<title>Just a moment...</title>")
    assert not prensa.es_bloqueo(200, b"<html><p>nota</p></html>")


def test_texto_corto_segun_el_minimo() -> None:
    assert prensa.estado_por_palabras(59, 60) == "texto_corto"
    assert prensa.estado_por_palabras(60, 60) == "ok"


# ------------------------------------------------------------------------------------------- adaptador


def test_google_news_busca_y_resuelve_con_las_firmas_de_la_pagina() -> None:
    articulo = NOTAS[0][2]
    pagina = b'<div data-n-a-sg="FIRMA" data-n-a-ts="1730000000"></div>'
    cliente = ClienteFalso(
        {
            "https://news.google.com/rss/search": _Respuesta("rss", 200, _rss(NOTAS)),
            prensa.GN_ARTICULO.format(art=articulo): _Respuesta("art", 200, pagina),
            prensa.GN_BATCH: _Respuesta("batch", 200, _batch(URL_MEDIO)),
        }
    )
    fuente = FuentePrensaWeb(cliente)
    piezas = fuente.buscar_google_news("consulta", date(2026, 10, 1), date(2026, 10, 8))
    assert len(piezas) == len(NOTAS)
    assert fuente.resolver_google_news(piezas[0].enlace_agregador) == URL_MEDIO
    metodo, _, datos = cliente.pedidas[-1]
    assert metodo == "POST" and datos is not None
    for parte in (articulo, "1730000000", "FIRMA"):
        assert parte in parse_qs(datos.decode())["f.req"][0]


def test_google_news_que_no_responde_200_es_error_de_red() -> None:
    fuente = FuentePrensaWeb(ClienteFalso({}))
    with pytest.raises(ErrorRed):
        fuente.buscar_google_news("consulta", date(2026, 10, 1), date(2026, 10, 8))


def _entrada(i: int) -> dict[str, object]:
    return {
        "id": i,
        "date": f"2026-10-0{i}T10:00:00",
        "link": f"https://sitio.example/{i}",
        "title": {"rendered": f"Nota {i}"},
        "content": {"rendered": f"<p>cuerpo {i}</p>"},
    }


def test_wordpress_recorre_todas_las_paginas() -> None:
    paginas = [[_entrada(1), _entrada(2)], [_entrada(3)]]
    base = "https://sitio.example/wp-json/wp/v2/posts?"
    respuestas = {}
    for n, entradas in enumerate(paginas, start=1):
        url = prensa.url_busqueda_wp("sitio.example", "Arriaga", date(2026, 10, 1), date(2026, 10, 8), n)
        respuestas[url] = _Respuesta(
            url, 200, json.dumps(entradas).encode(), {"x-wp-totalpages": str(len(paginas))}
        )
    cliente = ClienteFalso(respuestas)
    piezas = FuentePrensaWeb(cliente).buscar_wordpress(
        "sitio.example", MEDIO, "Arriaga", date(2026, 10, 1), date(2026, 10, 8)
    )
    assert [p.url for p in piezas] == [e["link"] for pag in paginas for e in pag]
    assert all(u.startswith(base) for _, u, _ in cliente.pedidas)
    assert len(cliente.pedidas) == len(paginas)


def test_wordpress_que_niega_el_acceso_no_se_evade() -> None:
    cliente = ClienteFalso({"https://sitio.example/": _Respuesta("x", 403, b"")})
    with pytest.raises(PrensaBloqueada):
        FuentePrensaWeb(cliente).buscar_wordpress(
            "sitio.example", MEDIO, "x", date(2026, 10, 1), date(2026, 10, 8)
        )
    assert len(cliente.pedidas) == 1


def test_descargar_guarda_lo_que_dice_robots() -> None:
    cliente = ClienteFalso({URL_MEDIO: _Respuesta(URL_MEDIO, 200, b"<html/>")}, robots=False)
    descarga = FuentePrensaWeb(cliente).descargar(URL_MEDIO)
    assert (descarga.codigo, descarga.cuerpo, descarga.robots_permitido) == (200, b"<html/>", False)


def test_extraer_trae_el_cuerpo_de_la_nota() -> None:
    parrafos = [
        "El ayuntamiento presentó el programa de pozos para las comunidades del norte del municipio.",
        "La obra contempla tres etapas y la primera comenzará antes de que termine el año en curso.",
        "Vecinos de las comunidades pidieron que el agua llegue también a las escuelas de la zona.",
    ]
    cuerpo = "".join(f"<p>{p}</p>" for p in parrafos)
    html = (
        "<html><head><title>Nota</title></head><body><nav>Inicio | Secciones</nav>"
        f"<article><h1>Programa de pozos</h1>{cuerpo}</article>"
        "<footer>Aviso de privacidad</footer></body></html>"
    )
    texto = FuentePrensaWeb(ClienteFalso({})).extraer(html, URL_MEDIO)
    for p in parrafos:
        assert p in texto
