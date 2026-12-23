"""Columnas de auditoría de las tablas escribibles de territorial (convención del modelo de datos).

Se repite la convención de plataforma porque un módulo no importa los adaptadores de otro.
"""

from django.db import models


class Auditado(models.Model):
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.BigIntegerField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    actualizado_por = models.BigIntegerField(null=True, blank=True)

    class Meta:
        abstract = True
