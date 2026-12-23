"""Indicadores de la demanda con el ORM (implementa `RepositorioIndicadoresDemanda`; E11).

Tema e indicador se comprueban contra `oro.tema_discurso` y `oro.indicador` con SQL de solo lectura (gira no
importa las tablas de `entorno` ni de `territorial`). La tabla es por campaña y corre en el contexto de
seguridad de quien llama (RT-05).
"""

from collections.abc import Iterable

from django.db import connection

from .demanda import IndicadorDemanda


class RepositorioIndicadoresDemandaOrm:
    def temas(self) -> set[str]:
        with connection.cursor() as cursor:
            cursor.execute("SELECT clave FROM oro.tema_discurso WHERE vigente")
            return {c for (c,) in cursor.fetchall()}

    def sentidos(self) -> dict[str, str]:
        with connection.cursor() as cursor:
            cursor.execute("SELECT clave, sentido FROM oro.indicador")
            return dict(cursor.fetchall())

    def pares(self, campana_id: int) -> set[tuple[str, str]]:
        return set(IndicadorDemanda.objects.filter(campana_id=campana_id).values_list("tema", "indicador"))

    def crear(self, campana_id: int, pares: Iterable[tuple[str, str]], usuario_id: int | None) -> int:
        filas = IndicadorDemanda.objects.bulk_create(
            IndicadorDemanda(campana_id=campana_id, tema=t, indicador=i, creado_por=usuario_id)
            for t, i in pares
        )
        return len(filas)
