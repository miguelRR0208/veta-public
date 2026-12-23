"""Adaptador ORM de las inconsistencias marcadas por el operador (E8, sesión 5)."""

from django.db import connection

from veta.hallazgos.dominio.hallazgo import calcular_huella
from veta.hallazgos.dominio.marcas import TIPO, HallazgoMarcado

from .hallazgo import Hallazgo, HallazgoActor, HallazgoEvidencia
from .repositorio_motor import CANDADO, ultimo_numero

PREFIJO = "p-"


class RepositorioMarcasOrm:
    def existe(self, campana_id: int, marca: HallazgoMarcado) -> str | None:
        buscadas = marca.claves()
        candidatos = Hallazgo.objects.filter(
            campana_id=campana_id, origen_id="persona", tipo_id=TIPO, caducado_en__isnull=True
        ).exclude(estado_id="descartado")
        for h in candidatos.prefetch_related("evidencia"):
            if frozenset((e.tipo_evidencia_id, e.clave) for e in h.evidencia.all()) == buscadas:
                return h.hallazgo_id
        return None

    def crear(self, campana_id: int, marca: HallazgoMarcado, usuario_id: int | None) -> str:
        with connection.cursor() as c:
            c.execute("SELECT pg_advisory_xact_lock(%s, %s)", [CANDADO, campana_id])
        hallazgo_id = f"{PREFIJO}{ultimo_numero(campana_id, PREFIJO) + 1:05d}"
        h = Hallazgo.objects.create(
            campana_id=campana_id,
            hallazgo_id=hallazgo_id,
            fecha=marca.fecha,
            oracion=marca.oracion,
            tipo_id=TIPO,
            confianza_id=marca.confianza,
            caducidad=marca.caducidad,
            base_calculo=marca.base_calculo,
            estado_id="borrador",
            origen_id="persona",
            marcas=list(marca.marcas) or None,
            huella_regla=calcular_huella(TIPO, marca.oracion, marca.confianza, None, marca.marcas),
            creado_por=usuario_id,
        )
        HallazgoEvidencia.objects.bulk_create(
            HallazgoEvidencia(
                campana_id=campana_id,
                hallazgo=h,
                tipo_evidencia_id=e.tipo,
                referencia_id=e.referencia_id,
                clave=e.clave,
            )
            for e in marca.evidencia
        )
        HallazgoActor.objects.bulk_create(
            HallazgoActor(campana_id=campana_id, hallazgo=h, actor_id=a) for a in marca.actores
        )
        from ..tareas.linaje_y_retiro import registrar_linaje_hallazgos

        registrar_linaje_hallazgos([h.pk])
        return hallazgo_id
