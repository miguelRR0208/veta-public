"""Tablas de la captura de encuestas (E8, sesión 4).

- `oro.casa_encuestadora`: catálogo editable (semilla `casas_encuestadoras.csv` y panel). Su clave corta da
  la clave de la encuesta (`enc_<casa>_<mes><aa>`); sus nombres y alias los usa el detector de posibles
  encuestas.
- `plata.posible_encuesta`: la bandeja. Una nota de plata que parece difundir una encuesta, con lo que la
  hizo sospechosa (términos, casas y cuántos porcentajes) y lo que decidió el operador. Un texto entra una
  sola vez.
"""

from django.db import models

from veta.entorno.adaptadores.orm.base import Auditado

ESTADOS_POSIBLE = ["pendiente", "capturada", "ya_registrada", "descartada"]


class CasaEncuestadora(Auditado):
    clave = models.TextField(unique=True)
    nombre = models.TextField(unique=True)
    alias = models.JSONField(default=list, blank=True)  # otros nombres con que aparece en la prensa

    class Meta:
        db_table = 'oro"."casa_encuestadora'
        ordering = ["nombre"]
        verbose_name = "casa encuestadora"
        verbose_name_plural = "casas encuestadoras"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(clave__regex=r"^[a-z0-9]+$"), name="casa_encuestadora_clave"
            )
        ]

    def __str__(self) -> str:
        return self.nombre


class PosibleEncuesta(Auditado):
    documento_texto = models.OneToOneField(
        "entorno.DocumentoTexto", on_delete=models.PROTECT, related_name="posible_encuesta"
    )
    terminos = models.JSONField(default=list)
    casas = models.JSONField(default=list)  # claves de `oro.casa_encuestadora`
    porcentajes = models.IntegerField()
    estado = models.TextField(default="pendiente")
    encuesta = models.ForeignKey(
        "entorno.Encuesta", on_delete=models.PROTECT, null=True, blank=True, related_name="posibles"
    )
    motivo_descarte = models.TextField(blank=True, default="")
    revisado_por = models.BigIntegerField(null=True, blank=True)
    revisado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'plata"."posible_encuesta'
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(estado__in=ESTADOS_POSIBLE), name="posible_encuesta_estado"
            ),
            models.CheckConstraint(
                condition=~models.Q(estado__in=["capturada", "ya_registrada"])
                | models.Q(encuesta__isnull=False),
                name="posible_encuesta_ligada",
            ),
            models.CheckConstraint(
                condition=~models.Q(estado="descartada") | ~models.Q(motivo_descarte=""),
                name="posible_encuesta_motivo",
            ),
            models.CheckConstraint(
                condition=models.Q(porcentajes__gte=0), name="posible_encuesta_porcentajes"
            ),
        ]
