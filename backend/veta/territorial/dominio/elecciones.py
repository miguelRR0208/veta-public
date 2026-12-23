"""Reglas para pasar los cómputos por casilla del IEEZ a oro (Plan, «E3 en curso»).

- **Cargo:** plata usa `gubernatura`, `diputacion` y `ayuntamiento`; oro usa el dominio D-22
  (`diputacion_local`).
- **Jornada:** fecha de la jornada de cada proceso local de Zacatecas; el año de la elección sale de ella.
- **Nombres de municipio:** el IEEZ solo trae el nombre en algunos casos (voto anticipado, secciones fuera
  del marco). Se liga sin acentos, sin puntos y con un solo espacio («GENERAL FRANCISCO R. MURGUIA» =
  «General Francisco R. Murguía»); las variantes que no se ligan así («NOCHISTLAN») van en
  `catalogos/equivalencias_nombre.csv`, no en el código.
- **Columnas copiadas:** en ayuntamientos 2021, `CAND_IND_3` repite a `CAND_IND_2` en todas las casillas
  (el cómputo municipal de Guadalupe confirma un solo independiente con 863 votos). Una columna idéntica a
  otra anterior en todas las actas, con algún voto, es copia y no pasa a oro (decisión del 4 nov, sesión 3).
  Dos columnas siempre en cero no se consideran copia: no hay votos que contar dos veces.
- **Columnas de reserva** (`PL_n`, `PL_X`, `CAND_IND_X`): si alguna trae votos, el formato cambió y la carga
  se detiene (decisión del 4 nov, sesión 3).
"""

from collections.abc import Mapping, Sequence
from datetime import date

from veta.territorial.dominio.claves import normalizar_nombre

CARGO_IEEZ: Mapping[str, str] = {
    "gubernatura": "gubernatura",
    "diputacion": "diputacion_local",
    "ayuntamiento": "ayuntamiento",
}
JORNADAS: Mapping[str, date] = {"2020-2021": date(2021, 6, 6), "2023-2024": date(2024, 6, 2)}

Votos = Mapping[str, int | None]


class EleccionDesconocida(ValueError):
    pass


def cargo_de(cargo_ieez: str) -> str:
    try:
        return CARGO_IEEZ[cargo_ieez]
    except KeyError:
        raise EleccionDesconocida(f"El cargo «{cargo_ieez}» no es de los cómputos del IEEZ") from None


def jornada_de(proceso: str) -> date:
    try:
        return JORNADAS[proceso]
    except KeyError:
        raise EleccionDesconocida(f"No se conoce la jornada del proceso «{proceso}»") from None


def nombre_para_ligar(nombre: str) -> str:
    """Minúsculas, sin acentos, sin puntos y con un solo espacio."""
    return normalizar_nombre(nombre.replace(".", " "))


def columnas_copiadas(actas: Sequence[Votos], columnas: Sequence[str]) -> dict[str, str]:
    """Copia → columna original, entre las `columnas` dadas, en el orden en que vienen."""
    copias: dict[str, str] = {}
    for indice, columna in enumerate(columnas):
        if columna in copias:
            continue
        valores = [acta.get(columna) for acta in actas]
        if not any(valores):
            continue
        for otra in columnas[indice + 1 :]:
            if otra not in copias and all(
                acta.get(otra) == valor for acta, valor in zip(actas, valores, strict=True)
            ):
                copias[otra] = columna
    return copias


def reservadas_con_votos(actas: Sequence[Votos], reservadas: Sequence[str]) -> dict[str, int]:
    """Votos de cada columna de reserva que no viene en cero."""
    sumas = {columna: sum(acta.get(columna) or 0 for acta in actas) for columna in reservadas}
    return {columna: votos for columna, votos in sumas.items() if votos}
