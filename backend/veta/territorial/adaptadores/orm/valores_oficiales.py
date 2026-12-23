"""Implementación ORM de `territorial.aplicacion.valores_oficiales` (E8, sesión 2)."""

from collections.abc import Iterable
from typing import Any

from veta.territorial.aplicacion.valores_oficiales import ValorPublicado

from .valores import IndicadorValor

_CAMPOS = (
    "id",
    "indicador__clave",
    "indicador__nombre",
    "territorio__cvegeo",
    "periodo_inicio",
    "periodo_fin",
    "periodo_etiqueta",
    "valor",
    "metodologia__version",
    "metodologia__ruptura",
    "version__conjunto__fuente__clave",
    "version__conjunto__nombre",
    "version__fecha_corte",
    "version__fecha_publicacion",
)


def _valor(f: dict[str, Any]) -> ValorPublicado:
    return ValorPublicado(
        id=f["id"],
        indicador=f["indicador__clave"],
        indicador_nombre=f["indicador__nombre"],
        territorio=f["territorio__cvegeo"],
        inicio=f["periodo_inicio"],
        fin=f["periodo_fin"],
        etiqueta=f["periodo_etiqueta"],
        valor=f["valor"],
        metodologia=f["metodologia__version"],
        ruptura=f["metodologia__ruptura"],
        fuente=f["version__conjunto__fuente__clave"],
        conjunto=f["version__conjunto__nombre"],
        fecha_corte=f["version__fecha_corte"],
        fecha_publicacion=f["version__fecha_publicacion"],
    )


class LectorValoresOficialesOrm:
    def valores(self, indicador: str, territorio: str | None) -> list[ValorPublicado]:
        consulta = IndicadorValor.objects.filter(indicador__clave=indicador)
        if territorio is not None:
            consulta = consulta.filter(territorio__cvegeo=territorio)
        filas = consulta.order_by("territorio__cvegeo", "periodo_inicio", "periodo_fin").values(*_CAMPOS)
        return [_valor(f) for f in filas]

    def por_ids(self, ids: Iterable[int]) -> list[ValorPublicado]:
        filas = IndicadorValor.objects.filter(id__in=list(ids)).order_by("periodo_inicio").values(*_CAMPOS)
        return [_valor(f) for f in filas]
