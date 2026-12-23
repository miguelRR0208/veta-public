"""Seguridad por fila por campaña (RT-05, ADR-025).

Cómo funciona:
- Cada transacción fija dos valores de sesión con set_config(..., true), equivalente a SET LOCAL:
    veta.usuario_id  usuario de la sesión
    veta.campanas    campañas cuyos datos privados se pueden leer: en la SPA, solo la campaña activa
                     (decisión del 2 nov 2026)
- Las funciones campana.actuales() y campana.usuario_actual() leen esos valores; sin valor no hay filas.
- Toda tabla con campana_id, en cualquier esquema, tiene seguridad por fila activa y FORZADA, con la
  política `aislamiento_campana`. Forzada significa que aplica también a veta_owner: los datos de campaña
  solo se leen o escriben dentro de un contexto de seguridad, también en migraciones de datos y pruebas.
- Excepciones a la política genérica (la lista de campañas del propio usuario, para cambiar de una a otra):
  campana.campana y campana.miembro (migración 0003 de plataforma).

Un error aquí es silencioso; la suite transversal backend/tests/test_rt05_aislamiento.py lo vigila.
"""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from django.db import connections, transaction
from django.db.migrations.operations.base import Operation

POLITICA = "aislamiento_campana"
CONDICION_CAMPANA = "{columna} = ANY (campana.actuales())"


def _tabla_sql(tabla: str) -> str:
    """'campana.nota' -> "campana"."nota" """
    esquema, nombre = tabla.split(".")
    return f'"{esquema}"."{nombre}"'


def sql_habilitar(tabla: str, usando: str, verificar: str) -> list[str]:
    t = _tabla_sql(tabla)
    return [
        f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;",
        f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY;",
        f"CREATE POLICY {POLITICA} ON {t} USING ({usando}) WITH CHECK ({verificar});",
    ]


def sql_deshabilitar(tabla: str) -> list[str]:
    t = _tabla_sql(tabla)
    return [
        f"DROP POLICY IF EXISTS {POLITICA} ON {t};",
        f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY;",
        f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY;",
    ]


class HabilitarRLS(Operation):
    """Operación de migración reutilizable: activa y fuerza la seguridad por fila de una tabla.

    Por defecto filtra por `campana_id` contra las campañas del contexto. `usando` y `verificar`
    permiten una condición propia (solo para las excepciones documentadas).
    """

    reversible = True
    reduces_to_sql = True

    def __init__(
        self,
        tabla: str,
        columna: str = "campana_id",
        usando: str | None = None,
        verificar: str | None = None,
    ) -> None:
        self.tabla = tabla
        self.columna = columna
        self.usando = usando or CONDICION_CAMPANA.format(columna=columna)
        self.verificar = verificar or self.usando

    def deconstruct(self):  # type: ignore[no-untyped-def]
        kwargs = {"tabla": self.tabla, "columna": self.columna, "usando": self.usando}
        if self.verificar != self.usando:
            kwargs["verificar"] = self.verificar
        return (self.__class__.__qualname__, [], kwargs)

    def state_forwards(self, app_label, state):  # type: ignore[no-untyped-def]
        pass

    def database_forwards(  # type: ignore[no-untyped-def]
        self, app_label, schema_editor, from_state, to_state
    ):
        for sentencia in sql_habilitar(self.tabla, self.usando, self.verificar):
            schema_editor.execute(sentencia)

    def database_backwards(  # type: ignore[no-untyped-def]
        self, app_label, schema_editor, from_state, to_state
    ):
        for sentencia in sql_deshabilitar(self.tabla):
            schema_editor.execute(sentencia)

    def describe(self) -> str:
        return f"Habilita y fuerza la seguridad por fila en {self.tabla}"


def fijar_contexto(usuario_id: int | None, campanas: Iterable[int], using: str = "default") -> None:
    """Fija el contexto dentro de la transacción en curso. Falla si no hay transacción abierta."""
    conexion = connections[using]
    if not conexion.in_atomic_block:
        raise RuntimeError("El contexto de seguridad solo se fija dentro de una transacción (SET LOCAL).")
    ids = ",".join(str(int(c)) for c in campanas)
    with conexion.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('veta.usuario_id', %s, true), set_config('veta.campanas', %s, true)",
            ["" if usuario_id is None else str(int(usuario_id)), ids],
        )


@contextmanager
def contexto_seguridad(
    usuario_id: int | None, campanas: Iterable[int], using: str = "default"
) -> Iterator[None]:
    """Abre una transacción con el contexto fijado. Lo usan las peticiones, las tareas y los comandos."""
    with transaction.atomic(using=using):
        fijar_contexto(usuario_id, list(campanas), using=using)
        yield
