"""Corridas propias de VETA como versiones de bronce (E10, sesión 3: recolección del discurso)."""

from collections.abc import Mapping
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from ..archivos.almacen import guardar_contenido
from .bronce import Conjunto, Version


class RegistroCorridasOrm:
    def registrar(
        self,
        fuente: str,
        conjunto: str,
        nombre: str,
        contenido: bytes,
        *,
        obtenido_por: str,
        ficha: Mapping[str, object],
    ) -> int:
        destino = Conjunto.objects.filter(fuente__clave=fuente, nombre=conjunto).first()
        if destino is None:
            raise RuntimeError(
                f"El conjunto «{conjunto}» de {fuente} no está en el catálogo (corre cargar_fuentes)"
            )
        guardado = guardar_contenido(Path(settings.VETA_BRONCE_DIR), nombre, contenido)
        anterior = Version.objects.filter(conjunto=destino).order_by("-pk").first()
        return int(
            Version.objects.create(
                conjunto=destino,
                sha256=guardado.sha256,
                ruta=guardado.ruta,
                nombre_original=nombre,
                bytes=guardado.bytes,
                fecha_obtencion=timezone.now(),
                mecanismo_usado_id=destino.mecanismo_id,
                obtenido_por=obtenido_por,
                estado_id="procesada",
                version_anterior=anterior,
                ficha=dict(ficha),
            ).pk
        )

    def ultima(self, fuente: str, conjunto: str) -> tuple[int, dict[str, object]] | None:
        version = (
            Version.objects.filter(conjunto__fuente__clave=fuente, conjunto__nombre=conjunto)
            .order_by("-pk")
            .first()
        )
        return None if version is None else (int(version.pk), dict(version.ficha or {}))

    def leer(self, ruta: str) -> bytes:
        raiz = Path(settings.VETA_BRONCE_DIR).resolve()
        archivo = (raiz / ruta).resolve()
        if raiz not in archivo.parents:
            raise ValueError("La ruta no está dentro de bronce")
        return archivo.read_bytes()
