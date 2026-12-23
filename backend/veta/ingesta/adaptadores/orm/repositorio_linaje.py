"""Repositorio ORM de `operacion.linaje` (implementa `aplicacion.linaje.RepositorioLinaje`)."""

from collections.abc import Sequence

from .linaje import Linaje


class RepositorioLinajeOrm:
    def reemplazar(self, destino_tipo: str, destino_id: int, origenes: Sequence[tuple[str, int]]) -> None:
        Linaje.objects.filter(destino_tipo=destino_tipo, destino_id=destino_id).delete()
        Linaje.objects.bulk_create(
            [
                Linaje(origen_tipo=t, origen_id=i, destino_tipo=destino_tipo, destino_id=destino_id)
                for t, i in origenes
            ],
            ignore_conflicts=True,
        )

    def quitar(self, destino_tipo: str, destino_ids: Sequence[int]) -> int:
        borrados, _ = Linaje.objects.filter(destino_tipo=destino_tipo, destino_id__in=destino_ids).delete()
        return borrados

    def destinos(
        self, origen_tipo: str, origen_ids: Sequence[int], destino_tipo: str | None = None
    ) -> dict[str, list[int]]:
        consulta = Linaje.objects.filter(origen_tipo=origen_tipo, origen_id__in=origen_ids)
        if destino_tipo is not None:
            consulta = consulta.filter(destino_tipo=destino_tipo)
        salida: dict[str, set[int]] = {}
        for tipo, destino in consulta.values_list("destino_tipo", "destino_id"):
            salida.setdefault(tipo, set()).add(destino)
        return {t: sorted(ids) for t, ids in salida.items()}

    def origenes(self, destino_tipo: str, destino_id: int, origen_tipo: str) -> list[int]:
        consulta = Linaje.objects.filter(
            destino_tipo=destino_tipo, destino_id=destino_id, origen_tipo=origen_tipo
        )
        return sorted(set(consulta.values_list("origen_id", flat=True)))
