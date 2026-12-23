"""Sirve el mapa base local del volumen `tiles` (ADR-004, ADR-042): PMTiles por rangos, tipografías, íconos y
el manifiesto. Solo con sesión y segundo factor, como la API; solo lectura; solo los tipos del mapa base.

Nada fuera de la carpeta del volumen ni dentro de carpetas ocultas (`.trabajo` guarda lo que se está
generando). Los lectores de PMTiles piden un rango por petición: varios rangos se responden con 416.
"""

from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpRequest, HttpResponse, HttpResponseBase
from django.views.decorators.http import require_safe

from veta.territorial.dominio.rangos import RangoInvalido, rango_pedido

TIPOS = {
    ".pmtiles": "application/octet-stream",
    ".pbf": "application/x-protobuf",
    ".json": "application/json",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
}
CACHE = "private, max-age=3600"


def _verificado(request: HttpRequest) -> bool:
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return False
    verificado = getattr(usuario, "is_verified", None)
    return bool(verificado is not None and verificado())


def _archivo(ruta: str) -> Path | None:
    raiz = Path(settings.VETA_TILES_DIR).resolve()
    partes = Path(ruta).parts
    if any(p.startswith(".") for p in partes):
        return None
    archivo = (raiz / ruta).resolve()
    if not archivo.is_relative_to(raiz) or archivo.suffix not in TIPOS or not archivo.is_file():
        return None
    return archivo


def _cabeceras(respuesta: HttpResponseBase, etiqueta: str) -> HttpResponseBase:
    respuesta["Accept-Ranges"] = "bytes"
    respuesta["ETag"] = etiqueta
    respuesta["Cache-Control"] = CACHE
    return respuesta


@require_safe
def tiles(request: HttpRequest, ruta: str) -> HttpResponseBase:
    if not _verificado(request):
        return HttpResponse(status=401)
    archivo = _archivo(ruta)
    if archivo is None:
        return HttpResponse(status=404)
    estado = archivo.stat()
    etiqueta = f'"{estado.st_size:x}-{estado.st_mtime_ns:x}"'
    if request.headers.get("If-None-Match") == etiqueta:
        return _cabeceras(HttpResponse(status=304), etiqueta)
    tipo = TIPOS[archivo.suffix]
    try:
        rango = rango_pedido(request.headers.get("Range"), estado.st_size)
    except RangoInvalido:
        respuesta = HttpResponse(status=416)
        respuesta["Content-Range"] = f"bytes */{estado.st_size}"
        return respuesta
    if rango is None:
        return _cabeceras(FileResponse(archivo.open("rb"), content_type=tipo), etiqueta)
    primero, ultimo = rango
    with archivo.open("rb") as lectura:
        lectura.seek(primero)
        datos = lectura.read(ultimo - primero + 1)
    parcial = HttpResponse(datos, status=206, content_type=tipo)
    parcial["Content-Range"] = f"bytes {primero}-{ultimo}/{estado.st_size}"
    return _cabeceras(parcial, etiqueta)
