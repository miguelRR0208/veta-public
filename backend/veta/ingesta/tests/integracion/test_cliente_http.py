"""Integración (sin base): cliente HTTP común contra un servidor local (E6, RT-06, R1, R9).

Certificados siempre verificados, robots.txt, dominios bloqueados (también tras una redirección), agente
identificable, espera entre peticiones, límites de tamaño y tiempo, y descargas cortadas o lentas que se
abandonan sin reanudar. Nada sale a la red.
"""

import re
import ssl
from pathlib import Path

import pytest
from django.conf import settings

from veta.ingesta.adaptadores.red.cliente import ClienteHttp, contexto_tls
from veta.ingesta.puertos.revision import ErrorRevision, RevisionEnPausa
from veta.ingesta.tests.servidor_local import Ruta, servidor_local

AGENTE = "VETA/0.1 (prueba)"
INGESTA = Path(__file__).resolve().parents[2]


def _cliente(**cambios: object) -> ClienteHttp:
    valores: dict[str, object] = {"agente": AGENTE, "espera_minima_s": 0, "permitir_local": True}
    valores.update(cambios)
    return ClienteHttp(**valores)  # type: ignore[arg-type]


def test_verificacion_de_certificados_siempre_activa_con_intermedios() -> None:
    sin = contexto_tls(None)
    con = contexto_tls(Path(settings.VETA_RED_INTERMEDIOS))
    for contexto in (sin, con, _cliente().contexto):
        assert contexto.verify_mode == ssl.CERT_REQUIRED
        assert contexto.check_hostname is True
    texto = Path(settings.VETA_RED_INTERMEDIOS).read_text(encoding="utf-8")
    assert con.cert_store_stats()["x509_ca"] == sin.cert_store_stats()["x509_ca"] + texto.count("BEGIN CERT")


def test_ningun_codigo_de_ingesta_desactiva_la_verificacion() -> None:
    prohibido = re.compile(
        r"CERT_NONE|_create_unverified_context|check_hostname\s*=\s*False|verify\s*=\s*False"
    )
    culpables = [
        str(p.relative_to(INGESTA))
        for p in INGESTA.rglob("*.py")
        if "tests" not in p.parts and prohibido.search(p.read_text(encoding="utf-8"))
    ]
    assert culpables == []


def test_agente_identificable_y_robots_solo_avisa() -> None:
    """Decisión del 6 nov: robots.txt no detiene; si prohíbe la ruta, queda una nota (una sola vez)."""
    with servidor_local("User-agent: *\nDisallow: /privado/\n") as s:
        s.agregar(
            {
                "/datos.csv": Ruta(b"a,b\n1,2\n", 200, {"Content-Type": "text/csv"}),
                "/privado/x.csv": Ruta(b"c\n3\n"),
            }
        )
        cliente = _cliente()
        respuesta = cliente.obtener(s.url("/datos.csv"))
        assert respuesta.codigo == 200 and respuesta.cuerpo == b"a,b\n1,2\n"
        assert cliente.notas == []
        cliente.obtener(s.url("/privado/x.csv"))
        cliente.obtener(s.url("/privado/x.csv"))
        assert len(cliente.notas) == 1 and "robots.txt" in cliente.notas[0]
        assert [p.ruta for p in s.peticiones] == [
            "/robots.txt",
            "/datos.csv",
            "/privado/x.csv",
            "/privado/x.csv",
        ]
        assert all(p.encabezados["user-agent"] == AGENTE for p in s.peticiones)


def test_robots_ausente_o_con_falla_del_servidor_no_detiene() -> None:
    with servidor_local(robots=None) as s:
        s.agregar({"/a.csv": Ruta(b"x")})
        cliente = _cliente()
        assert cliente.obtener(s.url("/a.csv")).codigo == 200
        assert cliente.notas == []
    with servidor_local(robots=None) as s:
        s.agregar({"/robots.txt": Ruta(b"error", 503), "/a.csv": Ruta(b"x")})
        cliente = _cliente()
        assert cliente.obtener(s.url("/a.csv")).codigo == 200
        assert "503" in cliente.notas[0]


def test_robots_que_redirige_no_hace_un_ciclo() -> None:
    with servidor_local(robots=None) as s:
        s.agregar(
            {
                "/robots.txt": Ruta(b"", 302, {"Location": "/inicio"}),
                "/inicio": Ruta(b"<html>portada</html>", 200, {"Content-Type": "text/html"}),
                "/a.csv": Ruta(b"x"),
            }
        )
        cliente = _cliente()
        assert cliente.obtener(s.url("/a.csv")).codigo == 200
        assert [p.ruta for p in s.peticiones] == ["/robots.txt", "/inicio", "/a.csv"]


def test_dominio_bloqueado_no_se_consulta_ni_tras_una_redireccion() -> None:
    with servidor_local() as s:
        with pytest.raises(RevisionEnPausa, match=r"127\.0\.0\.1"):
            _cliente(bloqueados=["127.0.0.1"]).obtener(s.url("/a.csv"))
        assert s.peticiones == []
        destino = s.url("/b.csv").replace("127.0.0.1", "localhost")
        s.agregar({"/redirige": Ruta(b"", 302, {"Location": destino}), "/b.csv": Ruta(b"x")})
        with pytest.raises(RevisionEnPausa, match="localhost"):
            _cliente(bloqueados=["localhost"]).obtener(s.url("/redirige"))
        assert [p.ruta for p in s.pedidas()] == ["/redirige"]


def test_solo_https_fuera_del_equipo_de_pruebas() -> None:
    with pytest.raises(RevisionEnPausa, match="HTTPS"):
        _cliente(permitir_local=False).obtener("http://127.0.0.1:9/a.csv")


def test_errores_http_regresan_con_codigo() -> None:
    with servidor_local() as s:
        s.agregar({"/falla": Ruta(b"error", 500)})
        respuesta = _cliente().obtener(s.url("/falla"), destino=None)
        assert respuesta.codigo == 500 and respuesta.cuerpo == b"error"


def test_descarga_a_disco_y_limite_de_tamano(tmp_path: Path) -> None:
    with servidor_local() as s:
        s.agregar({"/grande.bin": Ruta(b"x" * 4096)})
        destino = tmp_path / "grande.bin"
        respuesta = _cliente().obtener(s.url("/grande.bin"), destino=destino)
        assert respuesta.ruta == destino and destino.read_bytes() == b"x" * 4096
        otro = tmp_path / "otro.bin"
        with pytest.raises(ErrorRevision, match="tamaño máximo"):
            _cliente(max_bytes=1024).obtener(s.url("/grande.bin"), destino=otro)
        assert not otro.exists()


def test_servidor_lento_se_abandona_sin_reanudar(tmp_path: Path) -> None:
    with servidor_local() as s:
        s.agregar({"/lento.csv": Ruta(b"0123456789", lento=True)})
        destino = tmp_path / "lento.csv"
        with pytest.raises(ErrorRevision, match="lento"):
            _cliente(tiempo_total_s=0.5).obtener(s.url("/lento.csv"), destino=destino)
        assert not destino.exists()
        assert all("range" not in p.encabezados for p in s.peticiones)


def test_descarga_cortada_se_descarta(tmp_path: Path) -> None:
    with servidor_local() as s:
        s.agregar({"/cortado.csv": Ruta(b"a,b\n1,2\n", cortado=True)})
        destino = tmp_path / "cortado.csv"
        with pytest.raises(ErrorRevision, match="cortó"):
            _cliente().obtener(s.url("/cortado.csv"), destino=destino)
        assert not destino.exists()


def test_espera_entre_peticiones_al_mismo_sitio() -> None:
    esperas: list[float] = []
    with servidor_local() as s:
        s.agregar({"/a": Ruta(b"1"), "/b": Ruta(b"2")})
        cliente = _cliente(espera_minima_s=7.0, dormir=esperas.append, reloj=lambda: 100.0)
        cliente.obtener(s.url("/a"))
        cliente.obtener(s.url("/b"))
    # robots.txt, /a y /b: tres peticiones al mismo sitio con el reloj detenido = dos esperas completas.
    assert esperas == [7.0, 7.0]
    assert cliente.peticiones == 3


def test_el_secreto_no_sale_en_los_errores() -> None:
    cliente = _cliente(secretos=["TOKEN-SECRETO"])
    with pytest.raises(ErrorRevision) as error:
        cliente.obtener("http://127.0.0.1:9/api/TOKEN-SECRETO?type=json")
    assert "TOKEN-SECRETO" not in str(error.value)
    with servidor_local() as s:
        s.agregar({"/api/TOKEN-SECRETO": Ruta(b"{}")})
        respuesta = cliente.obtener(s.url("/api/TOKEN-SECRETO"))
        assert "TOKEN-SECRETO" not in respuesta.url
