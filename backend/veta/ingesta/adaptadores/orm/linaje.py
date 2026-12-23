"""`operacion.linaje` (E6, sesión 3; RT-02, RT-16): qué depende de qué.

Dueño: ingesta (decisión del 6 nov). Cada módulo escribe el linaje de lo que calcula con el servicio de
ingesta (`aplicacion.linaje`); lo publicado en oro se rastrea por su propia `version_id` (decisión del 6 nov:
el linaje se llena solo para lo calculado). `destino_tipo` es el nombre completo de la tabla
(`oro.dato_citable`, `campana.hallazgo`, `operacion.exportacion`…).
"""

from django.db import models


class Linaje(models.Model):
    origen_tipo = models.TextField()
    origen_id = models.BigIntegerField()
    destino_tipo = models.TextField()
    destino_id = models.BigIntegerField()
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'operacion"."linaje'
        ordering = ["origen_tipo", "origen_id", "destino_tipo", "destino_id"]
        indexes = [models.Index(fields=["destino_tipo", "destino_id"], name="linaje_por_destino")]
        constraints = [
            models.UniqueConstraint(
                fields=["origen_tipo", "origen_id", "destino_tipo", "destino_id"], name="linaje_unico"
            ),
            models.CheckConstraint(
                condition=models.Q(origen_tipo__in=["version", "conjunto", "indicador", "fuente"]),
                name="linaje_origen_conocido",
            ),
            models.CheckConstraint(
                condition=models.Q(destino_tipo__regex=r"^[a-z_]+\.[a-z_]+$"), name="linaje_destino_es_tabla"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.origen_tipo}:{self.origen_id} → {self.destino_tipo}:{self.destino_id}"
