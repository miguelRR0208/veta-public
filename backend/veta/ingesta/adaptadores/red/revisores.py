"""Revisores de M-01, M-02 y M-04 (E6, RF-G-11, IC-01 a IC-04): preguntan a la fuente si cambió y, si
cambió, bajan el archivo a una carpeta temporal. El registrador lo lleva a bronce con su ficha.

- **M-01** URL fija: petición condicional (`If-None-Match`, `If-Modified-Since`). Un 304 o la misma huella
  no bajan nada.
- **M-02** API:
  - Banxico: el dato oportuno de cada serie dice si hay periodo nuevo; solo entonces se pide la serie
    histórica. El token va en el encabezado `Bmx-Token`, nunca en la URL. Si se pasa el límite de consultas,
    se espera lo que diga Banxico sin gastar los reintentos.
  - INEGI: el dato más reciente de cada indicador trae `LASTUPDATE`; si cambió, se pide la serie completa.
    El token va en la ruta de la URL: se oculta en todo lo que se guarda.
  - DENUE (E7, Sesión 3): una sola llamada a `Cuantificar` con las áreas, las actividades y
    el estrato del conjunto. La respuesta son solo conteos (`AE`, `AG`, `Total`), sin ningún
    registro ni dato personal. Cuantificar no trae fecha con qué comparar: se descarga siempre
    y bronce descarta lo repetido por su huella. El token va como último segmento de la ruta:
    se oculta en todo lo que se guarda. El sobre guarda la respuesta tal como llegó.
  - DataStore (datos.gob.mx): `resource_show` da la fecha de modificación del recurso; si cambió, se pide por
    páginas **solo con los campos permitidos** (R4, RT-13) y con los filtros del conjunto.
  - Lo que baja M-02 se guarda tal como llegó, dentro de un sobre `veta-api-1`.
- **M-03** catálogo CKAN con descarga asistida (sesión 3): `package_show` da la fecha de cambio de los
  recursos que cuentan; si cambió, **no se baja nada**: se abre una descarga asistida con su aviso y el
  operador deja el archivo en la carpeta de entrada (P-17: un clic por archivo).
- **M-04** página con adjuntos: se lee la página, se elige el enlace que cumple el patrón y se baja como
  M-01.
- **M-05** PDF (sesión 3): un PDF fijo (como M-01) o publicado en una página (como M-04). Sus tablas se
  extraen después y esperan revisión humana (R7).

Una configuración incompleta, un dominio bloqueado o una respuesta 401/403 dejan el conjunto en pausa con un
aviso: no se insiste ni se evade un bloqueo. `robots.txt` solo deja una nota en la revisión.
"""

import json
import re
import shutil
import tempfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlencode, urlsplit

from django.conf import settings

from veta.ingesta.dominio import configuracion as cfg
from veta.ingesta.dominio.configuracion import bloqueo_de_configuracion, validar_configuracion
from veta.ingesta.dominio.planificacion import Huella, detectar_cambio
from veta.ingesta.dominio.respuestas import (
    corte_de_periodo,
    elegir_enlace,
    enlaces,
    fecha_banxico,
    fecha_http,
    fecha_lastupdate,
    registros,
    sobre,
)
from veta.ingesta.puertos.revision import (
    ArchivoObtenido,
    ConfigConjunto,
    ErrorRevision,
    ResultadoRevisor,
    RevisionEnPausa,
)

from .cliente import ClienteHttp, Respuesta

PREFIJO_TEMPORAL = "veta-revision-"
FabricaCliente = Callable[[ConfigConjunto, str | None], ClienteHttp]
_NOMBRE_SEGURO = re.compile(r"[^\w.\-]+")


def dominios_bloqueados() -> tuple[str, ...]:
    from ..orm.bronce import DominioBloqueado

    return tuple(DominioBloqueado.objects.filter(activo=True).values_list("dominio", flat=True))


def cliente_para(conjunto: ConfigConjunto, secreto: str | None) -> ClienteHttp:
    """Cliente con los valores del sistema, ajustados por la configuración del conjunto."""
    config = conjunto.configuracion
    return ClienteHttp(
        agente=settings.VETA_RED_AGENTE,
        bloqueados=dominios_bloqueados(),
        espera_minima_s=float(config.get("espera_entre_peticiones_s", settings.VETA_RED_ESPERA_S)),
        tiempo_espera_s=float(config.get("tiempo_espera_s", settings.VETA_RED_TIEMPO_ESPERA_S)),
        tiempo_total_s=float(settings.VETA_RED_TIEMPO_TOTAL_S),
        max_bytes=int(config.get("max_mb", settings.VETA_RED_MAX_MB)) * 1024 * 1024,
        intermedios=Path(settings.VETA_RED_INTERMEDIOS),
        permitir_local=bool(settings.VETA_RED_PERMITIR_LOCAL),
        secretos=(secreto,) if secreto else (),
    )


def cliente_general(espera_minima_s: float | None = None) -> ClienteHttp:
    """Cliente con los valores del sistema para otros módulos (E10: prensa y registros oficiales)."""
    return ClienteHttp(
        agente=settings.VETA_RED_AGENTE,
        bloqueados=dominios_bloqueados(),
        espera_minima_s=settings.VETA_RED_ESPERA_S if espera_minima_s is None else espera_minima_s,
        tiempo_espera_s=float(settings.VETA_RED_TIEMPO_ESPERA_S),
        tiempo_total_s=float(settings.VETA_RED_TIEMPO_TOTAL_S),
        max_bytes=int(settings.VETA_RED_MAX_MB) * 1024 * 1024,
        intermedios=Path(settings.VETA_RED_INTERMEDIOS),
        permitir_local=bool(settings.VETA_RED_PERMITIR_LOCAL),
    )


@contextmanager
def carpeta_temporal() -> Iterator[Path]:
    """Carpeta para lo que se baja; se borra si algo falla. Si todo sale bien, la borra el registrador."""
    carpeta = Path(tempfile.mkdtemp(prefix=PREFIJO_TEMPORAL))
    try:
        yield carpeta
    except BaseException:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise


def borrar_temporal(ruta: Path) -> None:
    carpeta = ruta.parent
    if carpeta.name.startswith(PREFIJO_TEMPORAL):
        shutil.rmtree(carpeta, ignore_errors=True)


def nombre_de_archivo(url: str, respaldo: str) -> str:
    nombre = _NOMBRE_SEGURO.sub("_", unquote(Path(urlsplit(url).path).name)).strip("._")
    return nombre if "." in nombre else respaldo


def exigir_exito(respuesta: Respuesta) -> None:
    """2xx sigue; 401 y 403, pausa (no se insiste); lo demás, reintento."""
    codigo = respuesta.codigo
    if 200 <= codigo < 300:
        return
    if codigo == 401:
        raise RevisionEnPausa(f"la fuente rechazó la credencial (401) en {respuesta.url}")
    if codigo == 403:
        raise RevisionEnPausa(
            f"la fuente negó el acceso (403) en {respuesta.url}; no se evade el bloqueo",
            "acceso_no_permitido",
        )
    espera = respuesta.encabezado("retry-after")
    if codigo == 429 and espera and espera.isdigit():
        raise ErrorRevision(
            f"{respuesta.url}: la fuente pide esperar {espera} s (429)",
            codigo,
            espera=timedelta(seconds=int(espera)),
            cuenta_intento=False,
        )
    raise ErrorRevision(f"{respuesta.url}: respondió {codigo}", codigo)


class _Revisor:
    mecanismo = ""

    def __init__(self, fabrica: FabricaCliente = cliente_para) -> None:
        self._fabrica = fabrica

    def revisar(self, conjunto: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
        cliente = self._preparar(conjunto, secreto)
        resultado = self._revisar(cliente, conjunto, secreto)
        return replace(resultado, notas=tuple(cliente.notas)) if cliente.notas else resultado

    def _revisar(
        self, cliente: ClienteHttp, conjunto: ConfigConjunto, secreto: str | None
    ) -> ResultadoRevisor:
        raise NotImplementedError

    def _preparar(self, c: ConfigConjunto, secreto: str | None) -> ClienteHttp:
        cliente = self._fabrica(c, secreto)
        bloqueado = bloqueo_de_configuracion(c.configuracion, cliente.bloqueados)
        if bloqueado:
            raise RevisionEnPausa(
                f"{bloqueado} está en la lista de dominios que nunca se consultan solos",
                "acceso_no_permitido",
            )
        errores = validar_configuracion(
            c.mecanismo,
            c.configuracion,
            campos_permitidos=c.campos_permitidos,
            secreto_token=c.secreto_token,
            bloqueados=cliente.bloqueados,
            permitir_local=cliente.permitir_local,
        )
        if errores:
            raise RevisionEnPausa("configuración incompleta: " + "; ".join(errores))
        return cliente


def _condicionales(anterior: Huella | None) -> dict[str, str]:
    encabezados: dict[str, str] = {}
    if anterior and anterior.etag:
        encabezados["If-None-Match"] = anterior.etag
    if anterior and anterior.last_modified:
        encabezados["If-Modified-Since"] = format_datetime(
            anterior.last_modified.astimezone(UTC), usegmt=True
        )
    return encabezados


def descargar_condicional(
    cliente: ClienteHttp, c: ConfigConjunto, url: str, respaldo: str
) -> ResultadoRevisor:
    """GET condicional de un archivo (M-01 y el adjunto de M-04)."""
    anterior = c.ultima_huella
    with carpeta_temporal() as carpeta:
        destino = carpeta / nombre_de_archivo(url, respaldo)
        respuesta = cliente.obtener(url, encabezados=_condicionales(anterior), destino=destino)
        if respuesta.codigo == 304:
            shutil.rmtree(carpeta, ignore_errors=True)
            criterio = "etag" if anterior and anterior.etag else "last_modified"
            return ResultadoRevisor(anterior or Huella(), codigo_http=304, criterio=criterio)
        exigir_exito(respuesta)
        huella = Huella(
            etag=respuesta.encabezado("etag"), last_modified=fecha_http(respuesta.encabezado("last-modified"))
        )
        cambio = detectar_cambio(anterior, huella)
        if not cambio.hay_cambio:
            shutil.rmtree(carpeta, ignore_errors=True)
            return ResultadoRevisor(huella, codigo_http=respuesta.codigo, criterio=cambio.criterio)
        archivo = ArchivoObtenido(
            ruta=destino,
            nombre_original=destino.name,
            url_origen=respuesta.url,
            fecha_publicacion=huella.last_modified.date() if huella.last_modified else None,
        )
        return ResultadoRevisor(
            huella, archivo=archivo, codigo_http=respuesta.codigo, criterio=cambio.criterio
        )


class RevisorUrlFija(_Revisor):
    mecanismo = "M-01"

    def _revisar(
        self, cliente: ClienteHttp, conjunto: ConfigConjunto, secreto: str | None
    ) -> ResultadoRevisor:
        return descargar_condicional(
            cliente, conjunto, str(conjunto.configuracion["url"]), f"conjunto_{conjunto.id}.dat"
        )


class RevisorPaginaAdjuntos(_Revisor):
    mecanismo = "M-04"

    def _revisar(
        self, cliente: ClienteHttp, conjunto: ConfigConjunto, secreto: str | None
    ) -> ResultadoRevisor:
        return descargar_adjunto(cliente, conjunto, f"conjunto_{conjunto.id}.dat")


def descargar_adjunto(cliente: ClienteHttp, conjunto: ConfigConjunto, respaldo: str) -> ResultadoRevisor:
    """Lee la página, elige el adjunto que cumple el patrón y lo baja con GET condicional (M-04, M-05)."""
    config = conjunto.configuracion
    pagina = cliente.obtener(str(config["pagina"]))
    exigir_exito(pagina)
    html = (pagina.cuerpo or b"").decode("utf-8", errors="replace")
    enlace = elegir_enlace(
        enlaces(html, pagina.url), str(config["patron_enlace"]), str(config.get("elegir", "mayor"))
    )
    if enlace is None:
        raise ErrorRevision(
            f"{pagina.url}: ningún enlace cumple el patrón configurado (¿cambió la página?)",
            pagina.codigo,
        )
    return descargar_condicional(cliente, conjunto, enlace, respaldo)


# --------------------------------------------------------------------------------------------- M-02
def _lotes(valores: Sequence[str], tamano: int) -> list[list[str]]:
    return [list(valores[i : i + tamano]) for i in range(0, len(valores), tamano)]


def _guardar_sobre(carpeta: Path, nombre: str, contenido: dict[str, Any]) -> Path:
    destino = carpeta / nombre
    destino.write_text(json.dumps(contenido, ensure_ascii=False), encoding="utf-8")
    return destino


def _resultado_api(
    c: ConfigConjunto,
    huella: Huella,
    criterio: str,
    contenido: dict[str, Any],
    url_origen: str,
    fecha_corte: date | None,
) -> ResultadoRevisor:
    with carpeta_temporal() as carpeta:
        ruta = _guardar_sobre(carpeta, f"{contenido['api']}_conjunto_{c.id}.json", contenido)
    archivo = ArchivoObtenido(ruta, ruta.name, url_origen=url_origen, fecha_corte=fecha_corte)
    return ResultadoRevisor(huella, archivo=archivo, codigo_http=200, criterio=criterio)


def _limite_banxico(respuesta: Respuesta) -> None:
    """Banxico responde 400 con `secondsToReset` si se pasó del límite: se espera eso, sin gastar intentos."""
    if respuesta.codigo != 400:
        return
    segundos = respuesta.encabezado("bmx-secondstoreset")
    if segundos is None:
        try:
            segundos = str(json.loads(respuesta.cuerpo or b"{}")["error"]["secondsToReset"])
        except (ValueError, KeyError, TypeError):
            return
    if segundos.isdigit():
        raise ErrorRevision(
            "Banxico: límite de consultas superado; se reintenta cuando se desbloquee el token",
            400,
            espera=timedelta(seconds=int(segundos) + 5),
            cuenta_intento=False,
        )


def _revisar_banxico(cliente: ClienteHttp, c: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
    config = c.configuracion
    base = str(config.get("base", cfg.BASE_BANXICO)).rstrip("/") + "/"
    encabezados = {"Bmx-Token": secreto or "", "Accept": "application/json"}
    lotes = _lotes(list(config["series"]), int(config.get("series_por_peticion", cfg.SERIES_POR_PETICION)))

    def pedir(url: str) -> Any:
        respuesta = cliente.obtener(url, encabezados=encabezados)
        _limite_banxico(respuesta)
        exigir_exito(respuesta)
        return respuesta.json()

    ultimo: date | None = None
    for lote in lotes:
        datos = pedir(f"{base}series/{','.join(lote)}/datos/oportuno")
        fechas = [fecha_banxico(d.get("fecha")) for d in registros(datos, "bmx.series.datos")]
        ultimo = max([f for f in fechas if f] + ([ultimo] if ultimo else []), default=None)
    if ultimo is None:
        raise ErrorRevision("Banxico: el dato oportuno no trae ninguna fecha (¿cambió la respuesta?)")
    huella = Huella(ultimo_dato=ultimo)
    cambio = detectar_cambio(c.ultima_huella, huella)
    if not cambio.hay_cambio:
        return ResultadoRevisor(huella, codigo_http=200, criterio=cambio.criterio)
    tramo = ""
    if config.get("fecha_inicio"):
        tramo = f"/{config['fecha_inicio']}/{date.today().isoformat()}"
    consultas = []
    for lote in lotes:
        url = f"{base}series/{','.join(lote)}/datos{tramo}"
        consultas.append((cliente.ocultar(url), pedir(url)))
    contenido = sobre(cfg.API_BANXICO, consultas, ["bmx.series", "bmx.series.datos"])
    return _resultado_api(c, huella, cambio.criterio, contenido, f"{base}series", ultimo)


def _revisar_inegi(cliente: ClienteHttp, c: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
    config = c.configuracion
    base = str(config.get("base", cfg.BASE_INEGI)).rstrip("/") + "/"
    idioma, area, fuente = str(config.get("idioma", "es")), str(config["area"]), str(config["fuente"])

    def url(indicador: str, reciente: bool) -> str:
        return (
            f"{base}INDICATOR/{indicador}/{idioma}/{area}/{'true' if reciente else 'false'}/{fuente}/2.0/"
            f"{secreto}?type=json"
        )

    def pedir(direccion: str) -> Any:
        respuesta = cliente.obtener(direccion, encabezados={"Accept": "application/json"})
        exigir_exito(respuesta)
        return respuesta.json()

    actualizado: datetime | None = None
    ultimo: date | None = None
    for indicador in config["indicadores"]:
        datos = pedir(url(str(indicador), True))
        for serie in registros(datos, "Series"):
            fecha = fecha_lastupdate(serie.get("LASTUPDATE"))
            if fecha and (actualizado is None or fecha > actualizado):
                actualizado = fecha
        for obs in registros(datos, "Series.OBSERVATIONS"):
            corte = corte_de_periodo(obs.get("TIME_PERIOD"))
            if corte and (ultimo is None or corte > ultimo):
                ultimo = corte
    if actualizado is None and ultimo is None:
        raise ErrorRevision("INEGI: la respuesta no trae LASTUPDATE ni periodos (¿cambió la respuesta?)")
    huella = Huella(metadata_modified=actualizado, ultimo_dato=ultimo)
    cambio = detectar_cambio(c.ultima_huella, huella)
    if not cambio.hay_cambio:
        return ResultadoRevisor(huella, codigo_http=200, criterio=cambio.criterio)
    consultas = []
    for indicador in config["indicadores"]:
        direccion = url(str(indicador), False)
        consultas.append((cliente.ocultar(direccion), pedir(direccion)))
    contenido = sobre(cfg.API_INEGI, consultas, ["Series", "Series.OBSERVATIONS"])
    return _resultado_api(c, huella, cambio.criterio, contenido, f"{base}INDICATOR", ultimo)


def _fecha_ckan(texto: object) -> datetime | None:
    if not isinstance(texto, str) or not texto:
        return None
    try:
        fecha = datetime.fromisoformat(texto)
    except ValueError:
        return None
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)  # CKAN da UTC sin zona


def _revisar_denue(cliente: ClienteHttp, c: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
    """El DENUE por API (E7, Sesión 3, Q6, R4): una sola llamada a `Cuantificar` con las áreas,
    las actividades y el estrato del conjunto. La respuesta son solo conteos por área y
    actividad (`AE`, `AG`, `Total`); si no lo es, se detiene. Cuantificar no trae fecha con qué
    comparar, así que no hay "sin cambio": se descarga siempre y bronce descarta lo repetido
    por su huella (la planificación de E6). La fecha de corte de la versión es el día de la
    revisión. El sobre guarda la respuesta tal como llegó.
    """
    from veta.ingesta.dominio.denue import interpretar_cuantificar, url_cuantificar

    config = c.configuracion
    base = str(config.get("base", cfg.BASE_DENUE))
    actividades = str(config["actividad"])
    areas = [str(a) for a in config["areas"]]
    estrato = str(config["estrato"])
    url = url_cuantificar(base, actividades, areas, estrato, secreto or "")
    respuesta = cliente.obtener(url, encabezados={"Accept": "application/json"})
    exigir_exito(respuesta)
    datos = respuesta.json()
    try:
        interpretar_cuantificar(datos, actividades, areas, estrato)
    except ValueError as error:
        raise ErrorRevision(f"DENUE: {error}") from error
    contenido = sobre(cfg.API_DENUE, [(cliente.ocultar(url), datos)], [""])
    return _resultado_api(c, Huella(), "sin_referencia", contenido, base.rstrip("/"), date.today())


def _revisar_datastore(cliente: ClienteHttp, c: ConfigConjunto) -> ResultadoRevisor:
    config = c.configuracion
    base = str(config.get("base", cfg.BASE_DATASTORE)).rstrip("/") + "/"
    recurso = str(config["resource_id"])

    def pedir(direccion: str) -> Any:
        respuesta = cliente.obtener(direccion, encabezados={"Accept": "application/json"})
        exigir_exito(respuesta)
        datos = respuesta.json()
        if not isinstance(datos, dict) or not datos.get("success"):
            error = datos.get("error") if isinstance(datos, dict) else None
            raise ErrorRevision(f"DataStore: la consulta no tuvo éxito ({error})", respuesta.codigo)
        return datos

    meta = pedir(f"{base}resource_show?{urlencode({'id': recurso})}").get("result") or {}
    fechas = [
        f for f in (_fecha_ckan(meta.get("last_modified")), _fecha_ckan(meta.get("metadata_modified"))) if f
    ]
    huella = Huella(metadata_modified=max(fechas) if fechas else None)
    cambio = detectar_cambio(c.ultima_huella, huella)
    if not cambio.hay_cambio:
        return ResultadoRevisor(huella, codigo_http=200, criterio=cambio.criterio)

    limite = int(config.get("limite", cfg.LIMITE_DATASTORE))
    parametros: dict[str, str] = {
        "resource_id": recurso,
        "fields": ",".join(c.campos_permitidos),  # R4, RT-13: nunca se pide un campo que no esté permitido
        "limit": str(limite),
    }
    if config.get("filtros"):
        parametros["filters"] = json.dumps(config["filtros"], ensure_ascii=False, separators=(",", ":"))
    if config.get("orden"):
        parametros["sort"] = str(config["orden"])
    consultas: list[tuple[str, Any]] = []
    desplazamiento = 0
    while True:
        direccion = f"{base}datastore_search?{urlencode({**parametros, 'offset': str(desplazamiento)})}"
        datos = pedir(direccion)
        consultas.append((direccion, datos))
        resultado = datos.get("result") or {}
        filas = len(resultado.get("records") or ())
        desplazamiento += filas
        total = resultado.get("total")
        if filas < limite or (isinstance(total, int) and desplazamiento >= total):
            break
    contenido = sobre(cfg.API_DATASTORE, consultas, ["result.records"])
    return _resultado_api(c, huella, cambio.criterio, contenido, f"{base}datastore_search", None)


class RevisorApi(_Revisor):
    mecanismo = "M-02"

    def _revisar(
        self, cliente: ClienteHttp, conjunto: ConfigConjunto, secreto: str | None
    ) -> ResultadoRevisor:
        api = conjunto.configuracion["api"]
        if api == cfg.API_BANXICO:
            return _revisar_banxico(cliente, conjunto, secreto)
        if api == cfg.API_INEGI:
            return _revisar_inegi(cliente, conjunto, secreto)
        if api == cfg.API_DENUE:
            return _revisar_denue(cliente, conjunto, secreto)
        return _revisar_datastore(cliente, conjunto)


# --------------------------------------------------------------------------------------------- M-03
def _recursos_que_cuentan(recursos: Any, patron: str | None) -> list[dict[str, Any]]:
    if not isinstance(recursos, list):
        return []
    validos = [r for r in recursos if isinstance(r, dict)]
    if not patron:
        return validos
    expresion = re.compile(patron)
    return [
        r
        for r in validos
        if any(expresion.search(str(r.get(llave) or "")) for llave in ("name", "format", "url"))
    ]


def _fecha_recurso(recurso: dict[str, Any]) -> datetime | None:
    fechas = [
        f
        for f in (_fecha_ckan(recurso.get("last_modified")), _fecha_ckan(recurso.get("metadata_modified")))
        if f
    ]
    return max(fechas) if fechas else None


class RevisorCatalogoAsistido(_Revisor):
    mecanismo = "M-03"

    def _revisar(
        self, cliente: ClienteHttp, conjunto: ConfigConjunto, secreto: str | None
    ) -> ResultadoRevisor:
        config = conjunto.configuracion
        base = str(config.get("base", cfg.BASE_DATASTORE)).rstrip("/") + "/"
        respuesta = cliente.obtener(
            f"{base}package_show?{urlencode({'id': str(config['paquete'])})}",
            encabezados={"Accept": "application/json"},
        )
        exigir_exito(respuesta)
        datos = respuesta.json()
        if not isinstance(datos, dict) or not datos.get("success"):
            error = datos.get("error") if isinstance(datos, dict) else None
            raise ErrorRevision(f"catálogo: la consulta no tuvo éxito ({error})", respuesta.codigo)
        paquete = datos.get("result") or {}
        recursos = _recursos_que_cuentan(paquete.get("resources"), config.get("recurso"))
        if config.get("recurso") and not recursos:
            raise ErrorRevision(
                "catálogo: ningún recurso cumple el patrón configurado (¿cambió el conjunto?)",
                respuesta.codigo,
            )
        fechadas = sorted(
            ((f, r) for r in recursos if (f := _fecha_recurso(r)) is not None), key=lambda par: par[0]
        )
        fecha: datetime | None
        reciente: dict[str, Any]
        if fechadas:
            fecha, reciente = fechadas[-1]
        else:
            fecha, reciente = (
                _fecha_ckan(paquete.get("metadata_modified")),
                (recursos[-1] if recursos else {}),
            )
        huella = Huella(metadata_modified=fecha)
        cambio = detectar_cambio(conjunto.ultima_huella, huella)
        if not cambio.hay_cambio:
            return ResultadoRevisor(huella, codigo_http=respuesta.codigo, criterio=cambio.criterio)
        url = str(config.get("url_navegador") or reciente.get("url") or conjunto.punto_acceso)
        return ResultadoRevisor(
            huella,
            asistida=True,
            codigo_http=respuesta.codigo,
            criterio=cambio.criterio,
            url_navegador=url,
            motivo=str(config["motivo"]),
        )


# --------------------------------------------------------------------------------------------- M-05
class RevisorPdf(_Revisor):
    mecanismo = "M-05"

    def _revisar(
        self, cliente: ClienteHttp, conjunto: ConfigConjunto, secreto: str | None
    ) -> ResultadoRevisor:
        config = conjunto.configuracion
        respaldo = f"conjunto_{conjunto.id}.pdf"
        if "url" in config:
            return descargar_condicional(cliente, conjunto, str(config["url"]), respaldo)
        return descargar_adjunto(cliente, conjunto, respaldo)
