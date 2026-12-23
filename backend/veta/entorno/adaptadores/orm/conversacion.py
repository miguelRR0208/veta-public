"""Tablas de la conversación del Módulo 3 (E9, sesión 1).

- `oro.sector` y `oro.afirmacion_sector`: a qué sectores se dirige una afirmación (RF-M3-10). Decisión del
  11 nov: campo opcional de la captura, con un catálogo cerrado y editable. Los sectores son grupos de
  población o de actividad, nunca personas (R4). Lo importado del paquete no trae sector.
- `oro.anuncio_politico`: anuncios de la Biblioteca de Anuncios de Meta capturados a mano desde su sitio
  (ADR-028, RF-M3-11, plantilla M-06). Capa pública: dueño `entorno`. Sin datos de quienes los ven (R4, R5):
  ni demografía ni alcance; solo lo que publica la Biblioteca del anuncio (fechas, gasto en rango,
  plataformas) y un resumen del mensaje escrito por el operador.
- `campana.marca_revision`: marcas de posible desinformación o posible actividad coordinada (RF-M3-05). Solo
  se marca para revisión humana: VETA nunca responde ni interactúa con nada (R6, R7). Privada de la campaña,
  con seguridad por fila forzada (RT-05, ADR-025).
"""

from django.db import models
from django.db.models.functions import Length
from django.db.models.lookups import LessThanOrEqual

from veta.entorno.adaptadores.orm.base import Auditado
from veta.entorno.adaptadores.orm.discurso import Afirmacion, CatalogoDiscurso, _fk
from veta.entorno.dominio.marcas import NOTA_MAXIMA, OBJETOS_MARCA  # qué se puede marcar (sesión 2)


class Sector(CatalogoDiscurso):
    clave = models.TextField(unique=True)
    nombre = models.TextField()
    descripcion = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."sector'
        ordering = ["clave"]
        verbose_name = "sector al que se dirige el discurso"
        verbose_name_plural = "sectores a los que se dirige el discurso"

    def __str__(self) -> str:
        return self.nombre


class AfirmacionSector(Auditado):
    afirmacion = models.ForeignKey(Afirmacion, on_delete=models.CASCADE, related_name="sectores")
    sector = _fk("entorno.Sector")

    class Meta:
        db_table = 'oro"."afirmacion_sector'
        constraints = [
            models.UniqueConstraint(fields=["afirmacion", "sector"], name="afirmacion_sector_unico")
        ]


class AnuncioPolitico(Auditado):
    # Id del anuncio en la Biblioteca de Anuncios de Meta (estable): no se captura dos veces.
    anuncio_id = models.TextField(unique=True)
    actor = _fk("plataforma.Actor")  # contendiente, partido o coalición del catálogo
    anunciante = models.TextField()  # nombre de la página que lo publica
    pagado_por = models.TextField(blank=True, default="")  # leyenda «Pagado por» de la Biblioteca
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True)  # vacía: seguía activo al capturarlo
    gasto_minimo = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    gasto_maximo = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    moneda = models.TextField(default="MXN")
    tema = _fk("entorno.TemaDiscurso", null=True, blank=True)
    resumen = models.TextField()  # resumen del mensaje, escrito por el operador
    url_biblioteca = models.TextField()
    capturado_en = models.DateField()  # lo que mostraba la Biblioteca ese día
    # Linaje (RT-02, RT-16): cada captura es una versión del conjunto «Captura de anuncios» (F-40).
    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")
    capturado_por = models.BigIntegerField(null=True, blank=True)
    vigente = models.BooleanField(default=True)
    notas = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."anuncio_politico'
        ordering = ["-fecha_inicio", "anuncio_id"]
        verbose_name = "anuncio político"
        verbose_name_plural = "anuncios políticos"
        indexes = [models.Index(fields=["actor", "fecha_inicio"], name="anuncio_actor_fecha")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fecha_fin__isnull=True)
                | models.Q(fecha_fin__gte=models.F("fecha_inicio")),
                name="anuncio_fechas_en_orden",
            ),
            models.CheckConstraint(
                condition=(models.Q(gasto_minimo__isnull=True) | models.Q(gasto_minimo__gte=0))
                & (
                    models.Q(gasto_maximo__isnull=True)
                    | models.Q(gasto_minimo__isnull=True)
                    | models.Q(gasto_maximo__gte=models.F("gasto_minimo"))
                ),
                name="anuncio_gasto_en_rango",
            ),
            models.CheckConstraint(
                condition=models.Q(url_biblioteca__startswith="https://"), name="anuncio_url_https"
            ),
            models.CheckConstraint(condition=~models.Q(resumen=""), name="anuncio_con_resumen"),
        ]

    def __str__(self) -> str:
        return f"{self.anuncio_id} ({self.anunciante})"


class AnuncioPlataforma(Auditado):
    anuncio = models.ForeignKey(AnuncioPolitico, on_delete=models.CASCADE, related_name="plataformas")
    plataforma = _fk("plataforma.DomPlataformaAnuncio", db_column="plataforma")

    class Meta:
        db_table = 'oro"."anuncio_plataforma'
        constraints = [
            models.UniqueConstraint(fields=["anuncio", "plataforma"], name="anuncio_plataforma_unica")
        ]


class MarcaRevision(Auditado):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    tipo = _fk("plataforma.DomTipoMarcaRevision", db_column="tipo")
    motivo = _fk("plataforma.DomMotivoMarcaRevision", db_column="motivo")
    estado = _fk("plataforma.DomEstadoMarcaRevision", db_column="estado", default="marcada")
    objeto_tipo = models.TextField()
    objeto_clave = models.TextField()
    # Nota corta del operador: por qué se marcó. Sin datos de personas (R2, R4); la API lo recuerda.
    nota = models.TextField(blank=True, default="")
    marcado_por = models.BigIntegerField(null=True, blank=True)
    revisado_por = models.BigIntegerField(null=True, blank=True)
    revisado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'campana"."marca_revision'
        ordering = ["campana", "-creado_en"]
        verbose_name = "marca de revisión"
        verbose_name_plural = "marcas de revisión"
        constraints = [
            models.UniqueConstraint(
                fields=["campana", "tipo", "objeto_tipo", "objeto_clave"], name="marca_revision_unica"
            ),
            models.CheckConstraint(
                condition=models.Q(objeto_tipo__in=OBJETOS_MARCA), name="marca_objeto_valido"
            ),
            models.CheckConstraint(condition=~models.Q(objeto_clave=""), name="marca_con_objeto"),
            models.CheckConstraint(
                condition=LessThanOrEqual(Length("nota"), NOTA_MAXIMA), name="marca_nota_corta"
            ),
        ]
