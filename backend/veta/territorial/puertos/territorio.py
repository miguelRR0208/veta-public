"""Puerto del catálogo territorial en oro (IC-15)."""

from typing import Protocol


class RepositorioTerritorio(Protocol):
    def guardar_entidad(self, cve_ent: str, nombre: str, geom_wkb: bytes, version_id: int) -> None:
        """Crea o actualiza la entidad y su geometría (EPSG:6372, en WKB)."""
        ...

    def guardar_municipio(
        self, cvegeo: str, cve_ent: str, cve_mun: str, nombre: str, geom_wkb: bytes, version_id: int
    ) -> None:
        """Crea o actualiza el municipio, con su entidad como padre, su geometría y su área."""
        ...
