"""Repositorio de plata con el ORM (implementa el puerto RepositorioPlata)."""

from collections.abc import Mapping, Sequence
from typing import Any

from django.utils import timezone

from veta.ingesta.dominio.reglas import Incidencia
from veta.ingesta.puertos.plata import CargaGuardada, VersionInfo

from .bronce import Version
from .plata import Carga, Cuarentena, MarcaCalidad, Validacion


def _guardada(carga: Carga) -> CargaGuardada:
    return CargaGuardada(
        id=carga.pk,
        estado=carga.estado_id,
        filas_leidas=carga.filas_leidas or 0,
        filas_cargadas=carga.filas_cargadas or 0,
        filas_detenidas=carga.filas_detenidas or 0,
        columnas=tuple(carga.columnas) if carga.columnas is not None else None,
    )


class RepositorioPlataOrm:
    def leer_version(self, version_id: int) -> VersionInfo:
        version = Version.objects.select_related("conjunto__fuente").get(pk=version_id)
        return VersionInfo(
            id=version.pk,
            conjunto=(version.conjunto.fuente.clave, version.conjunto.nombre),
            conjunto_id=version.conjunto_id,
            ruta=version.ruta,
            estado=version.estado_id,
            version_anterior_id=version.version_anterior_id,
            fecha_corte=version.fecha_corte,
            umbral_cambio_brusco=version.conjunto.umbral_cambio_brusco,
            base_minima_cambio=version.conjunto.base_minima_cambio,
            rupturas=tuple(sorted(version.conjunto.rupturas or [])),
        )

    def carga_existente(
        self, version_id: int, regla_version: str, procesador_version: str = "1"
    ) -> CargaGuardada | None:
        carga = Carga.objects.filter(
            version_id=version_id, regla_version=regla_version, procesador_version=procesador_version
        ).first()
        return _guardada(carga) if carga else None

    def carga_vigente(self, version_id: int) -> CargaGuardada | None:
        carga = Carga.objects.filter(version_id=version_id, vigente=True).first()
        return _guardada(carga) if carga else None

    def iniciar_carga(
        self,
        version_id: int,
        regla_version: str,
        procesador_version: str = "1",
        columnas: tuple[str, ...] | None = None,
    ) -> int:
        return Carga.objects.create(
            version_id=version_id,
            regla_version=regla_version,
            procesador_version=procesador_version,
            columnas=list(columnas) if columnas is not None else None,
            estado_id="en_curso",
        ).pk

    def guardar_validaciones(self, carga_id: int, incidencias: Sequence[Incidencia]) -> list[int]:
        creadas = Validacion.objects.bulk_create(
            [
                Validacion(
                    carga_id=carga_id,
                    regla_id=i.regla,
                    accion_id=i.accion.value,
                    alcance_id=i.alcance.value,
                    fila_origen=i.fila,
                    columna=i.columna,
                    valor_leido=i.valor_leido,
                    detalle=i.detalle,
                    umbral=i.umbral,
                )
                for i in incidencias
            ]
        )
        return [v.pk for v in creadas]

    def poner_en_cuarentena(self, validacion_id: int, registro: Mapping[str, Any]) -> None:
        Cuarentena.objects.create(validacion_id=validacion_id, registro_original=dict(registro))

    def marcar(
        self, carga_id: int, tabla: str, fila_id: int, columna: str | None, tipo: str, detalle: str
    ) -> None:
        MarcaCalidad.objects.create(
            carga_id=carga_id, tabla=tabla, fila_id=fila_id, columna=columna, tipo_id=tipo, detalle=detalle
        )

    def cerrar_carga(
        self, carga_id: int, *, estado: str, leidas: int, cargadas: int, detenidas: int
    ) -> CargaGuardada:
        Carga.objects.filter(pk=carga_id).update(
            estado_id=estado,
            fin=timezone.now(),
            filas_leidas=leidas,
            filas_cargadas=cargadas,
            filas_detenidas=detenidas,
        )
        carga = Carga.objects.get(pk=carga_id)
        if estado in ("completa", "parcial"):
            # E6: la carga que pasa queda como la vigente de su versión (la anterior deja de serlo).
            Carga.objects.filter(version_id=carga.version_id, vigente=True).exclude(pk=carga_id).update(
                vigente=False
            )
            Carga.objects.filter(pk=carga_id).update(vigente=True)
        return _guardada(carga)

    def cambiar_estado_version(self, version_id: int, estado: str) -> None:
        Version.objects.filter(pk=version_id).update(estado_id=estado)
