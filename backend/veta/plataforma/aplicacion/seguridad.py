"""Contexto de seguridad por campaña para los comandos y tareas de otros módulos (patrón de ADR-039).

Los datos privados de una campaña solo se leen o escriben dentro de un contexto de seguridad (RT-05, ADR-025).
Las peticiones lo fijan por el middleware; un comando o una tarea de otro módulo lo abre con `con_contexto`,
sin importar los adaptadores de plataforma. `PlataformaConfig.ready()` conecta la implementación del ORM.
"""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager

Abrir = Callable[[int | None, Iterable[int]], AbstractContextManager[None]]

_abrir: Abrir | None = None


def configurar(abrir: Abrir | None) -> None:
    global _abrir
    _abrir = abrir


def con_contexto(usuario_id: int | None, campanas: Iterable[int]) -> AbstractContextManager[None]:
    """Abre una transacción con el contexto de esas campañas; fuera de él no hay filas de campaña."""
    if _abrir is None:
        raise RuntimeError("Seguridad sin configurar: PlataformaConfig.ready() debe llamar a configurar()")
    return _abrir(usuario_id, campanas)
