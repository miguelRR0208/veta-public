"""Repositorios ORM de los mecanismos asistidos (E6, sesión 3): M-03, M-07 y las tablas de PDF de M-05."""

from collections.abc import Sequence
from datetime import date, datetime

from veta.ingesta.dominio.pdf import TablaExtraida
from veta.ingesta.dominio.transparencia import ESTADOS_ABIERTOS
from veta.ingesta.puertos.seguimiento import SolicitudAbierta, TablaGuardada

from .bronce import Conjunto, Version
from .seguimiento import DescargaAsistida, DiaInhabil, PlazoTransparencia, SolicitudTransparencia, TablaPdf


class RepositorioSeguimientoOrm:
    def mecanismo_del_conjunto(self, conjunto_id: int) -> str | None:
        return Conjunto.objects.filter(pk=conjunto_id).values_list("mecanismo_id", flat=True).first()

    def cerrar_descarga_asistida(self, conjunto_id: int, version_id: int) -> int | None:
        pendiente = (
            DescargaAsistida.objects.filter(conjunto_id=conjunto_id, estado_id="pendiente")
            .order_by("detectado_en")
            .first()
        )
        if pendiente is None:
            return None
        pendiente.estado_id = "recibida"
        pendiente.version_id = version_id
        pendiente.save(update_fields=["estado", "version", "actualizado_en"])
        return pendiente.pk

    def cerrar_solicitud(self, conjunto_id: int, version_id: int) -> int | None:
        abierta = (
            SolicitudTransparencia.objects.filter(conjunto_id=conjunto_id, estado_id__in=ESTADOS_ABIERTOS)
            .order_by("fecha_envio", "pk")
            .first()
        )
        if abierta is None:
            return None
        abierta.estado_id = "respondida"
        abierta.version_respuesta_id = version_id
        abierta.save(update_fields=["estado", "version_respuesta", "actualizado_en"])
        return abierta.pk

    def solicitudes_abiertas(self) -> list[SolicitudAbierta]:
        return [
            SolicitudAbierta(s.pk, s.folio, s.dependencia, s.fecha_limite, s.avisada_en)
            for s in SolicitudTransparencia.objects.filter(estado_id__in=ESTADOS_ABIERTOS).order_by(
                "fecha_limite"
            )
        ]

    def marcar_avisada(self, solicitud_id: int, dia: date) -> None:
        SolicitudTransparencia.objects.filter(pk=solicitud_id).update(avisada_en=dia)

    def plazos(self) -> dict[str, int]:
        return dict(PlazoTransparencia.objects.values_list("clave", "dias_habiles"))

    def dias_inhabiles(self) -> set[date]:
        return set(DiaInhabil.objects.values_list("fecha", flat=True))


def _guardada(t: TablaPdf) -> TablaGuardada:
    return TablaGuardada(
        t.pk,
        t.version_id,
        t.pagina,
        t.indice,
        [list(f) for f in t.celdas],
        t.filas_encabezado,
        str(t.estado_id),
    )


class RepositorioTablasPdfOrm:
    def ruta_si_es_pdf_m05(self, version_id: int) -> str | None:
        version = Version.objects.select_related("conjunto").filter(pk=version_id).first()
        if version is None or version.conjunto.mecanismo_id != "M-05":
            return None
        return version.ruta if version.ruta.lower().endswith(".pdf") else None

    def tiene_tablas(self, version_id: int) -> bool:
        return TablaPdf.objects.filter(version_id=version_id).exists()

    def guardar_tablas(self, version_id: int, tablas: Sequence[tuple[TablaExtraida, str, str]]) -> None:
        TablaPdf.objects.bulk_create(
            [
                TablaPdf(
                    version_id=version_id,
                    pagina=t.pagina,
                    indice=t.indice,
                    celdas=t.celdas,
                    estado_id=estado,
                    nota=nota,
                )
                for t, estado, nota in tablas
            ]
        )

    def tabla(self, tabla_id: int) -> TablaGuardada | None:
        t = TablaPdf.objects.filter(pk=tabla_id).first()
        return _guardada(t) if t else None

    def decidir(
        self,
        tabla_id: int,
        estado: str,
        usuario_id: int | None,
        momento: datetime,
        filas_encabezado: int,
        nota: str,
    ) -> None:
        TablaPdf.objects.filter(pk=tabla_id).update(
            estado_id=estado,
            revisado_por=usuario_id,
            revisado_en=momento,
            filas_encabezado=filas_encabezado,
            nota=nota,
            actualizado_por=usuario_id,
        )

    def tablas(self, version_id: int) -> list[TablaGuardada]:
        return [_guardada(t) for t in TablaPdf.objects.filter(version_id=version_id)]
