"""Puerto de la configuración electoral por campaña.

Tablas: campana.eleccion_referencia y campana.indicador_necesidad.

Se usa dentro del contexto de seguridad de la campaña (RT-05): quien llama abre la transacción y el contexto.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Protocol


class RepositorioConfiguracionElectoral(Protocol):
    def referencias(self, campana_id: int) -> dict[int, Decimal]:
        """Elección de referencia → peso."""
        ...

    def reemplazar_referencias(
        self, campana_id: int, pesos: Mapping[int, Decimal], usuario_id: int | None
    ) -> None: ...

    def indicadores_necesidad(self, campana_id: int) -> list[int]: ...

    def reemplazar_indicadores_necesidad(
        self, campana_id: int, ids: Sequence[int], usuario_id: int | None
    ) -> None: ...

    def elecciones(self, ids: Sequence[int]) -> dict[int, str]:
        """Las elecciones que existen, con su nombre legible (para la bitácora)."""
        ...

    def eleccion_por_cargo_y_anio(self, cve_ent: str, cargo: str, anio: int) -> int | None: ...

    def sentidos(self, ids: Sequence[int]) -> dict[int, str]:
        """Sentido de los indicadores que existen."""
        ...

    def indicador_por_clave(self, clave: str) -> int | None: ...
