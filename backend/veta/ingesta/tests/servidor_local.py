"""Servidor HTTP local para probar los revisores sin salir a la red (E6).

Sirve rutas fijas (`/ruta?consulta` exacta) con su código, encabezados y cuerpo, respeta `If-None-Match`
(304), y puede comportarse mal a propósito: **lento** (manda poco a poco y nunca termina a tiempo) o
**cortado** (anuncia más bytes de los que manda y cierra). No reanuda nada. Guarda cada petición recibida
(ruta y encabezados) para comprobar el agente, los campos pedidos y que no se consultó lo prohibido.
"""

import json
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

GRABADAS = Path(__file__).parent / "grabadas"


@dataclass
class Ruta:
    cuerpo: bytes = b""
    codigo: int = 200
    encabezados: dict[str, str] = field(default_factory=dict)
    lento: bool = False  # un byte cada 0.2 s
    cortado: bool = False  # Content-Length mayor que lo enviado y cierra


def grabada(nombre: str, extension: str) -> Ruta:
    """Ruta con el cuerpo y los encabezados de una respuesta grabada (`tests/grabadas`)."""
    meta = json.loads((GRABADAS / f"{nombre}.meta.json").read_text(encoding="utf-8"))
    encabezados = {k: v for k, v in meta["encabezados"].items() if k != "content-length"}
    return Ruta((GRABADAS / f"{nombre}.{extension}").read_bytes(), int(meta["codigo"]), encabezados)


@dataclass
class Peticion:
    ruta: str
    encabezados: dict[str, str]
    cuerpo: bytes = b""


class ServidorLocal:
    def __init__(self) -> None:
        self.rutas: dict[str, Ruta | Callable[[Peticion], Ruta]] = {}
        self.peticiones: list[Peticion] = []
        servidor = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:  # sin ruido en las pruebas
                return

            def do_GET(self) -> None:
                try:
                    self._responder()
                except (BrokenPipeError, ConnectionResetError):
                    return  # el cliente abandonó a propósito (lento o cortado)

            def do_POST(self) -> None:
                self.do_GET()

            def _responder(self) -> None:
                largo_peticion = int(self.headers.get("Content-Length") or 0)
                cuerpo_peticion = self.rfile.read(largo_peticion) if largo_peticion else b""
                peticion = Peticion(
                    self.path, {k.lower(): v for k, v in self.headers.items()}, cuerpo_peticion
                )
                servidor.peticiones.append(peticion)
                destino = servidor.rutas.get(self.path)
                ruta = destino(peticion) if callable(destino) else destino
                if ruta is None:
                    ruta = Ruta(b"no existe", 404)
                etag = next((v for k, v in ruta.encabezados.items() if k.lower() == "etag"), None)
                if etag and peticion.encabezados.get("if-none-match") == etag:
                    self.send_response(304)
                    self.send_header("ETag", etag)
                    self.end_headers()
                    return
                self.send_response(ruta.codigo)
                for nombre, valor in ruta.encabezados.items():
                    self.send_header(nombre, valor)
                largo = len(ruta.cuerpo) + (1000 if ruta.cortado else 0)
                self.send_header("Content-Length", str(largo))
                self.end_headers()
                if ruta.lento:
                    for byte in ruta.cuerpo:
                        self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                        time.sleep(0.2)
                    return
                self.wfile.write(ruta.cuerpo)
                if ruta.cortado:
                    self.wfile.flush()
                    self.close_connection = True

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self._http.daemon_threads = True
        self.base = f"http://127.0.0.1:{self._http.server_address[1]}"

    def url(self, ruta: str) -> str:
        return self.base + ruta

    def agregar(self, rutas: Mapping[str, Ruta | Callable[[Peticion], Ruta]]) -> None:
        self.rutas.update(rutas)

    def pedidas(self, prefijo: str = "/") -> list[Peticion]:
        return [p for p in self.peticiones if p.ruta.startswith(prefijo) and p.ruta != "/robots.txt"]

    def iniciar(self) -> None:
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def detener(self) -> None:
        self._http.shutdown()
        self._http.server_close()


@contextmanager
def servidor_local(robots: str | None = "User-agent: *\nDisallow:\n") -> Iterator[ServidorLocal]:
    """Servidor en un puerto libre; `robots=None` = sin robots.txt (404)."""
    servidor = ServidorLocal()
    if robots is not None:
        servidor.agregar({"/robots.txt": Ruta(robots.encode(), 200, {"Content-Type": "text/plain"})})
    servidor.iniciar()
    try:
        yield servidor
    finally:
        servidor.detener()
