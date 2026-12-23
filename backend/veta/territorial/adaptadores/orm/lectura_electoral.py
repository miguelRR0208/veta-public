"""Lectura electoral (ADR-014): resultados por territorio ya repartidos, para la API y la pantalla UI-06.

`lectura.resultado_territorio` es una tabla que llena el caso de uso `actualizar_resultados` (el reparto de
ADR-017 vive en el dominio, no en SQL). Una fila por elección, nivel (estado, municipio, distrito o sección) y
clave (cvegeo, número de distrito o número de sección). `votos` y `porcentajes` son texto decimal exacto a
seis decimales, por partido (repartido) y por columna del acta que no se reparte (independientes, no
registrados, nulos). `estimado` = sección de 2021 ligada por número al marco provisional (ADR-027).

Las vistas `lectura.fuerza_territorial` (porcentaje de cada partido por municipio y elección) y
`lectura.geometria_electoral` (secciones simplificadas y distritos locales como unión de secciones) se
crean en SQL en la migración.
"""

from django.db import models


class ResultadoTerritorio(models.Model):
    eleccion = models.ForeignKey("territorial.Eleccion", on_delete=models.CASCADE, related_name="+")
    nivel = models.TextField()
    clave = models.TextField()
    municipio = models.TextField(null=True, blank=True)  # noqa: DJ001  solo en el nivel de sección
    estimado = models.BooleanField(default=False)
    total_votos = models.IntegerField()  # suma de los totales publicados de las casillas que cuentan
    votacion_total = models.DecimalField(max_digits=16, decimal_places=6)
    participacion = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    lista_nominal = models.IntegerField(
        null=True, blank=True
    )  # la de la jornada, de las casillas con lista (C-23)
    casillas = models.IntegerField()
    anuladas = models.IntegerField()
    actas_rp = models.IntegerField()
    marcadas = models.IntegerField()
    votos = models.JSONField()
    porcentajes = models.JSONField()
    primero = models.TextField(null=True, blank=True)  # noqa: DJ001  sin votos
    segundo = models.TextField(null=True, blank=True)  # noqa: DJ001  sin votos o un solo contendiente
    margen = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    calculado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'lectura"."resultado_territorio'
        ordering = ["eleccion", "nivel", "clave"]
        constraints = [
            models.UniqueConstraint(fields=["eleccion", "nivel", "clave"], name="resultado_territorio_unico"),
            models.CheckConstraint(
                condition=models.Q(nivel__in=["estado", "municipio", "distrito", "seccion"]),
                name="resultado_territorio_nivel",
            ),
        ]
        indexes = [models.Index(fields=["eleccion", "nivel", "municipio"], name="resultado_por_municipio")]

    def __str__(self) -> str:
        return f"{self.eleccion_id} {self.nivel} {self.clave}"
