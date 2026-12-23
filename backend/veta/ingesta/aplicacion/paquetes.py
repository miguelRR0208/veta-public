"""Lectura de paquetes ZIP de bronce para los demás módulos (patrón de ADR-039).

Un módulo que procesa su propio paquete (el discurso, de `entorno`) lo pide por aquí y recibe sus tablas ya
proyectadas a las columnas permitidas del conjunto (RT-13), sus textos y la huella de cada miembro.
Nunca ve el archivo ni sus columnas descartadas. La implementación del ORM la conecta `IngestaConfig.ready()`.
"""

from typing import Protocol

from veta.ingesta.dominio.paquete import PaqueteInvalido, PaqueteLeido

__all__ = [
    "LectorPaquetes",
    "PaqueteInvalido",
    "PaqueteLeido",
    "configurar",
    "leer_paquete",
    "ultima_version_procesada",
    "usuario_que_registro",
]


class LectorPaquetes(Protocol):
    def leer(self, version_id: int) -> PaqueteLeido:
        """Lanza PaqueteInvalido si la versión no existe, su archivo falta o el paquete no se puede leer."""
        ...

    def ultima_procesada(self, fuente: str, conjunto: str) -> int | None:
        """La versión más reciente de ese conjunto cuyo estado es «procesada», o None si no hay."""
        ...

    def obtenida_por(self, version_id: int) -> str | None:
        """Quién la trajo, tal como quedó en la versión («usuario:7», «sistema»…); None si no existe."""
        ...


_lector: LectorPaquetes | None = None


def configurar(lector: LectorPaquetes) -> None:
    global _lector
    _lector = lector


def leer_paquete(version_id: int) -> PaqueteLeido:
    if _lector is None:
        raise RuntimeError(
            "Paquetes de ingesta sin configurar: IngestaConfig.ready() debe llamar a configurar()"
        )
    return _lector.leer(version_id)


def ultima_version_procesada(fuente: str, conjunto: str) -> int | None:
    """La versión más reciente ya procesada del conjunto (por ejemplo, el paquete de discurso vigente)."""
    if _lector is None:
        raise RuntimeError(
            "Paquetes de ingesta sin configurar: IngestaConfig.ready() debe llamar a configurar()"
        )
    return _lector.ultima_procesada(fuente, conjunto)


def usuario_que_registro(version_id: int) -> int | None:
    """El id del usuario que trajo la versión desde el panel; None si la trajo el sistema o no existe."""
    if _lector is None:
        raise RuntimeError(
            "Paquetes de ingesta sin configurar: IngestaConfig.ready() debe llamar a configurar()"
        )
    quien = _lector.obtenida_por(version_id) or ""
    prefijo, _, numero = quien.partition(":")
    return int(numero) if prefijo == "usuario" and numero.isdigit() else None
