"""Caso de uso: guardar un escenario de alianza de la campaña y calcular su resultado (RF-M1-13; E4).

Valida con el dominio (partidos, transferencias de 0 a 100, regla de reparto), comprueba que la elección y
los partidos existan, lo guarda con sus supuestos (se imprimen con el escenario: R10, R11), lo anota en la
bitácora y calcula su resultado en el acto. Corre en el contexto de seguridad de la petición.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Protocol

from veta.plataforma.aplicacion import alianzas, configuracion, operacion
from veta.territorial.aplicacion.recalcular_campana import RepositorioCalculo, evaluar_escenarios
from veta.territorial.dominio.bloques import coaliciones_en_siglas
from veta.territorial.dominio.escenarios import Escenario, EscenarioInvalido

SUPUESTO_TRANSFERENCIA = (
    "El voto de cada partido se suma según su porcentaje de transferencia; el que no se transfiere no se le "
    "suma a nadie."
)
SUPUESTO_RIVALES = "Los rivales se agrupan según las coaliciones vigentes del catálogo de actores."
SUPUESTO_ESCENARIO = "Escenario: no es pronóstico ni encuesta."

__all__ = ["EscenarioInvalido", "NuevoEscenario", "guardar_escenario"]


@dataclass(frozen=True)
class NuevoEscenario:
    nombre: str
    eleccion_id: int
    partidos: Sequence[str]
    transferencias: Mapping[str, Decimal]
    reparto: str | None = None
    supuestos: str = ""


class RepositorioEscenarios(RepositorioCalculo, Protocol):
    def existe_eleccion(self, eleccion_id: int) -> bool: ...

    def existe_nombre(self, campana_id: int, nombre: str) -> bool: ...

    def insertar_escenario(
        self,
        campana_id: int,
        escenario: Escenario,
        nombre: str,
        eleccion_id: int,
        supuestos: str,
        usuario_id: int | None,
    ) -> int: ...


def supuestos_de(escenario: Escenario, extra: str) -> str:
    partes = [
        f"Suma {' + '.join(sorted(escenario.partidos))} con reparto {escenario.reparto} (ADR-017).",
        SUPUESTO_TRANSFERENCIA,
        SUPUESTO_RIVALES,
        SUPUESTO_ESCENARIO,
    ]
    if extra.strip():
        partes.append(extra.strip())
    return " ".join(partes)


def guardar_escenario(
    campana_id: int,
    datos: NuevoEscenario,
    *,
    usuario_id: int | None,
    repo: RepositorioEscenarios,
    hoy: date | None = None,
) -> int:
    nombre = datos.nombre.strip()
    if not nombre:
        raise EscenarioInvalido("El escenario necesita un nombre")
    reparto = datos.reparto or configuracion.vigentes(campana_id).parametros.reparto_combinaciones
    escenario = Escenario(
        frozenset(datos.partidos),
        {k: Fraction(str(v)) for k, v in datos.transferencias.items()},
        reparto,
    )
    if not repo.existe_eleccion(datos.eleccion_id):
        raise EscenarioInvalido(f"No existe la elección {datos.eleccion_id}")
    desconocidos = sorted(set(datos.partidos) - repo.claves_de_partidos())
    if desconocidos:
        raise EscenarioInvalido(f"Partidos que no están en el catálogo: {desconocidos}")
    if repo.existe_nombre(campana_id, nombre):
        raise EscenarioInvalido(f"Ya hay un escenario «{nombre}» en la campaña")
    nuevo = repo.insertar_escenario(
        campana_id, escenario, nombre, datos.eleccion_id, supuestos_de(escenario, datos.supuestos), usuario_id
    )
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo="campana.escenario_alianza",
        objeto_id=nuevo,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={"nombre": nombre, "partidos": sorted(escenario.partidos), "eleccion_id": datos.eleccion_id},
    )
    coaliciones = coaliciones_en_siglas(
        alianzas.coaliciones_vigentes(hoy or date.today()), repo.partidos_por_actor()
    )
    evaluar_escenarios(
        campana_id,
        repo=repo,
        parametros_id=configuracion.vigentes(campana_id).id,
        coaliciones=coaliciones,
        solo=nuevo,
    )
    return nuevo
