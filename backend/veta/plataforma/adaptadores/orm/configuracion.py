"""campana.parametros: parámetros de cálculo por campaña, versionados (RF-G-05, ADR-017, ADR-024).

Cada cambio inserta una fila; la vigente es la de id más alto de la campaña (las anteriores son el
historial). Los valores por segmento y por cobertura van en jsonb con los decimales como texto, para no
perder exactitud. Datos privados de la campaña: seguridad por fila forzada (RT-05, ADR-025).
"""

from decimal import Decimal
from typing import Any

from django.db import models

from veta.plataforma.dominio.configuracion import TEMAS_EXCLUIDOS_VACIO, Parametros
from veta.plataforma.puertos.configuracion import CampanaParaCalculo

from .base import Auditado
from .campana import Campana, CampanaActor


def _temas_excluidos() -> list[str]:
    return list(TEMAS_EXCLUIDOS_VACIO)


class ParametrosCampana(Auditado):
    campana = models.ForeignKey("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    vigente_desde = models.DateTimeField(auto_now_add=True)
    margen_disputa = models.DecimalField(max_digits=6, decimal_places=3)
    peso_oportunidad = models.DecimalField(max_digits=6, decimal_places=3)
    peso_electoral = models.DecimalField(max_digits=6, decimal_places=3)
    peso_necesidad = models.DecimalField(max_digits=6, decimal_places=3)
    peso_atencion = models.DecimalField(max_digits=6, decimal_places=3)
    valor_segmento = models.JSONField()
    valor_atencion = models.JSONField()
    reparto_combinaciones = models.TextField()
    ventana_atencion_dias = models.IntegerField()
    temas_afinidad = models.IntegerField()
    umbral_debilidad = models.IntegerField()
    lugares_extremos = models.IntegerField()
    percentil_cambio = models.DecimalField(max_digits=6, decimal_places=3)
    minimo_documentos_cobertura = models.IntegerField(default=20)
    ventana_discurso_dias = models.IntegerField(default=90)
    minimo_afirmaciones_tema = models.IntegerField(default=3)
    minimo_documentos_comparable = models.IntegerField(default=20)
    dias_caducidad_datos = models.IntegerField(default=180)
    dias_caducidad_discurso = models.IntegerField(default=30)
    color_marca = models.TextField(null=True, blank=True)  # noqa: DJ001  vacío = color de VETA
    # E5, sesión 3 (L-05): veda de encuestas en los entregables; sin jornada no hay veda.
    fecha_jornada = models.DateField(null=True, blank=True)
    dias_veda = models.IntegerField(default=3)
    # E9, sesión 1: conversación del Módulo 3 (ADR-019; decisiones del 11 nov).
    umbral_alerta = models.DecimalField(max_digits=6, decimal_places=3, default=Decimal("2"))
    ventana_alerta_semanas = models.IntegerField(default=2)
    minimo_alerta = models.IntegerField(default=3)
    semanas_alerta_municipio = models.IntegerField(default=4)
    dias_ataque_nuevo = models.IntegerField(default=90)
    minimo_medios_coordinados = models.IntegerField(default=3)
    dias_coordinacion = models.IntegerField(default=2)
    minimo_encuadre = models.IntegerField(default=2)
    temas_excluidos_vacio = models.JSONField(default=_temas_excluidos)
    # E11 (decisiones del 12 nov): quejas publicadas, prioritarios y demanda.
    peso_quejas = models.DecimalField(max_digits=6, decimal_places=3, default=Decimal("0"))
    prioritarios_n = models.IntegerField(default=10)
    meses_demanda = models.IntegerField(default=12)
    minimo_documentos_dolor = models.IntegerField(default=3)

    class Meta:
        db_table = 'campana"."parametros'
        ordering = ["campana", "-id"]
        verbose_name = "parámetros de la campaña"
        verbose_name_plural = "parámetros de la campaña (versiones)"
        indexes = [models.Index(fields=["campana", "-id"], name="parametros_vigentes")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(reparto_combinaciones__in=["proporcional", "iguales"]),
                name="parametros_reparto_valido",
            ),
            models.CheckConstraint(condition=models.Q(dias_veda__gte=0), name="parametros_dias_veda"),
            models.CheckConstraint(
                condition=models.Q(
                    umbral_alerta__gt=0,
                    ventana_alerta_semanas__gte=1,
                    minimo_alerta__gte=0,
                    semanas_alerta_municipio__gte=1,
                    dias_ataque_nuevo__gte=1,
                    minimo_medios_coordinados__gte=2,
                    dias_coordinacion__gte=0,
                    minimo_encuadre__gte=2,
                ),
                name="parametros_conversacion",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    peso_oportunidad__gte=0,
                    peso_electoral__gte=0,
                    peso_necesidad__gte=0,
                    peso_atencion__gte=0,
                    peso_quejas__gte=0,
                ),
                name="parametros_pesos_no_negativos",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    prioritarios_n__gte=1, meses_demanda__gte=0, minimo_documentos_dolor__gte=1
                ),
                name="parametros_gira_demanda",
            ),
        ]

    def __str__(self) -> str:
        return f"Versión {self.pk} de la campaña {self.campana_id}"

    def a_dominio(self) -> Parametros:
        return Parametros(
            margen_disputa=self.margen_disputa,
            peso_oportunidad=self.peso_oportunidad,
            peso_electoral=self.peso_electoral,
            peso_necesidad=self.peso_necesidad,
            peso_atencion=self.peso_atencion,
            valor_segmento={k: Decimal(v) for k, v in self.valor_segmento.items()},
            valor_atencion={k: Decimal(v) for k, v in self.valor_atencion.items()},
            reparto_combinaciones=self.reparto_combinaciones,
            ventana_atencion_dias=self.ventana_atencion_dias,
            temas_afinidad=self.temas_afinidad,
            umbral_debilidad=self.umbral_debilidad,
            lugares_extremos=self.lugares_extremos,
            percentil_cambio=self.percentil_cambio,
            minimo_documentos_cobertura=self.minimo_documentos_cobertura,
            ventana_discurso_dias=self.ventana_discurso_dias,
            minimo_afirmaciones_tema=self.minimo_afirmaciones_tema,
            minimo_documentos_comparable=self.minimo_documentos_comparable,
            dias_caducidad_datos=self.dias_caducidad_datos,
            dias_caducidad_discurso=self.dias_caducidad_discurso,
            color_marca=self.color_marca,
            fecha_jornada=self.fecha_jornada,
            dias_veda=self.dias_veda,
            umbral_alerta=self.umbral_alerta,
            ventana_alerta_semanas=self.ventana_alerta_semanas,
            minimo_alerta=self.minimo_alerta,
            semanas_alerta_municipio=self.semanas_alerta_municipio,
            dias_ataque_nuevo=self.dias_ataque_nuevo,
            minimo_medios_coordinados=self.minimo_medios_coordinados,
            dias_coordinacion=self.dias_coordinacion,
            minimo_encuadre=self.minimo_encuadre,
            temas_excluidos_vacio=tuple(self.temas_excluidos_vacio),
            peso_quejas=self.peso_quejas,
            prioritarios_n=self.prioritarios_n,
            meses_demanda=self.meses_demanda,
            minimo_documentos_dolor=self.minimo_documentos_dolor,
        )


def _columnas(p: Parametros) -> dict[str, Any]:
    datos = p.como_dict()
    return {
        **{k: Decimal(datos[k]) for k in ("margen_disputa", "percentil_cambio")},
        **{
            k: Decimal(datos[k])
            for k in ("peso_oportunidad", "peso_electoral", "peso_necesidad", "peso_atencion", "peso_quejas")
        },
        "valor_segmento": datos["valor_segmento"],
        "valor_atencion": datos["valor_atencion"],
        "reparto_combinaciones": p.reparto_combinaciones,
        "ventana_atencion_dias": p.ventana_atencion_dias,
        "temas_afinidad": p.temas_afinidad,
        "umbral_debilidad": p.umbral_debilidad,
        "lugares_extremos": p.lugares_extremos,
        "minimo_documentos_cobertura": p.minimo_documentos_cobertura,
        "ventana_discurso_dias": p.ventana_discurso_dias,
        "minimo_afirmaciones_tema": p.minimo_afirmaciones_tema,
        "minimo_documentos_comparable": p.minimo_documentos_comparable,
        "dias_caducidad_datos": p.dias_caducidad_datos,
        "dias_caducidad_discurso": p.dias_caducidad_discurso,
        "color_marca": p.color_marca,
        "fecha_jornada": p.fecha_jornada,
        "dias_veda": p.dias_veda,
        "umbral_alerta": p.umbral_alerta,
        "ventana_alerta_semanas": p.ventana_alerta_semanas,
        "minimo_alerta": p.minimo_alerta,
        "semanas_alerta_municipio": p.semanas_alerta_municipio,
        "dias_ataque_nuevo": p.dias_ataque_nuevo,
        "minimo_medios_coordinados": p.minimo_medios_coordinados,
        "dias_coordinacion": p.dias_coordinacion,
        "minimo_encuadre": p.minimo_encuadre,
        "temas_excluidos_vacio": list(p.temas_excluidos_vacio),
        "prioritarios_n": p.prioritarios_n,
        "meses_demanda": p.meses_demanda,
        "minimo_documentos_dolor": p.minimo_documentos_dolor,
    }


class RepositorioParametrosOrm:
    def vigentes(self, campana_id: int) -> tuple[int, Parametros] | None:
        fila = ParametrosCampana.objects.filter(campana_id=campana_id).order_by("-id").first()
        return None if fila is None else (fila.pk, fila.a_dominio())

    def guardar(self, campana_id: int, parametros: Parametros, usuario_id: int | None) -> int:
        fila = ParametrosCampana.objects.create(
            campana_id=campana_id, creado_por=usuario_id, actualizado_por=usuario_id, **_columnas(parametros)
        )
        return int(fila.pk)

    def campana(self, campana_id: int) -> CampanaParaCalculo | None:
        fila = (
            Campana.objects.filter(pk=campana_id)
            .values_list("cve_ent", "cargo_id", "partido_actor_id", "candidato_actor_id")
            .first()
        )
        if fila is None:
            return None
        rivales = CampanaActor.objects.filter(campana_id=campana_id, rol_id="rival", activo=True)
        return CampanaParaCalculo(
            campana_id,
            fila[0],
            fila[1],
            fila[2],
            fila[3],
            tuple(sorted(rivales.values_list("actor_id", flat=True))),
        )
