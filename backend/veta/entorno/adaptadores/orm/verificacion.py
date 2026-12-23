"""Configuración del verificador de cifras y de las series de encuestas (E8). Capa pública (sin campaña):
describe cómo se compara un dato público con otro, no una interpretación. Se siembra desde
`catalogos/discurso/` y se edita en el panel (nada fijo en el código).

- `oro.cifra_indicador`: qué indicador oficial corresponde a cada dato que citan los actores (o ninguno, con
  su motivo), en qué territorio, cómo se arma el valor oficial, el factor de unidad y la tolerancia.
- `oro.periodo_nombrado`: periodos que los actores citan por su nombre («administración estatal»).
- `oro.escenario_encuesta`: nombre legible de cada escenario; la clave es la del paquete o la captura y los
  escenarios nunca se mezclan.
- `oro.metrica_serie`: grupo de cada métrica en la tendencia (candidato, partido, opinión u otra).
- `oro.postulacion_encuesta` (sesión 9): partido o coalición con que la encuesta plantea a un candidato.
"""

from django.db import models

from veta.entorno.adaptadores.orm.base import Auditado


def _fk(modelo: str, **kwargs: object) -> models.ForeignKey:  # type: ignore[type-arg]
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(modelo, on_delete=models.PROTECT, **kwargs)  # type: ignore[arg-type]


class CifraIndicador(Auditado):
    indicador_texto = models.TextField(unique=True)
    indicador = _fk("territorial.Indicador", null=True, blank=True)
    motivo = _fk("plataforma.DomMotivoNoComparable", db_column="motivo", null=True, blank=True)
    territorio = models.TextField(null=True, blank=True)  # noqa: DJ001  cvegeo («32» = estado)
    agregacion = _fk("plataforma.DomAgregacionCifra", db_column="agregacion", default="unico")
    factor = models.DecimalField(max_digits=18, decimal_places=6, default=1)
    tolerancia_relativa = models.DecimalField(max_digits=8, decimal_places=4, default=0)
    tolerancia_absoluta = models.DecimalField(max_digits=18, decimal_places=6, default=0)
    nota = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."cifra_indicador'
        ordering = ["indicador_texto"]
        verbose_name = "liga de cifra citada con su indicador"
        verbose_name_plural = "ligas de cifras citadas con su indicador"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(indicador__isnull=False) | models.Q(motivo__isnull=False),
                name="cifra_indicador_o_motivo",
            ),
            models.CheckConstraint(
                condition=models.Q(tolerancia_relativa__gte=0) & models.Q(tolerancia_absoluta__gte=0),
                name="cifra_indicador_tolerancia_positiva",
            ),
        ]

    def __str__(self) -> str:
        return self.indicador_texto


class PeriodoNombrado(Auditado):
    nombre = models.TextField(unique=True)
    inicio = models.DateField()
    fin = models.DateField(null=True, blank=True)  # sin fin: llega a la fecha de la cita
    nota = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."periodo_nombrado'
        ordering = ["nombre"]
        verbose_name = "periodo con nombre"
        verbose_name_plural = "periodos con nombre"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fin__isnull=True) | models.Q(fin__gte=models.F("inicio")),
                name="periodo_nombrado_en_orden",
            )
        ]

    def __str__(self) -> str:
        return self.nombre


class EscenarioEncuesta(Auditado):
    clave = models.TextField(unique=True)
    nombre = models.TextField()
    nota = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."escenario_encuesta'
        ordering = ["clave"]
        verbose_name = "escenario de encuesta"
        verbose_name_plural = "escenarios de encuesta"

    def __str__(self) -> str:
        return self.nombre


class PostulacionEncuesta(Auditado):
    """Sesión 9 de E8: con qué partido o coalición plantea la encuesta a un candidato en un escenario. Sin
    fila, la encuesta no lo dice y el candidato se compara contra su partido. Aparte de los resultados para
    que un paquete nuevo no la borre; la captura de VETA la escribe y el panel la edita."""

    encuesta = models.ForeignKey("entorno.Encuesta", on_delete=models.CASCADE, related_name="postulaciones")
    escenario = models.TextField()
    actor = _fk("plataforma.Actor", limit_choices_to={"tipo_id": "contendiente"})
    postulado_por = _fk("plataforma.Actor", limit_choices_to={"tipo_id": "partido_coalicion"})
    nota = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."postulacion_encuesta'
        ordering = ["encuesta", "escenario", "actor"]
        verbose_name = "postulación en una encuesta"
        verbose_name_plural = "postulaciones en encuestas"
        constraints = [
            models.UniqueConstraint(
                fields=["encuesta", "escenario", "actor"], name="postulacion_encuesta_unica"
            )
        ]

    def __str__(self) -> str:
        return f"{self.encuesta_id} · {self.escenario} · {self.actor_id}"


class MetricaSerie(Auditado):
    metrica = models.OneToOneField(
        "plataforma.DomMetricaEncuesta", on_delete=models.PROTECT, db_column="metrica", related_name="+"
    )
    grupo = _fk("plataforma.DomGrupoMetrica", db_column="grupo")

    class Meta:
        db_table = 'oro"."metrica_serie'
        ordering = ["metrica"]
        verbose_name = "grupo de métrica en la tendencia"
        verbose_name_plural = "grupos de métrica en la tendencia"
