"""Hallazgos de una campaña (RF-G-10, RF-G-02): la interpretación, separada de los hechos.

Datos privados de la campaña: todas las tablas llevan `campana_id` y seguridad por fila forzada (RT-05,
ADR-025). Un hallazgo entra en borrador y se rastrea hasta sus hechos por `hallazgo_evidencia`, una
referencia polimórfica (tipo + llave) que un disparador de la base valida: sin evidencia que exista no hay
hallazgo que sostener. Las referencias a actores y temas son llaves a los catálogos públicos; el municipio es
su `cvegeo` (texto, puede ser de otro estado).

E5 (motor de reglas): `clave_regla` identifica a un hallazgo de regla (regla + sujeto) y es única entre los
vigentes de la campaña, así una corrida repetida no duplica; `valores` guarda los textos de la evidencia que
entran en la oración (ninguna regla agrega números); `marcas` hereda las de los datos (por ejemplo,
`estimado`); `caducado_en` y `motivo_caducidad` dicen cuándo y por qué dejó de valer (fecha, reemplazado o
sin sustento). Un disparador impide pasar a `revisado` sin evidencia (R7).

E5, sesión 2: `huella_regla` (corrección y reemplazo sin que la regla los pise) y `campana.nota`, las
notas privadas de la campaña, sueltas o ligadas a un territorio, un actor o un hallazgo (la liga es
polimórfica y la valida la aplicación).
"""

from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import models

from .base import Auditado


def _fk(modelo: str, **kwargs: object) -> Any:
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(modelo, on_delete=models.PROTECT, **kwargs)  # type: ignore[arg-type]


def _campana() -> Any:
    return models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")


class Hallazgo(Auditado):
    campana = _campana()
    hallazgo_id = models.TextField()
    fecha = models.DateField()
    oracion = models.TextField()
    tipo = _fk("plataforma.DomTipoHallazgo", db_column="tipo")
    confianza = _fk("plataforma.DomConfianza", db_column="confianza")
    caducidad = models.DateField()
    evento_caducidad = models.TextField(null=True, blank=True)  # noqa: DJ001
    base_calculo = models.TextField(null=True, blank=True)  # noqa: DJ001
    comparable = models.BooleanField(null=True, blank=True)
    estado = _fk("plataforma.DomEstadoRevision", db_column="estado", default="borrador")
    reemplaza = _fk("hallazgos.Hallazgo", null=True, blank=True)
    origen = _fk("plataforma.DomOrigenRegistro", db_column="origen")
    regla = models.TextField(null=True, blank=True)  # noqa: DJ001
    notas = models.TextField(blank=True, default="")
    # De qué versión del paquete salió (linaje, RT-02); nulo si lo capturó una persona o una regla.
    version = _fk("ingesta.Version", null=True, blank=True)
    revisado_por = models.BigIntegerField(null=True, blank=True)
    revisado_en = models.DateTimeField(null=True, blank=True)
    clave_regla = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = no lo produjo una regla
    valores = models.JSONField(null=True, blank=True)
    marcas = ArrayField(models.TextField(), null=True, blank=True)
    caducado_en = models.DateTimeField(null=True, blank=True)
    motivo_caducidad = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = vigente
    # E5, sesión 2: la huella de lo que dijo la regla. La regla no pisa una corrección o un sustituto
    # mientras diga lo mismo. Nulo = se calcula de lo que dice el propio hallazgo.
    huella_regla = models.TextField(null=True, blank=True)  # noqa: DJ001
    # 8 dic 2026: lo que la bandeja necesita para dibujar la tarjeta de su regla (listas y números). No entra
    # en la huella; una corrida que confirma el hallazgo lo pone al día.
    datos = models.JSONField(default=dict, blank=True)
    # 8 dic 2026: un hallazgo de persona o del paquete no tiene regla que lo vuelva a revisar. Cuando llega
    # información nueva de su actor y tema, o se retira parte de su evidencia, se marca para que una persona
    # decida (R7); mientras tenga la marca no se exporta. Nulo = sin marca.
    atencion = models.TextField(null=True, blank=True)  # noqa: DJ001
    atencion_en = models.DateTimeField(null=True, blank=True)
    atencion_detalle = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'campana"."hallazgo'
        ordering = ["campana", "hallazgo_id"]
        constraints = [
            models.UniqueConstraint(fields=["campana", "hallazgo_id"], name="hallazgo_unico"),
            models.CheckConstraint(
                condition=models.Q(atencion__isnull=True)
                | models.Q(atencion__in=["informacion_nueva", "evidencia_retirada"]),
                name="hallazgo_atencion_valida",
            ),
            models.UniqueConstraint(
                fields=["campana", "clave_regla"],
                condition=models.Q(caducado_en__isnull=True, clave_regla__isnull=False),
                name="hallazgo_regla_vigente",
            ),
            models.CheckConstraint(
                condition=models.Q(motivo_caducidad__isnull=True)
                | models.Q(motivo_caducidad__in=["fecha", "reemplazado", "sin_sustento"]),
                name="hallazgo_motivo_caducidad_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(caducado_en__isnull=True, motivo_caducidad__isnull=True)
                | models.Q(caducado_en__isnull=False, motivo_caducidad__isnull=False),
                name="hallazgo_caducado_con_motivo",
            ),
        ]
        indexes = [models.Index(fields=["campana", "estado"], name="hallazgo_estado")]

    def __str__(self) -> str:
        return self.hallazgo_id


class HallazgoActor(Auditado):
    campana = _campana()
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.CASCADE, related_name="actores")
    actor = _fk("plataforma.Actor")

    class Meta:
        db_table = 'campana"."hallazgo_actor'
        constraints = [models.UniqueConstraint(fields=["hallazgo", "actor"], name="hallazgo_actor_unico")]


class HallazgoTema(Auditado):
    campana = _campana()
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.CASCADE, related_name="temas")
    tema = _fk("entorno.TemaDiscurso")

    class Meta:
        db_table = 'campana"."hallazgo_tema'
        constraints = [models.UniqueConstraint(fields=["hallazgo", "tema"], name="hallazgo_tema_unico")]


class HallazgoMunicipio(Auditado):
    campana = _campana()
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.CASCADE, related_name="municipios")
    cvegeo = models.TextField()

    class Meta:
        db_table = 'campana"."hallazgo_municipio'
        constraints = [
            models.UniqueConstraint(fields=["hallazgo", "cvegeo"], name="hallazgo_municipio_unico")
        ]
        indexes = [models.Index(fields=["campana", "cvegeo"], name="hallazgo_municipio_cvegeo")]


class HallazgoEvidencia(Auditado):
    campana = _campana()
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.CASCADE, related_name="evidencia")
    tipo_evidencia = _fk("plataforma.DomTipoEvidencia", db_column="tipo_evidencia")
    # Llave del hecho en la tabla que dice el tipo; la valida un disparador (referencia polimórfica).
    referencia_id = models.BigIntegerField()
    # El id de negocio con el que se citó (`afirmacion_id`, `resultado_id`…), para leerlo sin unir tablas.
    clave = models.TextField()

    class Meta:
        db_table = 'campana"."hallazgo_evidencia'
        ordering = ["hallazgo", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["hallazgo", "tipo_evidencia", "referencia_id"], name="hallazgo_evidencia_unica"
            )
        ]


class Nota(Auditado):
    campana = _campana()
    texto = models.TextField()
    ligada_tipo = models.TextField(null=True, blank=True)  # noqa: DJ001  territorio · actor · hallazgo
    ligada_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'campana"."nota'
        ordering = ["-creado_en", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ligada_tipo__isnull=True, ligada_id__isnull=True)
                | models.Q(ligada_tipo__in=["territorio", "actor", "hallazgo"], ligada_id__isnull=False),
                name="nota_ligada_valida",
            ),
            models.CheckConstraint(condition=~models.Q(texto=""), name="nota_con_texto"),
        ]
        indexes = [models.Index(fields=["campana", "ligada_tipo", "ligada_id"], name="nota_ligada")]

    def __str__(self) -> str:
        return f"Nota {self.pk}"


class ContrasteRevision(Auditado):
    """E9, sesión 3: lo que el operador decidió sobre un posible contraste (tema y rival frente al candidato).

    Los pares se calculan en el momento; aquí solo queda la decisión con la huella de lo que se vio (la
    evidencia de los dos lados). Con otra huella el par vuelve a la bandeja. Al confirmar, nace un hallazgo
    `contraste` en borrador (origen `persona`), que queda ligado. Sin el texto de la nota del operador.
    """

    campana = _campana()
    tema = _fk("entorno.TemaDiscurso")
    candidato = _fk("plataforma.Actor")
    rival = _fk("plataforma.Actor")
    huella = models.TextField()
    decision = models.TextField()  # confirmado · descartado
    hallazgo = models.ForeignKey(Hallazgo, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        db_table = 'campana"."contraste_revision'
        ordering = ["-creado_en", "-id"]
        verbose_name = "posible contraste revisado"
        verbose_name_plural = "posibles contrastes"
        constraints = [
            models.UniqueConstraint(
                fields=["campana", "tema", "rival", "huella"], name="contraste_revision_unica"
            ),
            models.CheckConstraint(
                condition=models.Q(decision="confirmado", hallazgo__isnull=False)
                | models.Q(decision="descartado", hallazgo__isnull=True),
                name="contraste_revision_decision",
            ),
        ]

    def __str__(self) -> str:
        return f"Contraste {self.pk}"
