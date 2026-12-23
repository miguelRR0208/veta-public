"""Repositorio del registro canónico de indicadores con el ORM (implementa RepositorioValores)."""

from collections.abc import Sequence
from datetime import date

from veta.territorial.aplicacion.consolidar_valores import FilaReferencia, FilaValor, IndicadorDeConjunto

from .indicadores import Indicador, Metodologia
from .territorio import Municipio, Territorio
from .valores import IndicadorReferencia, IndicadorValor


class RepositorioValoresOrm:
    def indicadores_del_conjunto(self, conjunto_id: int, fecha: date) -> list[IndicadorDeConjunto]:
        resultado = []
        for indicador in Indicador.objects.filter(conjunto_id=conjunto_id).order_by("clave"):
            variables = indicador.variables_origen or []
            if len(variables) != 1:
                continue  # los derivados de varias variables se calculan aparte (E7)
            metodologia = (
                Metodologia.objects.filter(indicador=indicador, vigente_desde__lte=fecha)
                .order_by("-vigente_desde")
                .first()
            )
            if metodologia is None:
                raise ValueError(f"{indicador.clave} no tiene metodología vigente al {fecha.isoformat()}")
            resultado.append(
                IndicadorDeConjunto(
                    indicador.pk, variables[0], metodologia.pk, frecuencia=indicador.frecuencia_id
                )
            )
        return resultado

    def indicador_por_clave(self, clave_catalogo: str, fecha: date) -> IndicadorDeConjunto | None:
        indicador = Indicador.objects.filter(clave_catalogo=clave_catalogo).first()
        if indicador is None:
            return None
        metodologia = (
            Metodologia.objects.filter(indicador=indicador, vigente_desde__lte=fecha)
            .order_by("-vigente_desde")
            .first()
        )
        if metodologia is None:
            return None
        return IndicadorDeConjunto(indicador.pk, "", metodologia.pk, frecuencia=indicador.frecuencia_id)

    def territorios(self, claves: set[str]) -> dict[str, int]:
        return dict(Territorio.objects.filter(cvegeo__in=claves).values_list("cvegeo", "pk"))

    def municipios_de(self, entidades: set[str]) -> set[str]:
        return set(
            Municipio.objects.filter(entidad_id__in=entidades).values_list("territorio__cvegeo", flat=True)
        )

    def guardar_valores(self, filas: Sequence[FilaValor]) -> int:
        IndicadorValor.objects.bulk_create(
            [
                IndicadorValor(
                    indicador_id=f.indicador_id,
                    territorio_id=f.territorio_id,
                    metodologia_id=f.metodologia_id,
                    periodo_inicio=f.periodo_inicio,
                    periodo_fin=f.periodo_fin,
                    periodo_etiqueta=f.periodo_etiqueta,
                    valor=f.valor.valor,
                    error_estandar=f.valor.error_estandar,
                    cv=f.valor.cv,
                    limite_inferior=f.valor.limite_inferior,
                    limite_superior=f.valor.limite_superior,
                    origen_id=f.origen,
                    marcas=list(f.valor.marcas) or None,
                    version_id=f.version_id,
                )
                for f in filas
            ],
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["indicador", "territorio", "periodo_etiqueta", "metodologia"],
            update_fields=[
                "periodo_inicio",
                "periodo_fin",
                "valor",
                "error_estandar",
                "cv",
                "limite_inferior",
                "limite_superior",
                "origen",
                "marcas",
                "version",
                "actualizado_en",
            ],
        )
        return len(filas)

    def guardar_referencias(self, filas: Sequence[FilaReferencia]) -> int:
        """E13, sesión 5: la cifra nacional, idempotente por indicador, periodo y metodología."""
        IndicadorReferencia.objects.bulk_create(
            [
                IndicadorReferencia(
                    indicador_id=f.indicador_id,
                    metodologia_id=f.metodologia_id,
                    periodo_inicio=f.periodo_inicio,
                    periodo_fin=f.periodo_fin,
                    periodo_etiqueta=f.periodo_etiqueta,
                    valor=f.valor.valor,
                    error_estandar=f.valor.error_estandar,
                    cv=f.valor.cv,
                    limite_inferior=f.valor.limite_inferior,
                    limite_superior=f.valor.limite_superior,
                    marcas=list(f.valor.marcas) or None,
                    version_id=f.version_id,
                )
                for f in filas
            ],
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["indicador", "periodo_etiqueta", "metodologia"],
            update_fields=[
                "periodo_inicio",
                "periodo_fin",
                "valor",
                "error_estandar",
                "cv",
                "limite_inferior",
                "limite_superior",
                "marcas",
                "version",
                "actualizado_en",
            ],
        )
        return len(filas)
