"""Registrador de versiones de los revisores (E6): lo que baja la red entra a bronce por el mismo camino que
M-08 (ficha obligatoria, filtro RT-13 con solo los encabezados, huella e idempotencia).

La ficha se arma sola: fuente y licencia del catálogo, mecanismo del conjunto, URL de origen (sin secretos),
fecha de publicación (Last-Modified) y fecha de corte (último dato), si la fuente las da. El ETag y el
Last-Modified quedan en la versión para que la siguiente revisión pregunte sin bajar el archivo. La carpeta
temporal se borra pase lo que pase.
"""

from datetime import date
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.dominio.planificacion import Huella
from veta.ingesta.puertos.revision import ArchivoObtenido, ConfigConjunto, Registro

from ..archivos.almacen import AlmacenEnDisco
from ..archivos.encabezados import LectorEncabezadosArchivo
from ..orm.bronce import Fuente
from ..orm.repositorio import RepositorioBronceOrm
from .revisores import borrar_temporal

OBTENIDO_POR = "sistema:revision"


def etiqueta_version(archivo: ArchivoObtenido, hoy: date) -> str:
    if archivo.fecha_corte:
        return f"corte {archivo.fecha_corte.isoformat()}"
    if archivo.fecha_publicacion:
        return f"publicada {archivo.fecha_publicacion.isoformat()}"
    return f"obtenida {hoy.isoformat()}"


def _texto(fecha: date | None) -> str:
    return fecha.isoformat() if fecha else ""


class RegistradorBronce:
    def registrar(self, conjunto: ConfigConjunto, archivo: ArchivoObtenido, huella: Huella) -> Registro:
        try:
            hoy = timezone.localdate()
            licencia = Fuente.objects.values_list("licencia", flat=True).get(clave=conjunto.fuente)
            ficha = {
                "fuente": conjunto.fuente,
                "conjunto": conjunto.nombre,
                "version": etiqueta_version(archivo, hoy),
                "licencia": licencia,
                "mecanismo": conjunto.mecanismo,
                "fecha_obtencion": hoy.isoformat(),
                "fecha_publicacion": _texto(archivo.fecha_publicacion),
                "fecha_corte": _texto(archivo.fecha_corte),
                "url_origen": archivo.url_origen or "",
            }
            resultado = registrar_version(
                archivo.ruta,
                ficha,
                obtenido_por=OBTENIDO_POR,
                repo=RepositorioBronceOrm(),
                almacen=AlmacenEnDisco(Path(settings.VETA_BRONCE_DIR)),
                lector=LectorEncabezadosArchivo(),
                transaccion=transaction.atomic,
                etag=huella.etag,
                last_modified=huella.last_modified,
            )
            return Registro(resultado.estado, resultado.version_id)
        finally:
            borrar_temporal(archivo.ruta)
