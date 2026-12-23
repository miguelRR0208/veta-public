"""Bronce, mecanismos asistidos (E6, sesión 3): descargas asistidas (M-03), solicitudes de transparencia
(M-07) con sus plazos y días inhábiles, y tablas extraídas de un PDF (M-05) que esperan revisión humana.

Nada de esto descarga ni corrige solo: deja a la vista lo que el operador tiene que hacer (IC-18).
"""

from django.db import models

from .base import Auditado
from .bronce import Conjunto, Version


class DescargaAsistida(Auditado):
    """El catálogo avisó un cambio y el archivo se baja a mano desde el navegador (M-03, P-17).

    Se cierra sola cuando llega una versión del conjunto por la carpeta de entrada (`recibida`). Nunca se
    evade el bloqueo que obliga a bajarla a mano: el motivo queda escrito.
    """

    conjunto = models.ForeignKey(Conjunto, on_delete=models.PROTECT, related_name="descargas_asistidas")
    url_navegador = models.TextField()
    motivo = models.TextField()
    detectado_en = models.DateTimeField()
    metadata_modified = models.DateTimeField(null=True, blank=True)
    estado = models.ForeignKey(
        "plataforma.DomEstadoDescarga",
        on_delete=models.PROTECT,
        db_column="estado",
        related_name="+",
        default="pendiente",
    )
    version = models.ForeignKey(Version, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        db_table = 'bronce"."descarga_asistida'
        ordering = ["-detectado_en"]
        constraints = [
            # Un mismo cambio del catálogo abre una sola descarga.
            models.UniqueConstraint(
                fields=["conjunto", "metadata_modified"], name="descarga_asistida_unica_por_cambio"
            ),
            models.UniqueConstraint(
                fields=["conjunto"],
                condition=models.Q(estado="pendiente"),
                name="descarga_asistida_una_pendiente",
            ),
        ]

    def __str__(self) -> str:
        return f"descarga asistida {self.pk} de {self.conjunto_id} ({self.estado_id})"


class SolicitudTransparencia(Auditado):
    """Seguimiento de una solicitud en la Plataforma Nacional de Transparencia (M-07, IC-07).

    La respuesta entra como una versión del conjunto por la carpeta de entrada (M-08) y cierra la solicitud.
    `fecha_limite` la calcula el sistema con los plazos y días inhábiles configurados o la escribe el
    operador.
    """

    folio = models.TextField(unique=True)
    dependencia = models.TextField()
    conjunto = models.ForeignKey(
        Conjunto, on_delete=models.PROTECT, null=True, blank=True, related_name="solicitudes"
    )
    texto_solicitud = models.TextField()
    fecha_envio = models.DateField()
    fecha_limite = models.DateField()
    estado = models.ForeignKey(
        "plataforma.DomEstadoSolicitud",
        on_delete=models.PROTECT,
        db_column="estado",
        related_name="+",
        default="enviada",
    )
    version_respuesta = models.ForeignKey(
        Version, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    avisada_en = models.DateField(null=True, blank=True)  # último aviso «por vencer» (uno por fecha límite)

    class Meta:
        db_table = 'bronce"."solicitud_transparencia'
        ordering = ["fecha_limite"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fecha_limite__gte=models.F("fecha_envio")),
                name="solicitud_limite_posterior_al_envio",
            )
        ]

    def __str__(self) -> str:
        return f"{self.folio} ({self.dependencia})"


class PlazoTransparencia(Auditado):
    """Días hábiles de cada plazo de M-07: `respuesta`, `prorroga` y `aviso` (cuánto antes se avisa).

    Los valores de la ley los confirma el operador; sin `respuesta`, la fecha límite se escribe a mano.
    """

    clave = models.TextField(unique=True)
    dias_habiles = models.IntegerField()
    nota = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'bronce"."plazo_transparencia'
        ordering = ["clave"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(clave__in=["respuesta", "prorroga", "aviso"]), name="plazo_clave_conocida"
            ),
            models.CheckConstraint(
                condition=models.Q(dias_habiles__gte=0) & models.Q(dias_habiles__lte=365),
                name="plazo_dias_0_a_365",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.clave}: {self.dias_habiles} días hábiles"


class DiaInhabil(Auditado):
    """Días que no cuentan para los plazos de transparencia, además de sábados y domingos."""

    fecha = models.DateField(unique=True)
    motivo = models.TextField()

    class Meta:
        db_table = 'bronce"."dia_inhabil'
        ordering = ["fecha"]

    def __str__(self) -> str:
        return f"{self.fecha} ({self.motivo})"


class TablaPdf(Auditado):
    """Una tabla extraída de un PDF de bronce (M-05, IC-05), con su página y su número en la página.

    Nace `pendiente`. Solo una persona la aprueba o descarta (R7): el procesador lee solo las aprobadas y la
    versión no pasa a plata mientras quede una pendiente.
    """

    version = models.ForeignKey(Version, on_delete=models.PROTECT, related_name="tablas_pdf")
    pagina = models.IntegerField()
    indice = models.IntegerField()
    celdas = models.JSONField()  # lista de filas, cada una lista de textos
    filas_encabezado = models.IntegerField(default=1)
    estado = models.ForeignKey(
        "plataforma.DomEstadoTablaPdf",
        on_delete=models.PROTECT,
        db_column="estado",
        related_name="+",
        default="pendiente",
    )
    revisado_por = models.BigIntegerField(null=True, blank=True)
    revisado_en = models.DateTimeField(null=True, blank=True)
    nota = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'bronce"."tabla_pdf'
        ordering = ["version", "pagina", "indice"]
        constraints = [
            models.UniqueConstraint(fields=["version", "pagina", "indice"], name="tabla_pdf_unica"),
            models.CheckConstraint(
                condition=models.Q(pagina__gte=1)
                & models.Q(indice__gte=1)
                & models.Q(filas_encabezado__gte=1),
                name="tabla_pdf_posiciones_positivas",
            ),
            # R7: una tabla aprobada siempre dice quién la revisó y cuándo.
            models.CheckConstraint(
                condition=~models.Q(estado="aprobada")
                | (models.Q(revisado_por__isnull=False) & models.Q(revisado_en__isnull=False)),
                name="tabla_pdf_aprobada_por_persona",
            ),
        ]

    def __str__(self) -> str:
        return f"tabla {self.indice} de la página {self.pagina} (versión {self.version_id})"
