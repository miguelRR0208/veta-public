"""A qué campañas llegan las cosas que entran solas (patrón de ADR-039).

Un paquete del discurso trae hallazgos, que son una interpretación y pertenecen a una campaña (RF-G-02).
Entran solos solo a las campañas que lo piden con la opción «recibir los hallazgos del paquete», y solo a
las del usuario que subió el paquete: la seguridad por fila no deja a un proceso sin usuario recorrer las
campañas (ADR-025). `PlataformaConfig.ready()` conecta la implementación del ORM.
"""

from collections.abc import Callable

Consulta = Callable[[int], list[int]]

_consulta: Consulta | None = None
_activas: Consulta | None = None
_usuarios: Callable[[], list[int]] | None = None


def configurar(
    consulta: Consulta | None,
    activas: Consulta | None = None,
    usuarios: Callable[[], list[int]] | None = None,
) -> None:
    global _consulta, _activas, _usuarios
    _consulta = consulta
    _activas = activas
    _usuarios = usuarios


def campanas_que_reciben_hallazgos(usuario_id: int) -> list[int]:
    """Campañas activas de las que el usuario es miembro activo y que pidieron recibir los hallazgos."""
    if _consulta is None:
        raise RuntimeError("Destinos sin configurar: PlataformaConfig.ready() debe llamar a configurar()")
    return _consulta(usuario_id)


def campanas_activas_de(usuario_id: int) -> list[int]:
    """Campañas activas de las que el usuario es miembro activo. Los cálculos por campaña que dependen de
    datos públicos (E4) se rehacen en las campañas de quien subió el paquete: la seguridad por fila no deja a
    un proceso sin usuario recorrer todas las campañas (ADR-025)."""
    if _activas is None:
        raise RuntimeError("Destinos sin configurar: PlataformaConfig.ready() debe llamar a configurar()")
    return _activas(usuario_id)


def campanas_activas_con_miembro() -> dict[int, int]:
    """Cada campaña activa con uno de sus miembros activos (el de id menor), para el recálculo nocturno
    (decisión del 5 nov). El proceso no recorre las campañas sin usuario: recorre a los usuarios activos y
    cada campaña se recalcula en el contexto de uno de ellos (ADR-025). Una campaña sin miembros no
    aparece."""
    if _activas is None or _usuarios is None:
        raise RuntimeError("Destinos sin configurar: PlataformaConfig.ready() debe llamar a configurar()")
    resultado: dict[int, int] = {}
    for usuario in _usuarios():
        for campana_id in _activas(usuario):
            resultado.setdefault(campana_id, usuario)
    return dict(sorted(resultado.items()))
