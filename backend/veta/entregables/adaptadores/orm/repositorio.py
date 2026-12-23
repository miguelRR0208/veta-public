"""Repositorio de `operacion.exportacion` (puerto RepositorioExportaciones). Corre en el contexto de
seguridad de la campaña: la seguridad por fila deja ver solo sus exportaciones (RT-05)."""

from datetime import datetime

from veta.entregables.dominio.entregable import Solicitud
from veta.entregables.puertos.entregables import ExportacionLeida

from .exportacion import Exportacion


def _leida(e: Exportacion) -> ExportacionLeida:
    return ExportacionLeida(
        id=e.pk,
        campana_id=e.campana_id,
        solicitud=Solicitud.desde_parametros(
            e.tipo_entregable, e.formato, e.destinatario, e.parametros or {}
        ),
        estado=e.estado,
        fuentes=tuple(e.fuentes or ()),
        creado_en=e.creado_en,
        solicitado_por=e.creado_por,
        ruta=e.ruta,
        sha256=e.sha256,
        bytes=e.bytes,
        terminado_en=e.terminado_en,
        error=e.error,
    )


class RepositorioExportacionesOrm:
    def crear(self, campana_id: int, solicitud: Solicitud, usuario_id: int | None) -> int:
        fila = Exportacion.objects.create(
            campana_id=campana_id,
            tipo_entregable=solicitud.tipo,
            formato=solicitud.formato,
            destinatario=solicitud.destinatario,
            parametros=solicitud.parametros(),
            creado_por=usuario_id,
            actualizado_por=usuario_id,
        )
        return int(fila.pk)

    def leer(self, campana_id: int, exportacion_id: int) -> ExportacionLeida | None:
        fila = Exportacion.objects.filter(campana_id=campana_id, pk=exportacion_id).first()
        return None if fila is None else _leida(fila)

    def listar(self, campana_id: int, limite: int) -> list[ExportacionLeida]:
        return [_leida(e) for e in Exportacion.objects.filter(campana_id=campana_id)[:limite]]

    def terminar(
        self,
        exportacion_id: int,
        *,
        ruta: str,
        sha256: str,
        bytes_: int,
        fuentes: tuple[str, ...],
        ahora: datetime,
        versiones: tuple[int, ...] = (),
    ) -> None:
        Exportacion.objects.filter(pk=exportacion_id).update(
            estado="lista", ruta=ruta, sha256=sha256, bytes=bytes_, fuentes=list(fuentes), terminado_en=ahora
        )
        # E6: de qué versiones de bronce sale lo impreso (RT-02, RT-16).
        from veta.ingesta.aplicacion import linaje

        linaje.registrar_linaje("operacion.exportacion", exportacion_id, versiones)

    def fallar(self, exportacion_id: int, error: str, ahora: datetime) -> None:
        Exportacion.objects.filter(pk=exportacion_id).update(
            estado="fallida", error=error[:2000], terminado_en=ahora
        )
