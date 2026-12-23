"""Ids de correlación del registro técnico (petición, tarea y campaña), por hilo o tarea (contextvars)."""

import uuid
from collections.abc import Callable
from contextvars import ContextVar, Token
from functools import wraps
from typing import Any, ParamSpec, TypeVar

_contexto: ContextVar[dict[str, Any]] = ContextVar("veta_registro", default={})  # noqa: B039  nunca se muta

P = ParamSpec("P")
R = TypeVar("R")


def actual() -> dict[str, Any]:
    return dict(_contexto.get())


def fijar(**valores: Any) -> None:
    """Agrega ids al contexto actual; los valores nulos se ignoran."""
    _contexto.set({**_contexto.get(), **{k: v for k, v in valores.items() if v is not None}})


def iniciar(**valores: Any) -> Token[dict[str, Any]]:
    return _contexto.set({k: v for k, v in valores.items() if v is not None})


def terminar(token: Token[dict[str, Any]]) -> None:
    _contexto.reset(token)


def limpiar() -> None:
    _contexto.set({})


def con_id_tarea(nombre: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorador para tareas del trabajador: cada ejecución lleva su propio id de tarea."""

    def decorar(funcion: Callable[P, R]) -> Callable[P, R]:
        @wraps(funcion)
        def envoltura(*args: P.args, **kwargs: P.kwargs) -> R:
            token = iniciar(id_tarea=f"{nombre}:{uuid.uuid4().hex[:12]}")
            try:
                return funcion(*args, **kwargs)
            finally:
                terminar(token)

        return envoltura

    return decorar
