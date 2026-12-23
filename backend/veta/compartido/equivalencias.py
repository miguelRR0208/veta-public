"""Puerta de equivalencias de claves externas (RT-14, IC-15). Pura, sin Django.

Una serie o un núcleo sin equivalencia con la clave del INEGI detiene su registro: el plan lo exige
como criterio de aceptación (ninguna cifra entra a oro sin territorio conocido). Las equivalencias
vienen de la semilla versionada `backend/catalogos/equivalencias_*.csv`, nunca de adivinar por el
nombre en el momento de procesar.

Vive en compartido porque la usan dos módulos: ingesta (el procesador Banxico, que resuelve cada
serie a su municipio antes de escribir en plata) y territorial (sus equivalencias sembradas en oro).
Compartido está debajo de todos los módulos, así que ninguno de los dos invierte el sentido de las
dependencias al usarla (contrato de módulos de import-linter, regla 2: ingesta solo usa plataforma).

- `exigir_equivalencias`: dadas las claves externas que trae un archivo y las equivalencias
  sembradas, devuelve el mapa clave externa → clave INEGI, o levanta `SerieSinEquivalencia`
  nombrando la primera clave sin equivalencia.
- `SerieSinEquivalencia`: la versión se detiene; la operadora siembra la equivalencia que falta
  (o confirma que la serie no es un municipio) y reprocesa.
- El registro de proveedor (`registrar_proveedor_equivalencias` / `proveedor_equivalencias`):
  el módulo dueño del mapa (territorial, `oro.equivalencia_clave`) registra un proveedor
  perezoso y quien procesa series externas (ingesta, Banxico) lo resuelve al procesar, sin
  importar al dueño (contrato de módulos, regla 2).
"""

from collections.abc import Callable, Iterable, Mapping


class SerieSinEquivalencia(ValueError):
    """Una clave externa llegó sin equivalencia sembrada: su registro se detiene."""


ProveedorEquivalencias = Callable[[], Mapping[str, str]]

_proveedor_equivalencias: ProveedorEquivalencias | None = None


def registrar_proveedor_equivalencias(proveedor: ProveedorEquivalencias) -> None:
    """Registra quién resuelve claves externas a claves INEGI (hoy: territorial).

    El proveedor es perezoso: al registrar no se lee nada de la base, solo cuando se procesa.
    Lo registra el módulo dueño del mapa; lo consume quien procesa series externas.
    """
    global _proveedor_equivalencias
    _proveedor_equivalencias = proveedor


def proveedor_equivalencias() -> ProveedorEquivalencias | None:
    """El proveedor registrado, o `None` si ningún módulo registró el mapa todavía."""
    return _proveedor_equivalencias


def exigir_equivalencias(
    claves_externas: Iterable[str],
    equivalencias: Mapping[str, str],
) -> dict[str, str]:
    """Mapa clave externa → clave INEGI para todas las claves pedidas, o se detiene.

    Las claves se revisan en el orden en que llegan (el de la serie en el archivo), para que el
    error nombre siempre la primera que falta. Una clave repetida no se vuelve a revisar.
    """
    mapa: dict[str, str] = {}
    for clave in claves_externas:
        if clave in mapa:
            continue
        territorio = equivalencias.get(clave)
        if territorio is None:
            raise SerieSinEquivalencia(
                f"La clave externa «{clave}» no tiene equivalencia sembrada: "
                "su registro se detiene hasta que la equivalencia exista"
            )
        mapa[clave] = territorio
    return mapa
