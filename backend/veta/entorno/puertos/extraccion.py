"""Puerto de la extracción de un lote por archivo (C-61, ADR-052): lo que el caso de uso pide a la base."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class DocumentoExportable:
    doc_id: str
    tipo: str
    medio: str  # nombre del medio, como lo trae el paquete (su clave se deriva del nombre)
    medio_propio: bool
    formato: str
    fecha: date
    titulo: str
    url: str
    actor_principal: str
    solo_titular: bool  # sin texto que leer: no cuenta para terminar el lote
    fragmentos: tuple[tuple[str, str], ...]  # (localizador, texto con los nombres por revisar tapados)


@dataclass(frozen=True)
class LoteExportable:
    lote_id: str
    estado: str
    tipo: str
    documentos: tuple[DocumentoExportable, ...]


class RepositorioExtraccion(Protocol):
    def lote(self, lote_id: str) -> LoteExportable | None: ...

    def bloquear(self, lote_id: str) -> None:
        """Bloquea el lote hasta el fin de la transacción: dos subidas del mismo lote van una tras otra."""
        ...

    def catalogos(self) -> Mapping[str, list[dict[str, str]]]:
        """Catálogos del paquete tal como están en VETA (miembro → filas): actores, opciones de encuesta,
        temas, ámbitos de los temas, blancos y medios. Así el importador no cambia nada al leerlos."""
        ...

    def referencias(self) -> Mapping[str, list[dict[str, str]]]:
        """Apoyo para quien extrae (no se importa): municipios, asuntos ya usados e indicadores."""
        ...

    def ids_en_otros_documentos(self, ids: Mapping[str, set[str]], documentos: Collection[str]) -> set[str]:
        """Ids del archivo que ya existen en VETA ligados a un documento que no es del lote."""
        ...

    def ligar_al_lote(self, lote_id: str, prefijo: str) -> set[str]:
        """Liga al lote de captura las afirmaciones, señales y percepciones vigentes del lote (por su prefijo)
        y devuelve los doc_id del lote que tienen alguna fila vigente."""
        ...

    def marcar(self, lote_id: str, estados: Mapping[str, str]) -> None:
        """Estado de cada documento del lote después de importar."""
        ...
