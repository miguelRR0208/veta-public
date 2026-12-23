"""campana.campana y campana.miembro (RF-G-01, RF-G-02, RT-05). Diccionario de datos, esquema campana.

Notas:
- E2: candidato_actor y partido_actor son llaves foráneas reales a oro.actor (ADR-035; mismo módulo). Son
  obligatorias para campañas nuevas (lo exige el caso de uso crear_campana), pero la columna admite nulo
  porque la campaña de demostración de E0/E1 se creó antes de que existiera el catálogo de actores.
- cve_ent apunta a oro.entidad (territorial, E1). La restricción la agrega una migración de territorial
  (ADR-035): aquí es texto.
"""

from django.conf import settings
from django.db import connection, models

from .actor import Actor
from .base import Auditado
from .catalogos import DomCargo, DomEstadoCampana, DomEtapaCampana, DomRolActor, DomRolUsuario


class Campana(Auditado):
    nombre = models.TextField()
    candidato_actor = models.ForeignKey(
        Actor, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    partido_actor = models.ForeignKey(
        Actor, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    cargo = models.ForeignKey(DomCargo, on_delete=models.PROTECT, db_column="cargo")
    cve_ent = models.TextField()
    # Nulo (no texto vacío) en cargos estatales, como el diccionario; la exclusividad lo trata como valor.
    demarcacion_clave = models.TextField(null=True, blank=True)  # noqa: DJ001
    anio_eleccion = models.IntegerField()
    etapa = models.ForeignKey(DomEtapaCampana, on_delete=models.PROTECT, db_column="etapa")
    estado = models.ForeignKey(DomEstadoCampana, on_delete=models.PROTECT, db_column="estado")
    inicio_contrato = models.DateField(null=True, blank=True)
    fin_contrato = models.DateField(null=True, blank=True)
    plazo_retencion_dias = models.IntegerField(null=True, blank=True)
    # Los hallazgos del paquete son una interpretación: solo entran solos a la campaña que lo pide.
    recibe_hallazgos_del_paquete = models.BooleanField(default=False)

    class Meta:
        db_table = 'campana"."campana'
        verbose_name = "campaña"
        verbose_name_plural = "campañas"
        constraints = [
            # Exclusividad por elección: una sola campaña activa por cargo, entidad, demarcación y año.
            # La restricción ve todas las filas aunque la seguridad por fila oculte las de otras campañas.
            models.UniqueConstraint(
                fields=["cargo", "cve_ent", "demarcacion_clave", "anio_eleccion"],
                condition=models.Q(estado="activa"),
                nulls_distinct=False,
                name="campana_exclusividad_activa",
            ),
            models.CheckConstraint(
                condition=models.Q(plazo_retencion_dias__isnull=True) | models.Q(plazo_retencion_dias__gte=0),
                name="campana_plazo_retencion_no_negativo",
            ),
        ]

    def __str__(self) -> str:
        return self.nombre


class Miembro(Auditado):
    campana = models.ForeignKey(Campana, on_delete=models.CASCADE, related_name="miembros")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="membresias")
    rol = models.ForeignKey(DomRolUsuario, on_delete=models.PROTECT, db_column="rol")
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = 'campana"."miembro'
        verbose_name = "miembro"
        verbose_name_plural = "miembros"
        constraints = [
            models.UniqueConstraint(fields=["campana", "usuario"], name="miembro_unico_por_campana"),
        ]

    def __str__(self) -> str:
        return f"{self.usuario_id} en {self.campana_id}"


class CampanaActor(Auditado):
    """Papel de un actor en esta campaña (D-27). Retirar a un rival de la campaña es `activo = false`: el
    actor sigue en el catálogo general y en las demás campañas."""

    campana = models.ForeignKey(Campana, on_delete=models.CASCADE, related_name="actores")
    actor = models.ForeignKey(Actor, on_delete=models.PROTECT, related_name="+")
    rol = models.ForeignKey(DomRolActor, on_delete=models.PROTECT, db_column="rol")
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = 'campana"."campana_actor'
        verbose_name = "actor de la campaña"
        verbose_name_plural = "actores de la campaña"
        constraints = [
            models.UniqueConstraint(fields=["campana", "actor"], name="campana_actor_unico"),
            # Un solo candidato activo por campaña.
            models.UniqueConstraint(
                fields=["campana"],
                condition=models.Q(rol="candidato", activo=True),
                name="campana_un_candidato_activo",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.actor_id} en {self.campana_id} ({self.rol_id})"


def reservar_id_campana() -> int:
    """Reserva el id de una campaña nueva antes de insertarla.

    La política de campana.campana solo deja escribir (y devolver con RETURNING) la campaña del contexto,
    así que el id se conoce antes: se reserva, se fija el contexto con él y luego se inserta.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval(pg_get_serial_sequence('campana.campana', 'id'))")
        fila = cursor.fetchone()
    return int(fila[0])
