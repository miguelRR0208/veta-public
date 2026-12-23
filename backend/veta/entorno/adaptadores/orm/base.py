"""Columnas de auditoría de las tablas escribibles de entorno (convención del modelo de datos).

Es la misma convención que la de plataforma; se repite aquí porque un módulo no importa los adaptadores
de otro (reglas de la arquitectura, import-linter).
"""

from django.db import models


class Auditado(models.Model):
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.BigIntegerField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    actualizado_por = models.BigIntegerField(null=True, blank=True)

    class Meta:
        abstract = True
