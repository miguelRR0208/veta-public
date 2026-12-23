"""Repositorio de bronce con el ORM (implementa el puerto RepositorioBronce)."""

from datetime import UTC, datetime, time
from typing import Any

from django.db import connection

from veta.ingesta.dominio.ficha import FichaVersion, validar_ficha
from veta.ingesta.puertos.bronce import ArchivoGuardado, ConjuntoInfo

from .bronce import Conjunto, Version


class RepositorioBronceOrm:
    def buscar_conjunto(self, fuente: str, nombre: str) -> ConjuntoInfo | None:
        conjunto = Conjunto.objects.filter(fuente__clave=fuente, nombre=nombre).first()
        if conjunto is None:
            return None
        return ConjuntoInfo(
            id=conjunto.pk,
            permitido=conjunto.permitido,
            campos_permitidos=tuple(conjunto.campos_permitidos or ()),
            tablas=tuple((conjunto.configuracion or {}).get("tablas") or ()),
        )

    def version_por_huella(self, sha256: str) -> int | None:
        return Version.objects.filter(sha256=sha256).values_list("pk", flat=True).first()

    def ultima_version(self, conjunto_id: int) -> int | None:
        return (
            Version.objects.filter(conjunto_id=conjunto_id)
            .order_by("-fecha_obtencion", "-pk")
            .values_list("pk", flat=True)
            .first()
        )

    def crear_version(
        self,
        *,
        conjunto_id: int,
        archivo: ArchivoGuardado,
        nombre_original: str,
        ficha: FichaVersion,
        obtenido_por: str,
        version_anterior_id: int | None,
        etag: str | None = None,
        last_modified: datetime | None = None,
    ) -> int:
        version = Version.objects.create(
            etag=etag,
            last_modified=last_modified,
            conjunto_id=conjunto_id,
            sha256=archivo.sha256,
            ruta=archivo.ruta,
            nombre_original=nombre_original,
            bytes=archivo.bytes,
            fecha_publicacion=ficha.fecha_publicacion,
            fecha_corte=ficha.fecha_corte,
            # La ficha da el día en que se obtuvo el archivo; se guarda al inicio de ese día, en UTC.
            fecha_obtencion=datetime.combine(ficha.fecha_obtencion, time.min, tzinfo=UTC),
            mecanismo_usado_id=ficha.mecanismo,
            obtenido_por=obtenido_por,
            estado_id="recibida",
            version_anterior_id=version_anterior_id,
            ficha=ficha.como_dict(),
        )
        return version.pk


def _inicio_del_dia(dia: datetime | Any) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=UTC)


class RepositorioCorreccionOrm:
    """Corrige la ficha dentro del modo de corrección que el disparador de bronce reconoce (ADR-041)."""

    def leer_ficha(self, version_id: int) -> FichaVersion:
        return validar_ficha(Version.objects.values_list("ficha", flat=True).get(pk=version_id))

    def guardar_ficha_corregida(self, version_id: int, ficha: FichaVersion) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('veta.correccion_ficha', 'on', true)")
        Version.objects.filter(pk=version_id).update(
            ficha=ficha.como_dict(),
            fecha_obtencion=_inicio_del_dia(ficha.fecha_obtencion),
            fecha_publicacion=ficha.fecha_publicacion,
            fecha_corte=ficha.fecha_corte,
        )
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('veta.correccion_ficha', 'off', true)")
