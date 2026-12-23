"""Repositorio de la vigilancia de los hallazgos sin regla (8 dic 2026; `aplicacion.vigilancia`).

SQL de solo lectura sobre `oro` (las afirmaciones nuevas y la vigencia de la evidencia) y una actualización de
la marca en `campana.hallazgo`, que corre en el contexto de seguridad de la campaña (RT-05).
"""

from datetime import datetime
from typing import Any

from django.db import connection

from veta.hallazgos.dominio.vigilancia import Marca, Referencia, Vigilado

from .hallazgo import Hallazgo

# Las tablas de hechos con `vigente` (D-48). El valor de un indicador no se retira: se publica otro.
_TABLAS_VIGENTES = {
    "afirmacion": "oro.afirmacion",
    "cifra_citada": "oro.cifra_citada",
    "demanda_ciudadana": "oro.demanda_ciudadana",
    "encuesta": "oro.encuesta",
    "encuesta_resultado": "oro.encuesta_resultado",
    "evento": "oro.evento",
    "propuesta": "oro.propuesta",
    "trayectoria": "oro.trayectoria",
    "percepcion": "oro.percepcion",
}

VIGILADOS_SQL = """
SELECT h.id, h.creado_en, h.revisado_en, h.atencion,
       coalesce((SELECT array_agg(a.actor_id ORDER BY a.actor_id) FROM campana.hallazgo_actor a
                 WHERE a.hallazgo_id = h.id), '{}'),
       coalesce((SELECT array_agg(t.tema_id ORDER BY t.tema_id) FROM campana.hallazgo_tema t
                 WHERE t.hallazgo_id = h.id), '{}')
FROM campana.hallazgo h
WHERE h.campana_id = %s AND h.caducado_en IS NULL AND h.clave_regla IS NULL AND h.estado <> 'descartado'
ORDER BY h.id
"""

NOVEDADES_SQL = """
SELECT a.id, a.afirmacion_id
FROM oro.afirmacion a
JOIN oro.documento d ON d.id = a.documento_id
WHERE a.vigente AND d.vigente AND a.actor_id = ANY(%s) AND a.tema_id = ANY(%s) AND a.creado_en > %s
ORDER BY d.fecha DESC, a.afirmacion_id
"""


def _filas(sql: str, parametros: list[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as c:
        c.execute(sql, parametros)
        return list(c.fetchall())


class RepositorioVigilanciaOrm:
    def vigilados(self, campana_id: int) -> list[Vigilado]:
        return [
            Vigilado(i, creado, revisado, atencion, tuple(actores), tuple(temas))
            for i, creado, revisado, atencion, actores, temas in _filas(VIGILADOS_SQL, [campana_id])
        ]

    def novedades(self, h: Vigilado) -> list[Referencia]:
        filas = _filas(NOVEDADES_SQL, [list(h.actores), list(h.temas), h.desde])
        return [Referencia("afirmacion", i, clave) for i, clave in filas]

    def retiradas(self, campana_id: int, hallazgo_id: int) -> list[Referencia]:
        evidencia = _filas(
            "SELECT tipo_evidencia, referencia_id, clave FROM campana.hallazgo_evidencia "
            "WHERE campana_id = %s AND hallazgo_id = %s ORDER BY id",
            [campana_id, hallazgo_id],
        )
        retiradas = []
        for tipo, referencia, clave in evidencia:
            tabla = _TABLAS_VIGENTES.get(tipo)
            if tabla is None:
                continue
            # `tabla` sale del diccionario de arriba, nunca de un dato: no hay inyección posible.
            fila = _filas(f"SELECT vigente FROM {tabla} WHERE id = %s", [referencia])  # noqa: S608
            if not fila or not fila[0][0]:
                retiradas.append(Referencia(tipo, referencia, clave))
        return retiradas

    def marcar(self, campana_id: int, marca: Marca, ahora: datetime) -> None:
        detalle = [{"tipo": r.tipo, "id": r.referencia_id, "clave": r.clave} for r in marca.detalle]
        Hallazgo.objects.filter(campana_id=campana_id, pk=marca.hallazgo_id, caducado_en__isnull=True).update(
            atencion=marca.atencion,
            atencion_en=ahora,
            atencion_detalle={"referencias": detalle, "total": marca.total},
        )
