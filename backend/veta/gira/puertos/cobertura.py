"""Puerto de la cobertura por campaña y actor (`lectura.cobertura_municipio`, con seguridad por fila)."""

from collections.abc import Sequence
from typing import Protocol

from veta.gira.dominio.cobertura import AmbitosDelActor, Cobertura, HechosActor, Periodo


class RepositorioCobertura(Protocol):
    def municipios(self, cve_ent: str) -> list[str]: ...

    def hechos(self, actores: Sequence[int], cve_ent: str, periodo: Periodo) -> dict[int, HechosActor]:
        """Un `HechosActor` por cada actor pedido (aunque no tenga nada)."""
        ...

    def ambitos_con_propuesta(self, actor: int, cve_ent: str) -> AmbitosDelActor: ...

    def huella_guardada(self, campana_id: int) -> str | None: ...

    def reemplazar(self, campana_id: int, parametros_id: int | None, cobertura: Cobertura) -> int:
        """Reemplaza las filas de la campaña (en el contexto de seguridad de quien llama)."""
        ...
