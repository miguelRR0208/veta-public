"""Columnas de auditoría comunes de las tablas de entregables (convención del modelo de datos)."""

from django.db import models


class Auditado(models.Model):
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.BigIntegerField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    actualizado_por = models.BigIntegerField(null=True, blank=True)

    class Meta:
        abstract = True
