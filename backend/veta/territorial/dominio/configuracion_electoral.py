"""Reglas de la configuración electoral por campaña (RF-G-05, ADR-024, ADR-027).

- **Elecciones de referencia:** al menos una; cada peso mayor que 0; suman 100.
- **Indicadores de necesidad:** al menos uno; solo indicadores con sentido (`mas_es_peor` o `mas_es_mejor`):
  uno neutro no dice si más es más necesidad.
- **Por omisión (decisiones A y K, 4 nov):** salen de `catalogos/configuracion_por_omision.csv`, editable sin
  programar. Una fila `referencia` es `cargo:año` y su peso; una fila `necesidad`, la clave del indicador.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from veta.territorial.dominio.prioridad import SENTIDOS

TOTAL_PESOS = Decimal(100)
TIPOS_OMISION = ("referencia", "necesidad")


class ConfiguracionInvalida(ValueError):
    pass


def validar_referencias(pesos: Mapping[int, Decimal]) -> None:
    if not pesos:
        raise ConfiguracionInvalida("La campaña necesita al menos una elección de referencia")
    if any(p <= 0 for p in pesos.values()):
        raise ConfiguracionInvalida("Cada elección de referencia lleva un peso mayor que 0")
    total = sum(pesos.values(), Decimal(0))
    if total != TOTAL_PESOS:
        raise ConfiguracionInvalida(
            f"Los pesos de las elecciones de referencia deben sumar 100; suman {total}"
        )


def validar_necesidad(sentidos: Mapping[int, str]) -> None:
    if not sentidos:
        raise ConfiguracionInvalida("La necesidad necesita al menos un indicador")
    neutros = sorted(i for i, s in sentidos.items() if s not in SENTIDOS)
    if neutros:
        raise ConfiguracionInvalida(f"Indicadores sin sentido no miden necesidad: {neutros}")


@dataclass(frozen=True)
class FilaOmision:
    tipo: str
    clave: str
    peso: Decimal | None


def leer_omision(filas: Iterable[Mapping[str, str]]) -> list[FilaOmision]:
    resultado: list[FilaOmision] = []
    for n, fila in enumerate(filas, start=2):
        tipo, clave, peso = (
            fila.get("tipo", "").strip(),
            fila.get("clave", "").strip(),
            fila.get("peso", "").strip(),
        )
        if tipo not in TIPOS_OMISION or not clave:
            raise ConfiguracionInvalida(f"Fila {n} de la configuración por omisión: tipo o clave inválidos")
        if tipo == "referencia":
            if ":" not in clave or not peso:
                raise ConfiguracionInvalida(f"Fila {n}: una referencia es «cargo:año» con peso")
            resultado.append(FilaOmision(tipo, clave, Decimal(peso)))
        else:
            resultado.append(FilaOmision(tipo, clave, None))
    return resultado


def separar_cargo_anio(clave: str) -> tuple[str, int]:
    cargo, anio = clave.split(":", 1)
    return cargo, int(anio)
