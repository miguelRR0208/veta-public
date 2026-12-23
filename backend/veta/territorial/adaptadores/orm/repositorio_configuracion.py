"""Repositorio de la configuración electoral por campaña (ORM). Corre en el contexto de seguridad de quien
llama: la seguridad por fila deja ver y escribir solo las filas de esa campaña (RT-05)."""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from .campana import EleccionReferencia, IndicadorNecesidad
from .electoral import Eleccion
from .indicadores import Indicador


class RepositorioConfiguracionOrm:
    def referencias(self, campana_id: int) -> dict[int, Decimal]:
        filas = EleccionReferencia.objects.filter(campana_id=campana_id).values_list("eleccion_id", "peso")
        # Sin ceros de relleno ni notación científica: normalize() deja 40.00 como 4E+1 (así salía en UI-02).
        return {int(e): Decimal(format(Decimal(p).normalize(), "f")) for e, p in filas}

    def reemplazar_referencias(
        self, campana_id: int, pesos: Mapping[int, Decimal], usuario_id: int | None
    ) -> None:
        EleccionReferencia.objects.filter(campana_id=campana_id).delete()
        EleccionReferencia.objects.bulk_create(
            EleccionReferencia(
                campana_id=campana_id,
                eleccion_id=e,
                peso=p,
                creado_por=usuario_id,
                actualizado_por=usuario_id,
            )
            for e, p in pesos.items()
        )

    def indicadores_necesidad(self, campana_id: int) -> list[int]:
        return list(
            IndicadorNecesidad.objects.filter(campana_id=campana_id).values_list("indicador_id", flat=True)
        )

    def reemplazar_indicadores_necesidad(
        self, campana_id: int, ids: Sequence[int], usuario_id: int | None
    ) -> None:
        IndicadorNecesidad.objects.filter(campana_id=campana_id).delete()
        IndicadorNecesidad.objects.bulk_create(
            IndicadorNecesidad(
                campana_id=campana_id, indicador_id=i, creado_por=usuario_id, actualizado_por=usuario_id
            )
            for i in ids
        )

    def elecciones(self, ids: Sequence[int]) -> dict[int, str]:
        return {e.pk: str(e) for e in Eleccion.objects.filter(pk__in=ids)}

    def eleccion_por_cargo_y_anio(self, cve_ent: str, cargo: str, anio: int) -> int | None:
        fila = Eleccion.objects.filter(entidad__cve_ent=cve_ent, cargo_id=cargo, anio=anio).values_list(
            "pk", flat=True
        )
        return next(iter(fila), None)

    def sentidos(self, ids: Sequence[int]) -> dict[int, str]:
        return dict(Indicador.objects.filter(pk__in=ids).values_list("pk", "sentido_id"))

    def indicador_por_clave(self, clave: str) -> int | None:
        return next(iter(Indicador.objects.filter(clave=clave).values_list("pk", flat=True)), None)
