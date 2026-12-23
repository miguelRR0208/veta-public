"""Puerto de las tareas programadas (`operacion.tarea`, ADR-006): estado y cola de errores."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class EstadoTarea:
    """Una fila de `operacion.tarea`.

    - `proximo_intento` con valor = hay un reintento pendiente (o en curso) tras una falla.
    - `resultado = fallo` sin `proximo_intento` = se agotaron los reintentos: está en la cola de errores.
    """

    nombre: str
    programacion: str
    activa: bool = True
    ultima_ejecucion: datetime | None = None
    proxima_ejecucion: datetime | None = None
    resultado: str | None = None
    intentos: int = 0
    proximo_intento: datetime | None = None
    error: str | None = None
    referencia_tipo: str | None = None
    referencia_id: int | None = None

    @property
    def en_cola_de_errores(self) -> bool:
        return self.resultado == "fallo" and self.proximo_intento is None


class RepositorioTareas(Protocol):
    def leer(self, nombre: str) -> EstadoTarea | None: ...

    def guardar(self, tarea: EstadoTarea) -> None:
        """Crea o actualiza por nombre; el error se guarda sin datos personales (R9)."""
        ...

    def con_prefijo(self, prefijo: str) -> list[EstadoTarea]: ...
