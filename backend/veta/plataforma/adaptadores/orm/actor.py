"""oro.actor y oro.actor_vinculo: catálogo de actores del discurso y sus alianzas (E2).

Capa pública compartida (sin campana_id): quién es una persona o un partido no depende de la campaña. El papel
de cada actor en una campaña (candidato, rival, referente) vive en campana.campana_actor, con seguridad por
fila. Nada se borra: retirar es poner `activo` en falso.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado
from .catalogos import DomTipoActor, DomTipoVinculo


class Actor(Auditado):
    clave = models.TextField(unique=True)
    nombre = models.TextField()
    tipo = models.ForeignKey(DomTipoActor, on_delete=models.PROTECT, db_column="tipo")
    # Expresiones regulares para detectar menciones (del prototipo); se usan desde E9.
    patrones_busqueda = ArrayField(models.TextField(), default=list, blank=True)
    activo = models.BooleanField(default=True)
    notas = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."actor'
        verbose_name = "actor"
        verbose_name_plural = "actores"
        ordering = ["clave"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.clave})"


class ActorVinculo(Auditado):
    """`actor` es `tipo` de `vinculado` entre `desde` y `hasta` (sin fecha = sin límite)."""

    actor = models.ForeignKey(Actor, on_delete=models.PROTECT, related_name="vinculos")
    vinculado = models.ForeignKey(Actor, on_delete=models.PROTECT, related_name="vinculados_por")
    tipo = models.ForeignKey(DomTipoVinculo, on_delete=models.PROTECT, db_column="tipo")
    desde = models.DateField(null=True, blank=True)
    hasta = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'oro"."actor_vinculo'
        verbose_name = "vínculo entre actores"
        verbose_name_plural = "vínculos entre actores (alianzas)"
        ordering = ["actor", "tipo", "desde"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(actor=models.F("vinculado")), name="vinculo_no_consigo_mismo"
            ),
            models.CheckConstraint(
                condition=models.Q(desde__isnull=True)
                | models.Q(hasta__isnull=True)
                | models.Q(hasta__gte=models.F("desde")),
                name="vinculo_fin_despues_del_inicio",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.actor_id} {self.tipo_id} {self.vinculado_id}"
