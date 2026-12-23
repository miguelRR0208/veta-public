"""Repositorio de la cuarentena con el ORM (implementa `RepositorioCuarentena`, UI-11)."""

from collections.abc import Mapping, Sequence
from datetime import datetime

from django.db.models import F

from veta.ingesta.aplicacion.cuarentena import FilaEnCuarentena

from .plata import Carga, Cuarentena

PENDIENTE = "pendiente"


class RepositorioCuarentenaOrm:
    def fila(self, cuarentena_id: int) -> FilaEnCuarentena | None:
        c = (
            Cuarentena.objects.select_related("validacion__carga")
            .filter(pk=cuarentena_id, estado_id=PENDIENTE)
            .first()
        )
        if c is None:
            return None
        validacion = c.validacion
        carga = validacion.carga
        hermanas = Cuarentena.objects.filter(estado_id=PENDIENTE, validacion__carga=carga)
        if validacion.fila_origen is None:
            hermanas = hermanas.filter(pk=c.pk)
        else:
            hermanas = hermanas.filter(validacion__fila_origen=validacion.fila_origen)
        return FilaEnCuarentena(
            ids=tuple(hermanas.order_by("pk").values_list("pk", flat=True)),
            carga_id=carga.pk,
            carga_vigente=carga.vigente,
            version_id=carga.version_id,
            fila_origen=validacion.fila_origen,
            registro=dict(c.registro_original or {}),
        )

    def resolver(
        self,
        ids: Sequence[int],
        *,
        estado: str,
        correccion: Mapping[str, str] | None,
        motivo: str,
        usuario_id: int | None,
        momento: datetime,
    ) -> None:
        Cuarentena.objects.filter(pk__in=list(ids), estado_id=PENDIENTE).update(
            estado_id=estado,
            correccion=dict(correccion) if correccion is not None else None,
            motivo=motivo or None,
            resuelto_por=usuario_id,
            resuelto_en=momento,
            actualizado_por=usuario_id,
            actualizado_en=momento,
        )

    def sumar_corregida(self, carga_id: int) -> None:
        Carga.objects.filter(pk=carga_id).update(
            filas_cargadas=F("filas_cargadas") + 1, filas_detenidas=F("filas_detenidas") - 1
        )
        Carga.objects.filter(pk=carga_id, estado_id="parcial", filas_detenidas__lte=0).update(
            estado_id="completa"
        )
