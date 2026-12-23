"""Repositorio de la revisión automática con el ORM (implementa el puerto RepositorioRevision, E6)."""

from datetime import date, datetime

from django.db.models import OuterRef, Subquery

from veta.compartido.datos_personales import retirar_datos_personales
from veta.ingesta.dominio.planificacion import Huella
from veta.ingesta.puertos.revision import ConfigConjunto, RevisionHecha

from .bronce import Conjunto, Revision, Version
from .seguimiento import DescargaAsistida


def _fecha_referencia(ultima: Version | None) -> date | None:
    """Fecha contra la que se mide el retraso: corte, si no publicación y, si tampoco, el día de registro."""
    if ultima is None:
        return None
    return ultima.fecha_corte or ultima.fecha_publicacion or ultima.fecha_obtencion.date()


def _config(c: Conjunto, ultima: Version | None, metadata_modified: object) -> ConfigConjunto:
    huella = None
    if ultima is not None or metadata_modified is not None:
        huella = Huella(
            etag=ultima.etag if ultima else None,
            last_modified=ultima.last_modified if ultima else None,
            metadata_modified=metadata_modified,  # type: ignore[arg-type]
            ultimo_dato=ultima.fecha_corte if ultima else None,
        )
    return ConfigConjunto(
        id=c.pk,
        fuente=c.fuente.clave,
        nombre=c.nombre,
        mecanismo=c.mecanismo_id,
        ritmo=c.ritmo_id,
        permitido=c.permitido,
        revision_activa=c.revision_activa,
        punto_acceso=c.punto_acceso,
        estado_fuente=str(c.estado_fuente_id),
        configuracion=dict(c.configuracion or {}),
        campos_permitidos=tuple(c.campos_permitidos or ()),
        secreto_token=c.secreto_token,
        dias_entre_revisiones=c.dias_entre_revisiones,
        desfase_publicacion_dias=c.desfase_publicacion_dias,
        tolerancia_retraso_dias=c.tolerancia_retraso_dias,
        max_intentos=c.max_intentos,
        ultima_huella=huella,
        fecha_corte=_fecha_referencia(ultima),
        proxima_revision=c.proxima_revision,
    )


class RepositorioRevisionOrm:
    def _consulta(self):  # type: ignore[no-untyped-def]
        ultima_metadata = (
            Revision.objects.filter(conjunto=OuterRef("pk"), metadata_modified__isnull=False)
            .order_by("-momento")
            .values("metadata_modified")[:1]
        )
        return Conjunto.objects.select_related("fuente").annotate(ultima_metadata=Subquery(ultima_metadata))

    @staticmethod
    def _ultima_version(conjunto_id: int) -> Version | None:
        # La última versión que no fue rechazada por el filtro: su huella y su fecha de corte mandan.
        return (
            Version.objects.filter(conjunto_id=conjunto_id)
            .exclude(estado_id="rechazada_filtro")
            .order_by("-fecha_obtencion", "-pk")
            .first()
        )

    def conjuntos(self) -> list[ConfigConjunto]:
        return [
            _config(c, self._ultima_version(c.pk), c.ultima_metadata)  # type: ignore[attr-defined]
            for c in self._consulta().order_by("pk")
        ]

    def conjunto(self, conjunto_id: int) -> ConfigConjunto | None:
        c = self._consulta().filter(pk=conjunto_id).first()
        return _config(c, self._ultima_version(c.pk), c.ultima_metadata) if c else None  # type: ignore[attr-defined]

    def registrar_revision(self, revision: RevisionHecha) -> None:
        Revision.objects.create(
            conjunto_id=revision.conjunto_id,
            momento=revision.momento,
            resultado_id=revision.resultado,
            criterio=revision.criterio,
            etag=revision.huella.etag,
            last_modified=revision.huella.last_modified,
            metadata_modified=revision.huella.metadata_modified,
            ultimo_dato=revision.huella.ultimo_dato,
            codigo_http=revision.codigo_http,
            error=retirar_datos_personales(revision.error)[:2000] if revision.error else None,
            version_id=revision.version_id,
            intento=revision.intento,
        )

    def cambiar_estado_fuente(self, conjunto_id: int, estado: str) -> None:
        Conjunto.objects.filter(pk=conjunto_id).update(estado_fuente_id=estado)

    def fijar_proxima_revision(self, conjunto_id: int, fecha: date | None) -> None:
        Conjunto.objects.filter(pk=conjunto_id).update(proxima_revision=fecha)

    def abrir_descarga_asistida(
        self,
        conjunto_id: int,
        url_navegador: str,
        motivo: str,
        metadata_modified: datetime | None,
        momento: datetime,
    ) -> bool:
        # Una pendiente por conjunto: si ya hay una, el cambio nuevo la actualiza (el archivo que falta es
        # el más reciente) y no se vuelve a avisar.
        pendiente = DescargaAsistida.objects.filter(conjunto_id=conjunto_id, estado_id="pendiente").first()
        if pendiente is not None:
            DescargaAsistida.objects.filter(pk=pendiente.pk).update(
                url_navegador=url_navegador, motivo=motivo, metadata_modified=metadata_modified
            )
            return False
        ya_vista = DescargaAsistida.objects.filter(
            conjunto_id=conjunto_id, metadata_modified=metadata_modified, metadata_modified__isnull=False
        ).exists()
        if ya_vista:
            return False
        DescargaAsistida.objects.create(
            conjunto_id=conjunto_id,
            url_navegador=url_navegador,
            motivo=motivo,
            detectado_en=momento,
            metadata_modified=metadata_modified,
        )
        return True
