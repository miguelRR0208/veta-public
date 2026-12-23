"""Adaptador ORM de la bandeja de posibles contrastes (E9, sesión 3; implementa `RepositorioContrastes`).

Lee por SQL las propuestas y las afirmaciones de propuesta por consolidar de `oro` (frontera de ADR-012, como
el motor) y escribe solo en las tablas de la campaña, dentro de su contexto de seguridad (RT-05).
"""

from collections.abc import Collection
from typing import Any

from django.db import connection

from veta.hallazgos.dominio.contrastes import TIPO, ContrasteConfirmado, Lado, PosibleContraste
from veta.hallazgos.dominio.hallazgo import calcular_huella
from veta.hallazgos.dominio.motor import TIPOS_PROPUESTA

from .hallazgo import ContrasteRevision, Hallazgo, HallazgoActor, HallazgoEvidencia, HallazgoTema
from .repositorio_motor import CANDADO, ultimo_numero

PREFIJO = "p-"

PROPUESTAS_SQL = """
SELECT p.id, p.propuesta_id, p.actor_id, p.tema_id, p.descripcion_corta, p.concrecion, max(d.fecha)
FROM oro.propuesta p
LEFT JOIN oro.propuesta_afirmacion pa ON pa.propuesta_id = p.id
LEFT JOIN oro.afirmacion a ON a.id = pa.afirmacion_id AND a.vigente
LEFT JOIN oro.documento d ON d.id = a.documento_id
WHERE p.vigente AND p.actor_id = ANY(%s)
GROUP BY p.id, p.propuesta_id, p.actor_id, p.tema_id, p.descripcion_corta, p.concrecion
"""

SUELTAS_SQL = """
SELECT a.id, a.afirmacion_id, a.actor_id, a.tema_id, a.texto, a.concrecion, d.fecha
FROM oro.afirmacion a
JOIN oro.documento d ON d.id = a.documento_id
WHERE a.vigente AND d.vigente AND a.actor_id = ANY(%s) AND a.tipo = ANY(%s)
  AND NOT EXISTS (SELECT 1 FROM oro.propuesta_afirmacion pa JOIN oro.propuesta p ON p.id = pa.propuesta_id
                  WHERE pa.afirmacion_id = a.id AND p.vigente)
"""


def _filas(sql: str, parametros: list[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as c:
        c.execute(sql, parametros)
        return list(c.fetchall())


class RepositorioContrastesOrm:
    def lados(self, contendientes: Collection[int]) -> list[Lado]:
        ids = list(contendientes)
        return [Lado("propuesta", *f) for f in _filas(PROPUESTAS_SQL, [ids])] + [
            Lado("afirmacion", *f) for f in _filas(SUELTAS_SQL, [ids, sorted(TIPOS_PROPUESTA)])
        ]

    def nombres(self, actores: Collection[int]) -> dict[int, str]:
        return dict(_filas("SELECT id, nombre FROM oro.actor WHERE id = ANY(%s)", [list(actores)]))

    def temas(self) -> dict[int, str]:
        return dict(_filas("SELECT id, descripcion FROM oro.tema_discurso", []))

    def revisados(self, campana_id: int) -> set[tuple[int, int, str]]:
        return set(
            ContrasteRevision.objects.filter(campana_id=campana_id).values_list(
                "tema_id", "rival_id", "huella"
            )
        )

    def crear_hallazgo(
        self, campana_id: int, c: ContrasteConfirmado, usuario_id: int | None
    ) -> tuple[int, str]:
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", [CANDADO, campana_id])
        hallazgo_id = f"{PREFIJO}{ultimo_numero(campana_id, PREFIJO) + 1:05d}"
        h = Hallazgo.objects.create(
            campana_id=campana_id,
            hallazgo_id=hallazgo_id,
            fecha=c.fecha,
            oracion=c.oracion,
            tipo_id=TIPO,
            confianza_id=c.confianza,
            caducidad=c.caducidad,
            evento_caducidad="Cambia lo que propone alguno de los dos",
            base_calculo=c.base_calculo,
            estado_id="borrador",
            origen_id="persona",
            valores=dict(c.valores),
            huella_regla=calcular_huella(TIPO, c.oracion, c.confianza, None, ()),
            creado_por=usuario_id,
        )
        HallazgoEvidencia.objects.bulk_create(
            HallazgoEvidencia(
                campana_id=campana_id, hallazgo=h, tipo_evidencia_id=e.tipo, referencia_id=e.referencia_id,
                clave=e.clave,
            )
            for e in c.evidencia
        )  # fmt: skip
        HallazgoActor.objects.bulk_create(
            HallazgoActor(campana_id=campana_id, hallazgo=h, actor_id=a) for a in c.actores
        )
        HallazgoTema.objects.bulk_create(
            HallazgoTema(campana_id=campana_id, hallazgo=h, tema_id=t) for t in c.temas
        )
        from ..tareas.linaje_y_retiro import registrar_linaje_hallazgos

        registrar_linaje_hallazgos([h.pk])
        return int(h.pk), hallazgo_id

    def guardar_decision(
        self,
        campana_id: int,
        posible: PosibleContraste,
        decision: str,
        hallazgo_pk: int | None,
        usuario_id: int | None,
    ) -> None:
        ContrasteRevision.objects.create(
            campana_id=campana_id,
            tema_id=posible.tema_id,
            candidato_id=posible.candidato_id,
            rival_id=posible.rival_id,
            huella=posible.huella,
            decision=decision,
            hallazgo_id=hallazgo_pk,
            creado_por=usuario_id,
        )
