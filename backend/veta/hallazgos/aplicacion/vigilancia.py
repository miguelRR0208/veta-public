"""Caso de uso: vigilar los hallazgos sin regla de una campaña (decisión del 8 dic 2026; R7, RF-G-10, IC-18).

Reemplaza a la caducidad por fecha: corre cada madrugada (tarea `vigilar_todas`) y marca los hallazgos de
persona o del paquete a los que les llegó información nueva o se les retiró evidencia (reglas en
`dominio.vigilancia`). La marca no cambia el hallazgo; deja un aviso con los conteos y una entrada en la
bitácora (nunca el texto). Corre en el contexto de seguridad de la campaña.
"""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol

from veta.hallazgos.dominio.vigilancia import (
    EVIDENCIA_RETIRADA,
    INFORMACION_NUEVA,
    Marca,
    Referencia,
    Vigilado,
    decidir,
)
from veta.plataforma.aplicacion import operacion

AVISO_ATENCION = "hallazgo_atencion"
OBJETO = "campana.hallazgo"
_FRASES = {
    INFORMACION_NUEVA: "llegó información nueva de su actor y tema",
    EVIDENCIA_RETIRADA: "se retiró parte de su evidencia",
}


class RepositorioVigilancia(Protocol):
    def vigilados(self, campana_id: int) -> list[Vigilado]:
        """Hallazgos vigentes sin regla y no descartados, con sus actores y temas."""
        ...

    def novedades(self, h: Vigilado) -> list[Referencia]:
        """Afirmaciones vigentes de sus actores sobre sus temas que llegaron después de `h.desde`."""
        ...

    def retiradas(self, campana_id: int, hallazgo_id: int) -> list[Referencia]:
        """Piezas de su evidencia que ya no están vigentes."""
        ...

    def marcar(self, campana_id: int, marca: Marca, ahora: datetime) -> None: ...


def vigilar(campana_id: int, *, repo: RepositorioVigilancia, ahora: datetime | None = None) -> list[Marca]:
    marcas: list[Marca] = []
    for h in repo.vigilados(campana_id):
        nuevas = repo.novedades(h) if h.vigilable_por_tema and h.atencion is None else []
        marca = decidir(h, nuevas=nuevas, retiradas=repo.retiradas(campana_id, h.id))
        if marca is not None:
            marcas.append(marca)
    if not marcas:
        return []
    momento = ahora or datetime.now(UTC)
    for m in marcas:
        repo.marcar(campana_id, m, momento)
    conteo = Counter(m.atencion for m in marcas)
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo=OBJETO,
        campana_id=campana_id,
        detalle={"atencion": dict(conteo), "hallazgos": [m.hallazgo_id for m in marcas]},
    )
    _avisar(campana_id, marcas)
    return marcas


def _avisar(campana_id: int, marcas: Sequence[Marca]) -> None:
    conteo = Counter(m.atencion for m in marcas)
    detalle = "; ".join(f"{n} porque {_FRASES[a]}" for a, n in sorted(conteo.items()))
    n = len(marcas)
    sujeto = (
        "1 hallazgo escrito por una persona necesita"
        if n == 1
        else f"{n} hallazgos escritos por una persona necesitan"
    )
    operacion.emitir_aviso(
        AVISO_ATENCION,
        f"{sujeto} revisión: {detalle}. Mientras tanto no se exportan.",
        campana_id=campana_id,
    )
