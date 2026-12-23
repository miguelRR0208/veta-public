"""Piezas comunes del ORM: columnas de auditoría y catálogos cerrados.

Convenciones del modelo de datos:
- Toda tabla escribible lleva creado_en, creado_por, actualizado_en y actualizado_por.
- Los catálogos cerrados (D-01 a D-30) son tablas con llave de texto, no enum, para agregar valores sin
  migrar. Una tabla por dominio en el esquema `oro`; dueño: plataforma (decisión del 2 nov 2026).
  Se siembran con el comando idempotente `cargar_catalogos`.
"""

from django.db import models


class Auditado(models.Model):
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.BigIntegerField(null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    actualizado_por = models.BigIntegerField(null=True, blank=True)

    class Meta:
        abstract = True


class Catalogo(models.Model):
    clave = models.TextField(primary_key=True)
    nombre = models.TextField()
    orden = models.IntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["orden", "clave"]

    def __str__(self) -> str:
        return self.nombre
