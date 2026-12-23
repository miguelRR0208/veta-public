"""Eventos y giras (tabla 6 del contrato, IC-16): hechos públicos sobre apariciones de actores públicos.

Capa pública compartida (sin `campana_id`). El historial de giras de una campaña se reconstruye de aquí
(RF-M2-01). Cada evento lleva la versión de bronce que lo trajo y la primera que lo trajo, y `vigente =
false` si un paquete nuevo ya no lo trae; nunca se borra. El documento que lo respalda se guarda por su
`doc_id` (texto) y se une con `oro.documento` al leer: `gira` no depende de las tablas de `entorno`. El
municipio es su `cvegeo` (texto), que puede ser de otro estado.
"""

from typing import Any

from django.db import models

from .base import Auditado


def _fk(modelo: str, **kwargs: object) -> Any:
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(modelo, on_delete=models.PROTECT, **kwargs)  # type: ignore[arg-type]


class Evento(Auditado):
    evento_id = models.TextField(unique=True)
    actor = _fk("plataforma.Actor")
    fecha = models.DateField()
    # Verdadero cuando la fecha es la de la nota o el video que informa del evento, no la del evento (R11).
    fecha_es_publicacion = models.BooleanField()
    cvegeo = models.TextField(null=True, blank=True)  # noqa: DJ001
    localidad = models.TextField(null=True, blank=True)  # noqa: DJ001  texto libre; no se liga al ITER
    tipo = _fk("plataforma.DomTipoEvento", db_column="tipo")
    doc_id = models.TextField()
    notas = models.TextField(blank=True, default="")
    version = _fk("ingesta.Version")
    primera_version = _fk("ingesta.Version")
    vigente = models.BooleanField(default=True)
    # E11: `importado` si viene del paquete del prototipo, `persona` si lo registró el operador en VETA.
    # La importación del paquete solo sincroniza (y retira) lo importado (riesgo anotado en E10).
    origen_registro = _fk("plataforma.DomOrigenRegistro", db_column="origen_registro", default="importado")
    capturado_por = models.BigIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'oro"."evento'
        ordering = ["-fecha", "evento_id"]
        indexes = [
            models.Index(fields=["cvegeo", "fecha"], name="evento_municipio_fecha"),
            models.Index(fields=["actor", "fecha"], name="evento_actor_fecha"),
        ]


class EventoActor(Auditado):
    """Con quién estuvo: solo actores del catálogo (partidos, contendientes, referentes)."""

    evento = models.ForeignKey(Evento, on_delete=models.CASCADE, related_name="con")
    actor = _fk("plataforma.Actor")

    class Meta:
        db_table = 'oro"."evento_actor'
        constraints = [models.UniqueConstraint(fields=["evento", "actor"], name="evento_actor_unico")]


class EventoCambio(Auditado):
    """El valor anterior de un evento que un paquete nuevo corrigió (linaje de las dos versiones)."""

    clave = models.TextField()
    version = _fk("ingesta.Version")
    antes = models.JSONField()
    despues = models.JSONField()

    class Meta:
        db_table = 'oro"."evento_cambio'
        ordering = ["-id"]
        indexes = [models.Index(fields=["clave"], name="evento_cambio_clave")]
