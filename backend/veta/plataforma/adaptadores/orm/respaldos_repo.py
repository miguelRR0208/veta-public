"""Repositorio de respaldos con el ORM (implementa `RepositorioRespaldos`)."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from veta.plataforma.dominio.respaldos import RespaldoGuardado
from veta.plataforma.puertos.respaldos import RespaldoNuevo

from .operacion import AvisoOrm, Respaldo


def _guardado(r: Respaldo) -> RespaldoGuardado:
    return RespaldoGuardado(
        id=r.pk,
        momento=r.momento,
        tipo=r.tipo,
        clase=r.clase,
        ruta=r.ruta,
        sha256=r.sha256,
        bytes=r.bytes,
        conteos={str(k): int(v) for k, v in (r.conteos or {}).items()},
        restauracion_probada_en=r.restauracion_probada_en,
        restauracion_correcta=r.restauracion_correcta,
        eliminado_en=r.eliminado_en,
    )


class RepositorioRespaldosOrm:
    def guardar(self, nuevo: RespaldoNuevo) -> int:
        return Respaldo.objects.create(
            momento=nuevo.momento,
            tipo=nuevo.tipo,
            clase=nuevo.clase,
            ruta=nuevo.ruta,
            sha256=nuevo.sha256,
            bytes=nuevo.bytes,
            conteos=dict(nuevo.conteos),
            creado_por=nuevo.creado_por,
            actualizado_por=nuevo.creado_por,
        ).pk

    def todos(self) -> list[RespaldoGuardado]:
        return [_guardado(r) for r in Respaldo.objects.order_by("momento", "pk")]

    def marcar_eliminado(self, respaldo_id: int, momento: datetime) -> None:
        Respaldo.objects.filter(pk=respaldo_id).update(eliminado_en=momento)

    def registrar_prueba(
        self, respaldo_id: int, momento: datetime, correcta: bool, detalle: Mapping[str, Any]
    ) -> None:
        Respaldo.objects.filter(pk=respaldo_id).update(
            restauracion_probada_en=momento,
            restauracion_correcta=correcta,
            restauracion_detalle=dict(detalle),
        )

    def ultima_prueba_correcta(self) -> datetime | None:
        return (
            Respaldo.objects.filter(restauracion_correcta=True, tipo="base")
            .order_by("-restauracion_probada_en")
            .values_list("restauracion_probada_en", flat=True)
            .first()
        )

    def hay_aviso_abierto(self, tipo: str) -> bool:
        return (
            AvisoOrm.objects.filter(tipo_id=tipo, campana_id__isnull=True)
            .exclude(estado_id="resuelto")
            .exists()
        )
