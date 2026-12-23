"""Cliente HTTP común de los revisores (E6, RT-06, R1, R9): la única salida de VETA a la red.

Cada petición pasa por las mismas reglas, también la de cada redirección:

- Solo HTTPS, con verificación de certificados **siempre activa** (`ssl.create_default_context`, que exige
  certificado y nombre). El paquete de certificados intermedios completa la cadena de los servidores que no
  la envían (SHCP, CNBV, SEP); no sustituye ni relaja la verificación.
- Ningún dominio bloqueado (IEEZ, DERFE): se detiene antes de abrir la conexión.
- `robots.txt` de cada sitio, leído una vez por cliente, **solo como aviso** (decisión del usuario, 6 nov):
  si prohíbe la ruta, falla o no responde, la petición sigue y queda una nota en la revisión. Su
  `Crawl-delay` sí se respeta.
- Agente identificable y pocas peticiones: una espera mínima entre peticiones al mismo sitio, o la que pida
  su `robots.txt` (`Crawl-delay`) si es mayor.
- Límites: tiempo por lectura, tiempo total y tamaño máximo. Un servidor lento o una descarga cortada se
  abandonan sin reanudar (se borra lo parcial y se reintenta completo más tarde).
- Los secretos que viajan en la URL (INEGI) no salen en errores ni en la URL que se devuelve.
"""

import http.client
import json
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any
from urllib.parse import urlsplit

from veta.ingesta.dominio.red import (
    Robots,
    a_uri,
    dominio_bloqueado,
    esquema_permitido,
    host_de,
    interpretar_robots,
    ocultar_secretos,
    retraso_robots,
    robots_permite,
    url_robots,
)
from veta.ingesta.puertos.revision import ErrorRevision, RevisionEnPausa

TROZO = 64 * 1024
MAX_EN_MEMORIA = 32 * 1024 * 1024
MAX_ROBOTS = 512 * 1024
AVISO_PAUSA = "acceso_no_permitido"


def contexto_tls(intermedios: Path | None = None) -> ssl.SSLContext:
    """Verificación completa (certificado y nombre) más los intermedios que algunos servidores no envían."""
    contexto = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    if intermedios is not None:
        contexto.load_verify_locations(cafile=str(intermedios))
    if contexto.verify_mode != ssl.CERT_REQUIRED or not contexto.check_hostname:  # pragma: no cover
        raise RuntimeError("La verificación de certificados no puede desactivarse (RT-06)")
    return contexto


@dataclass(frozen=True)
class Respuesta:
    url: str  # la final, tras redirecciones, ya sin secretos
    codigo: int
    encabezados: Mapping[str, str] = field(default_factory=dict)  # nombres en minúsculas
    cuerpo: bytes | None = None  # cuando no se pidió destino
    ruta: Path | None = None  # cuando se pidió destino

    def encabezado(self, nombre: str) -> str | None:
        return self.encabezados.get(nombre.lower())

    def json(self) -> Any:
        try:
            return json.loads((self.cuerpo or b"").decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as error:
            raise ErrorRevision(f"{self.url}: la respuesta no es JSON válido", self.codigo) from error


class _Redireccion(urllib.request.HTTPRedirectHandler):
    """Cada redirección pasa por las mismas reglas que la primera petición."""

    def __init__(self, cliente: "ClienteHttp") -> None:
        super().__init__()
        self._cliente = cliente

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        self._cliente.exigir_permiso(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ClienteHttp:
    def __init__(
        self,
        *,
        agente: str,
        bloqueados: Collection[str] = (),
        espera_minima_s: float = 5.0,
        tiempo_espera_s: float = 60.0,
        tiempo_total_s: float = 900.0,
        max_bytes: int = 500 * 1024 * 1024,
        intermedios: Path | None = None,
        permitir_local: bool = False,
        secretos: Iterable[str] = (),
        dormir: Callable[[float], None] = time.sleep,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        if not agente.strip():
            raise ValueError("El agente (User-Agent) no puede ir vacío: VETA siempre se identifica")
        self.agente = agente
        self.bloqueados = tuple(bloqueados)
        self.espera_minima_s = espera_minima_s
        self.tiempo_espera_s = tiempo_espera_s
        self.tiempo_total_s = tiempo_total_s
        self.max_bytes = max_bytes
        self.permitir_local = permitir_local
        self.contexto = contexto_tls(intermedios)
        self._secretos = tuple(s for s in secretos if s)
        self._dormir = dormir
        self._reloj = reloj
        self._ultima: dict[str, float] = {}
        self._retraso: dict[str, float] = {}  # Crawl-delay de robots.txt, por sitio
        self._robots: dict[str, Robots] = {}
        self._leyendo_robots = False
        self.notas: list[str] = []  # avisos de robots.txt; el revisor los deja en la revisión
        self.peticiones = 0
        self._abridor = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self.contexto), _Redireccion(self)
        )

    # --------------------------------------------------------------------------------- reglas
    def ocultar(self, texto: str) -> str:
        return ocultar_secretos(texto, self._secretos)

    def _validar(self, url: str) -> None:
        if not esquema_permitido(url, permitir_local=self.permitir_local):
            raise RevisionEnPausa(f"solo se consulta por HTTPS: {self.ocultar(url)}", AVISO_PAUSA)
        bloqueado = dominio_bloqueado(url, self.bloqueados)
        if bloqueado:
            raise RevisionEnPausa(
                f"{bloqueado} está en la lista de dominios que nunca se consultan solos", AVISO_PAUSA
            )

    def _robots_de(self, url: str) -> Robots:
        origen = url_robots(url)
        if origen not in self._robots:
            # Mientras se lee robots.txt, sus redirecciones solo pasan por esquema y dominios bloqueados: si
            # también pidieran robots.txt, un sitio que lo redirige haría un ciclo de peticiones.
            self._leyendo_robots = True
            try:
                respuesta: Respuesta | None = self._pedir(origen, {}, None, MAX_ROBOTS)
            except ErrorRevision:
                respuesta = None
            finally:
                self._leyendo_robots = False
            codigo = respuesta.codigo if respuesta else None
            texto = (respuesta.cuerpo or b"").decode("utf-8", errors="replace") if respuesta else None
            robots = interpretar_robots(codigo, texto)
            if robots.todo_prohibido:
                self._anotar(
                    f"robots.txt de {host_de(url)} sin respuesta válida ({codigo or 'sin conexión'})"
                )
            self._robots[origen] = robots
            retraso = retraso_robots(robots, self.agente)
            if retraso is not None:
                self._retraso[host_de(url)] = retraso
        return self._robots[origen]

    def _anotar(self, nota: str) -> None:
        if nota not in self.notas:
            self.notas.append(nota)

    def exigir_permiso(self, url: str) -> None:
        """Esquema y dominios bloqueados (lanzan RevisionEnPausa); robots.txt solo deja una nota."""
        self._validar(url)
        if self._leyendo_robots or urlsplit(url).path == "/robots.txt":
            return
        robots = self._robots_de(url)
        if not robots.todo_prohibido and not robots_permite(robots, self.agente, url):
            self._anotar(f"robots.txt de {host_de(url)} no lo permite; se consultó igual (aviso)")

    def _espaciar(self, host: str) -> None:
        anterior = self._ultima.get(host)
        if anterior is not None:
            espera = max(self.espera_minima_s, self._retraso.get(host, 0.0))
            faltan = espera - (self._reloj() - anterior)
            if faltan > 0:
                self._dormir(faltan)
        self._ultima[host] = self._reloj()

    # --------------------------------------------------------------------------------- petición
    def _leer(
        self, flujo: Any, salida: IO[bytes] | None, limite: int, url: str, inicio: float, esperado: int | None
    ) -> bytes:
        partes: list[bytes] = []
        total = 0
        # read1: lo que haya llegado, sin esperar a llenar el trozo (así se mide bien un servidor lento).
        leer = getattr(flujo, "read1", flujo.read)
        while True:
            if self._reloj() - inicio > self.tiempo_total_s:
                raise ErrorRevision(f"{url}: el servidor es demasiado lento; se abandona sin reanudar")
            try:
                trozo = leer(TROZO)
            except (http.client.IncompleteRead, TimeoutError, OSError) as error:
                raise ErrorRevision(
                    f"{url}: la descarga se cortó ({type(error).__name__}); se repetirá completa"
                ) from error
            if not trozo:
                if esperado is not None and total < esperado:  # read1 no avisa si el servidor cerró antes
                    raise ErrorRevision(
                        f"{url}: la descarga se cortó ({total} de {esperado} bytes); se repetirá completa"
                    )
                return b"".join(partes)
            total += len(trozo)
            if total > limite:
                raise ErrorRevision(f"{url}: supera el tamaño máximo de {limite // (1024 * 1024)} MB")
            if salida is not None:
                salida.write(trozo)
            else:
                partes.append(trozo)

    def _pedir(
        self,
        url: str,
        encabezados: Mapping[str, str],
        destino: Path | None,
        limite: int,
        datos: bytes | None = None,
    ) -> Respuesta:
        self._validar(url)
        visible = self.ocultar(url)
        self._espaciar(host_de(url))
        # Esquema ya validado arriba (solo https, o http local en pruebas): nunca file: ni otros.
        peticion = urllib.request.Request(  # noqa: S310
            url,
            data=datos,
            headers={**encabezados, "User-Agent": self.agente},
            method="POST" if datos is not None else "GET",
        )
        inicio = self._reloj()
        self.peticiones += 1
        try:
            flujo: Any = self._abridor.open(peticion, timeout=self.tiempo_espera_s)
        except urllib.error.HTTPError as error:
            flujo = error  # 304, 4xx y 5xx también traen código, encabezados y cuerpo
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
            motivo = getattr(error, "reason", error)
            if isinstance(motivo, ssl.SSLCertVerificationError):
                raise ErrorRevision(f"{visible}: certificado no válido ({motivo.verify_message})") from error
            raise ErrorRevision(self.ocultar(f"{visible}: sin respuesta ({motivo})")) from error
        with flujo:
            codigo = int(getattr(flujo, "status", None) or flujo.code)
            nombres = {k.lower(): v for k, v in flujo.headers.items()}
            final = self.ocultar(flujo.geturl() or url)
            exito = 200 <= codigo < 300
            largo = nombres.get("content-length", "")
            esperado = int(largo) if largo.isdigit() and "content-encoding" not in nombres else None
            if destino is not None and exito:
                try:
                    with destino.open("wb") as salida:
                        self._leer(flujo, salida, limite, visible, inicio, esperado)
                except BaseException:
                    destino.unlink(missing_ok=True)
                    raise
                return Respuesta(final, codigo, nombres, ruta=destino)
            cuerpo = self._leer(
                flujo, None, limite if exito else MAX_ROBOTS, visible, inicio, esperado if exito else None
            )
        return Respuesta(final, codigo, nombres, cuerpo=cuerpo)

    def permitido_por_robots(self, url: str) -> bool:
        """Lo que dice el robots.txt del sitio para esta URL (solo informa; E10 lo guarda en el documento)."""
        url = a_uri(url)
        self._validar(url)
        return robots_permite(self._robots_de(url), self.agente, url)

    def enviar(self, url: str, datos: bytes, *, encabezados: Mapping[str, str] | None = None) -> Respuesta:
        """POST con las mismas reglas que `obtener` (E10: resolver los enlaces de Google News)."""
        url = a_uri(url)
        self.exigir_permiso(url)
        return self._pedir(url, encabezados or {}, None, MAX_EN_MEMORIA, datos)

    def obtener(
        self,
        url: str,
        *,
        encabezados: Mapping[str, str] | None = None,
        destino: Path | None = None,
    ) -> Respuesta:
        """GET con todas las reglas. Con `destino`, un 2xx se escribe ahí en trozos; si no, va en memoria."""
        url = a_uri(url)
        self.exigir_permiso(url)
        limite = self.max_bytes if destino is not None else min(self.max_bytes, MAX_EN_MEMORIA)
        return self._pedir(url, encabezados or {}, destino, limite)
