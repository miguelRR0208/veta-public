"""Adaptador ORM de `derivar_indicadores_electorales` (C-25)."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from veta.compartido.eventos import EventoDominio
from veta.plataforma.aplicacion import operacion
from veta.territorial.aplicacion.consolidar_valores import FilaValor
from veta.territorial.aplicacion.derivar_indicadores_electorales import EleccionCargada

from .electoral import Eleccion
from .indicadores import Indicador, Metodologia
from .lectura_electoral import ResultadoTerritorio
from .repositorio_valores import RepositorioValoresOrm


class RepositorioIndicadoresElectoralesOrm:
    def __init__(self) -> None:
        self._valores = RepositorioValoresOrm()

    def eleccion(self, cargo: str, anio: int) -> EleccionCargada | None:
        e = Eleccion.objects.filter(cargo_id=cargo, anio=anio, tipo_computo="computo").first()
        return None if e is None else EleccionCargada(e.pk, e.fecha_jornada, e.version_id)

    def resultados(self, eleccion_id: int) -> list[tuple[str, Decimal | None, int | None]]:
        return [
            (r.clave, r.participacion, r.lista_nominal)
            for r in ResultadoTerritorio.objects.filter(
                eleccion_id=eleccion_id, nivel__in=["estado", "municipio"]
            )
        ]

    def indicador(self, clave: str, fecha: date) -> tuple[int, int] | None:
        indicador = Indicador.objects.filter(clave=clave).first()
        if indicador is None:
            return None
        metodologia = (
            Metodologia.objects.filter(indicador=indicador, vigente_desde__lte=fecha)
            .order_by("-vigente_desde")
            .first()
        )
        return None if metodologia is None else (indicador.pk, metodologia.pk)

    def territorios(self, claves: set[str]) -> dict[str, int]:
        return self._valores.territorios(claves)

    def guardar_valores(self, filas: Sequence[FilaValor]) -> int:
        return self._valores.guardar_valores(filas)

    def publicar(self, evento: EventoDominio) -> bool:
        return operacion.publicar(evento)
