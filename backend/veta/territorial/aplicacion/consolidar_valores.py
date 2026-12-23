"""Caso de uso: consolidar la EIC 2025 en el registro canónico de indicadores (IC-14).

Escucha `plata.conjunto_validado`; solo actúa con versiones de la EIC. Para cada indicador del catálogo que
sale de ese conjunto y cada territorio (entidad y municipios), guarda un valor con sus estimadores, su
metodología, su periodo (la fecha de corte de la ficha) y sus marcas.

Se detiene sin escribir nada si:
- la versión no tiene fecha de corte (se corrige con `corregir_ficha`, ADR-041);
- el universo no está completo: falta un municipio del catálogo o sobra un territorio que no existe (RT-03);
- una variable del catálogo no viene en el archivo.
Idempotente: mismo indicador, territorio, periodo y metodología, una sola fila.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import LectorConfigurado, LectorEicPlata
from veta.plataforma.aplicacion import operacion as servicios
from veta.territorial.dominio.valores import ValorCanonico, ValorInvalido, armar_valor, periodo_de_corte

Transaccion = Callable[[], AbstractContextManager[Any]]


class ConsolidacionImposible(ValueError):
    pass


@dataclass(frozen=True)
class IndicadorDeConjunto:
    indicador_id: int
    variable: str
    metodologia_id: int
    frecuencia: str = ""  # la del indicador (DomRitmo); el consolidador genérico elige el periodo con ella


@dataclass(frozen=True)
class FilaValor:
    indicador_id: int
    territorio_id: int
    metodologia_id: int
    periodo_inicio: date
    periodo_fin: date
    periodo_etiqueta: str
    valor: ValorCanonico
    version_id: int
    origen: str = "publicado"  # «calculado» cuando VETA lo deriva de otro dato (C-25)


class RepositorioValores(Protocol):
    def indicadores_del_conjunto(self, conjunto_id: int, fecha: date) -> list[IndicadorDeConjunto]:
        """Indicadores de una sola variable que salen del conjunto, con la metodología vigente a la fecha."""
        ...

    def indicador_por_clave(self, clave_catalogo: str, fecha: date) -> IndicadorDeConjunto | None:
        """Un indicador por su clave de catálogo (I-nnn), con la metodología vigente a la fecha.

        Lo usa el consolidador del DENUE (I-015): su valor es un conteo calculado, no una variable
        del archivo, así que no sale de `indicadores_del_conjunto`. Vacío si no existe o si no tiene
        metodología vigente.
        """
        ...

    def territorios(self, claves: set[str]) -> dict[str, int]: ...

    def municipios_de(self, entidades: set[str]) -> set[str]: ...

    def guardar_valores(self, filas: Sequence[FilaValor]) -> int: ...


@dataclass(frozen=True)
class FilaReferencia:
    """La cifra nacional de un indicador (E13, sesión 5; `oro.indicador_referencia`): referencia para leer la
    del estado, nunca un territorio. Misma forma que `FilaValor`, sin territorio."""

    indicador_id: int
    metodologia_id: int
    periodo_inicio: date
    periodo_fin: date
    periodo_etiqueta: str
    valor: ValorCanonico
    version_id: int


class RepositorioReferencias(Protocol):
    def guardar_referencias(self, filas: Sequence[FilaReferencia]) -> int: ...


class Operacion:
    """Eventos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)


def consolidar_valores_eic(
    version_id: int,
    *,
    repo: RepositorioValores,
    lector: LectorEicPlata | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> int | None:
    lector = lector or LectorConfigurado()
    operacion = operacion or Operacion()
    if not lector.es_eic2025(version_id):
        return None
    corte = lector.fecha_corte(version_id)
    if corte is None:
        raise ConsolidacionImposible(
            f"La versión {version_id} no tiene fecha de corte: corrígela con `corregir_ficha` (ADR-041)"
        )
    inicio, fin, etiqueta = periodo_de_corte(corte)
    indicadores = repo.indicadores_del_conjunto(lector.conjunto_de_version(version_id), corte)
    territorios = lector.territorios_eic(version_id)

    claves = {t.cvegeo for t in territorios}
    ids = repo.territorios(claves)
    desconocidos = sorted(claves - set(ids))
    if desconocidos:
        raise ConsolidacionImposible(f"Territorios que no están en el catálogo: {', '.join(desconocidos)}")
    entidades = {t.cvegeo for t in territorios if t.nivel == "entidad"}
    faltantes = sorted(repo.municipios_de(entidades) - claves)
    if faltantes:
        raise ConsolidacionImposible(
            f"El archivo no trae {len(faltantes)} municipios del catálogo: {', '.join(faltantes)}"
        )

    filas: list[FilaValor] = []
    for territorio in territorios:
        for indicador in indicadores:
            if indicador.variable not in territorio.valores:
                raise ConsolidacionImposible(
                    f"La variable {indicador.variable} del catálogo no viene en el archivo"
                )
            try:
                valor = armar_valor(
                    territorio.valores[indicador.variable],
                    marcas=territorio.marcas.get(indicador.variable, []),
                    censo_completo=territorio.censo_completo,
                    muestra_insuficiente=territorio.muestra_insuficiente,
                )
            except ValorInvalido as error:
                raise ConsolidacionImposible(f"{territorio.cvegeo} {indicador.variable}: {error}") from error
            filas.append(
                FilaValor(
                    indicador_id=indicador.indicador_id,
                    territorio_id=ids[territorio.cvegeo],
                    metodologia_id=indicador.metodologia_id,
                    periodo_inicio=inicio,
                    periodo_fin=fin,
                    periodo_etiqueta=etiqueta,
                    valor=valor,
                    version_id=version_id,
                )
            )
    with transaccion():
        total = repo.guardar_valores(filas)
        operacion.publicar(
            EventoDominio(
                "oro.indicadores_actualizados",
                {"version_id": version_id, "valores": total},
                f"indicadores:{version_id}",
            )
        )
    return total
