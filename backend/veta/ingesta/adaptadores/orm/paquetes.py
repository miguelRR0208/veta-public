"""Implementación con el ORM de la lectura de paquetes: ubica el archivo de la versión en bronce y
aplica la lista de campos permitidos de su conjunto."""

from pathlib import Path

from django.conf import settings

from veta.ingesta.dominio.paquete import PaqueteInvalido, PaqueteLeido

from ..archivos.paquete import leer_paquete_zip
from .bronce import Version


class LectorPaquetesOrm:
    def leer(self, version_id: int) -> PaqueteLeido:
        version = Version.objects.select_related("conjunto").filter(pk=version_id).first()
        if version is None:
            raise PaqueteInvalido(f"No existe la versión {version_id}")
        ruta = Path(settings.VETA_BRONCE_DIR) / version.ruta
        return leer_paquete_zip(
            ruta, version_id, campos_permitidos=tuple(version.conjunto.campos_permitidos or ())
        )

    def ultima_procesada(self, fuente: str, conjunto: str) -> int | None:
        return (
            Version.objects.filter(
                conjunto__fuente__clave=fuente, conjunto__nombre=conjunto, estado_id="procesada"
            )
            .order_by("-fecha_obtencion", "-pk")
            .values_list("pk", flat=True)
            .first()
        )

    def obtenida_por(self, version_id: int) -> str | None:
        return Version.objects.filter(pk=version_id).values_list("obtenido_por", flat=True).first()
