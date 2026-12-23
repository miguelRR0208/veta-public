"""Puertos de la bandeja de posibles contrastes (E9, sesión 3).

`AsistenteContrastes` es el puerto de IA: sugiere la oración de un posible contraste. Está **apagado** por
omisión (decisión del 11 nov; la IA del proyecto aún no se elige). Lo que sugiera se muestra marcado como
propuesto por IA, la persona decide (R7) y cada uso va a `operacion.uso_ia` (RT-12).
"""

from collections.abc import Collection
from typing import Protocol

from veta.hallazgos.dominio.contrastes import ContrasteConfirmado, Lado, PosibleContraste


class AsistenteContrastes(Protocol):
    modelo: str

    def proponer(self, posible: PosibleContraste) -> str | None:
        """Una oración que diga en qué difieren los dos lados, o None si no ve diferencia."""
        ...


class RepositorioContrastes(Protocol):
    def lados(self, contendientes: Collection[int]) -> list[Lado]:
        """Propuestas vigentes y afirmaciones de propuesta o compromiso por consolidar de los
        contendientes."""
        ...

    def nombres(self, actores: Collection[int]) -> dict[int, str]: ...

    def temas(self) -> dict[int, str]: ...

    def revisados(self, campana_id: int) -> set[tuple[int, int, str]]:
        """(tema, rival, huella) de lo ya decidido en la campaña."""
        ...

    def crear_hallazgo(
        self, campana_id: int, c: ContrasteConfirmado, usuario_id: int | None
    ) -> tuple[int, str]:
        """Crea el hallazgo `contraste` en borrador con origen `persona`; devuelve (pk, hallazgo_id)."""
        ...

    def guardar_decision(
        self,
        campana_id: int,
        posible: PosibleContraste,
        decision: str,
        hallazgo_pk: int | None,
        usuario_id: int | None,
    ) -> None: ...
