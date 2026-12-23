"""Zona bronce: quién publica (fuente), qué producto (conjunto) y cada archivo recibido (versión).

Bronce es la raíz del linaje (RT-02, RT-16). El archivo vive en el volumen `bronce`, nombrado por su
SHA-256; aquí se guarda su ficha. Una versión no se edita: solo cambia su estado (lo hace cumplir un
disparador en la base) y el rol de la aplicación no la puede borrar. Una corrección es una versión nueva.

Los catálogos cerrados son de plataforma (ADR-037); ingesta depende de plataforma (regla 1 de la
arquitectura), así que aquí sí van como llaves foráneas.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado


class Fuente(Auditado):
    clave = models.TextField(unique=True)
    institucion = models.TextField()
    siglas = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin dato (diccionario)
    nivel = models.ForeignKey(
        "plataforma.DomNivelFuente", on_delete=models.PROTECT, db_column="nivel", related_name="+"
    )
    confiabilidad = models.ForeignKey(
        "plataforma.DomConfianza",
        on_delete=models.PROTECT,
        db_column="confiabilidad",
        related_name="+",
        null=True,
        blank=True,
    )
    licencia = models.TextField()
    atribucion = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin dato (diccionario)
    removible = models.BooleanField(default=False)
    notas = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin dato (diccionario)

    class Meta:
        db_table = 'bronce"."fuente'
        ordering = ["clave"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(clave__regex=r"^F-[0-9]{2}$"), name="fuente_clave_f_nn"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.clave} {self.siglas or ''}".strip()


class Conjunto(Auditado):
    fuente = models.ForeignKey(Fuente, on_delete=models.PROTECT, related_name="conjuntos")
    nombre = models.TextField()
    mecanismo = models.ForeignKey(
        "plataforma.DomMecanismo", on_delete=models.PROTECT, db_column="mecanismo", related_name="+"
    )
    mecanismos_secundarios = ArrayField(models.TextField(), null=True, blank=True)
    punto_acceso = models.TextField()
    formato = models.ForeignKey(
        "plataforma.DomFormatoArchivo", on_delete=models.PROTECT, db_column="formato", related_name="+"
    )
    ritmo = models.ForeignKey(
        "plataforma.DomRitmo", on_delete=models.PROTECT, db_column="ritmo", related_name="+"
    )
    proxima_revision = models.DateField(null=True, blank=True)
    nivel_territorial = models.ForeignKey(
        "plataforma.DomNivelTerritorial",
        on_delete=models.PROTECT,
        db_column="nivel_territorial",
        related_name="+",
    )
    nivel_mas_fino = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin dato (diccionario)
    permitido = models.BooleanField(default=False)
    campos_permitidos = ArrayField(models.TextField(), null=True, blank=True)
    esquema_esperado = models.JSONField(null=True, blank=True)
    requiere_token = models.BooleanField(default=False)

    # E6: configuración de la revisión automática (ADR-006, RT-01, RT-18). Todo se edita desde el panel.
    revision_activa = models.BooleanField(default=False)
    configuracion = models.JSONField(default=dict, blank=True)  # propia del mecanismo (URL, patrón, campos…)
    secreto_token = models.TextField(null=True, blank=True)  # noqa: DJ001  nombre de la variable, nunca el valor
    dias_entre_revisiones = models.IntegerField(null=True, blank=True)  # nulo = el de su ritmo
    desfase_publicacion_dias = models.IntegerField(default=0)
    tolerancia_retraso_dias = models.IntegerField(default=7)
    umbral_cambio_brusco = models.DecimalField(max_digits=9, decimal_places=2, default=100)
    base_minima_cambio = models.DecimalField(max_digits=18, decimal_places=4, default=10)
    rupturas = ArrayField(models.DateField(), default=list, blank=True)
    max_intentos = models.IntegerField(default=4)
    estado_fuente = models.ForeignKey(
        "plataforma.DomEstadoFuente",
        on_delete=models.PROTECT,
        db_column="estado_fuente",
        related_name="+",
        default="al_dia",
    )

    class Meta:
        db_table = 'bronce"."conjunto'
        ordering = ["fuente__clave", "nombre"]
        constraints = [
            models.UniqueConstraint(fields=["fuente", "nombre"], name="conjunto_unico_por_fuente"),
            models.CheckConstraint(
                condition=models.Q(secreto_token__isnull=True)
                | models.Q(secreto_token__regex=r"^VETA_TOKEN_[A-Z0-9_]+$"),  # noqa: S106  es un patrón, no un secreto
                name="conjunto_secreto_veta_token",
            ),
            models.CheckConstraint(
                condition=models.Q(dias_entre_revisiones__isnull=True)
                | models.Q(dias_entre_revisiones__gt=0),
                name="conjunto_dias_revision_positivos",
            ),
            models.CheckConstraint(
                condition=models.Q(desfase_publicacion_dias__gte=0)
                & models.Q(tolerancia_retraso_dias__gte=0),
                name="conjunto_plazos_no_negativos",
            ),
            models.CheckConstraint(
                condition=models.Q(umbral_cambio_brusco__gt=0) & models.Q(base_minima_cambio__gte=0),
                name="conjunto_cambio_brusco_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(max_intentos__gte=1) & models.Q(max_intentos__lte=10),
                name="conjunto_max_intentos_1_a_10",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.fuente.clave} · {self.nombre}"


PATRON_DOMINIO = r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$"


class DominioBloqueado(Auditado):
    """Dominios que VETA nunca consulta solo (E6, R1): el IEEZ y el DERFE entran por captura o carga manual.

    Cuenta el dominio y sus subdominios. Se edita desde el panel, con bitácora.
    """

    dominio = models.TextField(unique=True)
    motivo = models.TextField()
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = 'bronce"."dominio_bloqueado'
        ordering = ["dominio"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(dominio__regex=PATRON_DOMINIO),
                name="dominio_bloqueado_formato",
            ),
        ]

    def __str__(self) -> str:
        return self.dominio


class Version(Auditado):
    conjunto = models.ForeignKey(Conjunto, on_delete=models.PROTECT, related_name="versiones")
    sha256 = models.TextField(unique=True)
    ruta = models.TextField()
    nombre_original = models.TextField()
    bytes = models.BigIntegerField()
    etag = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin dato (diccionario)
    last_modified = models.DateTimeField(null=True, blank=True)
    fecha_publicacion = models.DateField(null=True, blank=True)
    fecha_corte = models.DateField(null=True, blank=True)
    fecha_obtencion = models.DateTimeField()
    mecanismo_usado = models.ForeignKey(
        "plataforma.DomMecanismo", on_delete=models.PROTECT, db_column="mecanismo_usado", related_name="+"
    )
    obtenido_por = models.TextField()
    estado = models.ForeignKey(
        "plataforma.DomEstadoVersion", on_delete=models.PROTECT, db_column="estado", related_name="+"
    )
    version_anterior = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    ficha = models.JSONField()

    class Meta:
        db_table = 'bronce"."version'
        ordering = ["-fecha_obtencion"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(sha256__regex=r"^[0-9a-f]{64}$"), name="version_sha256_hex"
            ),
            models.CheckConstraint(condition=models.Q(bytes__gt=0), name="version_bytes_positivos"),
        ]

    def __str__(self) -> str:
        return f"{self.conjunto.nombre} [{self.sha256[:12]}]"


class Revision(Auditado):
    """Cada vez que el planificador preguntó a la fuente si cambió (E6): alimenta las fallas de UI-11."""

    conjunto = models.ForeignKey(Conjunto, on_delete=models.PROTECT, related_name="revisiones")
    momento = models.DateTimeField()
    resultado = models.ForeignKey(
        "plataforma.DomResultadoRevision", on_delete=models.PROTECT, db_column="resultado", related_name="+"
    )
    criterio = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin detección
    etag = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = el servidor no lo dio
    last_modified = models.DateTimeField(null=True, blank=True)
    metadata_modified = models.DateTimeField(null=True, blank=True)
    ultimo_dato = models.DateField(null=True, blank=True)
    codigo_http = models.IntegerField(null=True, blank=True)
    error = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin error; nunca lleva secretos
    version = models.ForeignKey(Version, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    intento = models.IntegerField(default=1)

    class Meta:
        db_table = 'bronce"."revision'
        ordering = ["-momento"]
        indexes = [models.Index(fields=["conjunto", "-momento"], name="revision_conjunto_momento")]
        constraints = [
            models.CheckConstraint(condition=models.Q(intento__gte=1), name="revision_intento_positivo")
        ]

    def __str__(self) -> str:
        return f"revisión {self.pk} de {self.conjunto_id} ({self.resultado_id})"
