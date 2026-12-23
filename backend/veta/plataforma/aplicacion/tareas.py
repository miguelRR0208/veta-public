"""Servicio de tareas programadas que plataforma ofrece a los demás módulos (`operacion.tarea`, ADR-006).

Mismo patrón que `operacion` (ADR-039): los módulos no importan los adaptadores de plataforma; la
implementación la conecta `PlataformaConfig.ready()` y las pruebas pueden conectar un falso.
"""

from veta.plataforma.puertos.tareas import EstadoTarea, RepositorioTareas

__all__ = ["EstadoTarea", "configurar", "guardar_tarea", "leer_tarea", "restaurar", "tareas_con_prefijo"]

_repo: RepositorioTareas | None = None


def configurar(repo: RepositorioTareas | None) -> RepositorioTareas | None:
    """Conecta el repositorio y devuelve el anterior (para que las pruebas lo restauren)."""
    global _repo
    anterior, _repo = _repo, repo
    return anterior


restaurar = configurar


def _actual() -> RepositorioTareas:
    if _repo is None:
        raise RuntimeError("Tareas sin configurar: PlataformaConfig.ready() debe llamar a configurar()")
    return _repo


def leer_tarea(nombre: str) -> EstadoTarea | None:
    return _actual().leer(nombre)


def guardar_tarea(tarea: EstadoTarea) -> None:
    _actual().guardar(tarea)


def tareas_con_prefijo(prefijo: str) -> list[EstadoTarea]:
    return _actual().con_prefijo(prefijo)
