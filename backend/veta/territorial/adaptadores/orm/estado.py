"""Oro, estructura sembrada de «Mi estado» (UI-15; RF-M1-15; ADR-043).

Tres tablas que dicen qué se dibuja, no qué vale: `oro.estado_tema` (temas y subtemas), `oro.estado_tarjeta`
(cada gráfica) y `oro.estado_serie` (qué variable de IC-14 va en qué serie y categoría). Las cifras siguen
en `oro.indicador_valor`. Se siembran desde `backend/catalogos/estado/` (comando `cargar_estado`); el
operador puede ocultar un tema o una tarjeta (`visible`) sin tocar la semilla. Son datos públicos, sin
`campana_id` ni seguridad por fila.
"""

from django.db import models

from veta.territorial.dominio.estado import ALTOS, CENTROS, COLORES, EJES, NIVELES, TIPOS

from .base import Auditado
from .indicadores import Ambito, Indicador


class EstadoTema(Auditado):
    """Un tema de la pantalla o, si tiene padre, uno de sus subtemas."""

    clave = models.TextField(unique=True)
    padre = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="subtemas"
    )
    titulo = models.TextField()
    descripcion = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin bajada
    icono = models.TextField()
    ambito = models.ForeignKey(Ambito, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    orden = models.IntegerField()
    visible = models.BooleanField(default=True)
    # Cifra titular del tema en el mosaico de la portada, y la que la suple mientras no tenga dato.
    titular_indicador = models.ForeignKey(
        Indicador, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    titular_etiqueta = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin titular
    reserva_indicador = models.ForeignKey(
        Indicador, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    reserva_etiqueta = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin reserva
    # E13, sesión 6: claves de las tarjetas (separadas por «;») cuyas oraciones forman el resumen del tema.
    resumen = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."estado_tema'
        ordering = ["orden", "clave"]
        verbose_name = "tema de Mi estado"
        verbose_name_plural = "temas de Mi estado"

    def __str__(self) -> str:
        return self.titulo


class EstadoTarjeta(Auditado):
    subtema = models.ForeignKey(EstadoTema, on_delete=models.PROTECT, related_name="tarjetas")
    clave = models.TextField(unique=True)
    titulo = models.TextField()
    subtitulo = models.TextField()
    tipo = models.TextField()
    eje = models.TextField()
    color = models.TextField()
    unidad = models.TextField()  # texto que se muestra junto a la cifra («%», «miles», «carpetas»)
    ancho = models.IntegerField()
    alto = models.TextField()
    nivel = models.TextField()
    centro = models.TextField(null=True, blank=True)  # noqa: DJ001  solo en donas
    maximo = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    nota = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = sin nota
    # Por qué todavía no hay dato (R11): se muestra en la tarjeta vacía, «En espera de su fuente».
    motivo_sin_dato = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = no hace falta
    orden = models.IntegerField()
    visible = models.BooleanField(default=True)
    # E13, sesión 6: plantilla de su oración (vacía = sin oración; `dominio/lecturas_estado.py`), si la
    # lectura se ve en la tarjeta (cifra clave al lado de la gráfica) y qué abre «Ver en el mapa».
    plantilla = models.TextField(blank=True, default="")
    con_lectura = models.BooleanField(default=False)
    mapa_indicador = models.ForeignKey(
        Indicador, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        db_table = 'oro"."estado_tarjeta'
        ordering = ["subtema__orden", "orden", "clave"]
        verbose_name = "tarjeta de Mi estado"
        verbose_name_plural = "tarjetas de Mi estado"
        constraints = [
            models.CheckConstraint(condition=models.Q(tipo__in=TIPOS), name="estado_tarjeta_tipo_valido"),
            models.CheckConstraint(condition=models.Q(eje__in=EJES), name="estado_tarjeta_eje_valido"),
            models.CheckConstraint(condition=models.Q(color__in=COLORES), name="estado_tarjeta_color_valido"),
            models.CheckConstraint(
                condition=models.Q(alto__in=tuple(ALTOS)), name="estado_tarjeta_alto_valido"
            ),
            models.CheckConstraint(condition=models.Q(nivel__in=NIVELES), name="estado_tarjeta_nivel_valido"),
            models.CheckConstraint(
                condition=models.Q(centro__isnull=True) | models.Q(centro__in=CENTROS),
                name="estado_tarjeta_centro_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(ancho__gte=3, ancho__lte=12), name="estado_tarjeta_ancho_valido"
            ),
        ]

    def __str__(self) -> str:
        return self.titulo


class EstadoSerie(Auditado):
    """Una variable de IC-14 dentro de una tarjeta. `categoria` va vacía cuando el eje es el periodo."""

    tarjeta = models.ForeignKey(EstadoTarjeta, on_delete=models.CASCADE, related_name="series")
    orden = models.IntegerField()
    serie = models.TextField()
    categoria = models.TextField(blank=True, default="")
    indicador = models.ForeignKey(Indicador, on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'oro"."estado_serie'
        ordering = ["tarjeta", "orden"]
        verbose_name = "serie de Mi estado"
        verbose_name_plural = "series de Mi estado"
        constraints = [
            models.UniqueConstraint(fields=["tarjeta", "serie", "categoria"], name="estado_serie_unica"),
            models.UniqueConstraint(fields=["tarjeta", "orden"], name="estado_serie_orden_unico"),
        ]

    def __str__(self) -> str:
        return f"{self.tarjeta_id} {self.serie} {self.categoria}".strip()


class EstadoLectura(Auditado):
    """Una oración de lectura (E13, sesión 6): el resumen de un tema o la cifra clave y la lectura de una
    tarjeta, para un periodo. La arma una plantilla con los datos de oro; solo se muestra revisada y vigente.
    Al llegar datos nuevos la anterior deja de ser vigente (queda el rastro) y la nueva espera revisión."""

    tema = models.ForeignKey(
        EstadoTema, on_delete=models.CASCADE, null=True, blank=True, related_name="lecturas"
    )
    tarjeta = models.ForeignKey(
        EstadoTarjeta, on_delete=models.CASCADE, null=True, blank=True, related_name="lecturas"
    )
    cvegeo = models.TextField()  # la entidad de la que habla
    periodo = models.TextField()
    cifra = models.DecimalField(max_digits=38, decimal_places=12, null=True, blank=True)
    cifra_texto = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo en el resumen de un tema
    etiqueta = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo en el resumen de un tema
    texto_generado = models.TextField()
    texto = models.TextField()  # el generado o la redacción del operador (sin números nuevos)
    valores = models.JSONField(default=dict)  # de qué textos sale cada número (R11)
    revisada_por = models.BigIntegerField(null=True, blank=True)
    revisada_en = models.DateTimeField(null=True, blank=True)
    vigente = models.BooleanField(default=True)

    class Meta:
        db_table = 'oro"."estado_lectura'
        ordering = ["-vigente", "revisada_en", "tema", "tarjeta"]
        verbose_name = "oración de lectura de Mi estado"
        verbose_name_plural = "oraciones de lectura de Mi estado"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tema__isnull=False, tarjeta__isnull=True)
                | models.Q(tema__isnull=True, tarjeta__isnull=False),
                name="estado_lectura_de_tema_o_tarjeta",
            ),
            models.UniqueConstraint(
                fields=["tema", "cvegeo"],
                condition=models.Q(vigente=True, tema__isnull=False),
                name="estado_lectura_tema_vigente_unica",
            ),
            models.UniqueConstraint(
                fields=["tarjeta", "cvegeo"],
                condition=models.Q(vigente=True, tarjeta__isnull=False),
                name="estado_lectura_tarjeta_vigente_unica",
            ),
        ]

    @property
    def revisada(self) -> bool:
        return self.revisada_en is not None

    def __str__(self) -> str:
        return self.texto
