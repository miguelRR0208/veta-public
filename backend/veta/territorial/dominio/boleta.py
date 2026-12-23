"""Lectura de los encabezados del acta a opciones de boleta (D-23) y sus partidos.

Los cómputos del IEEZ traen una columna por opción de la boleta. El encabezado dice qué es:

- Un partido: `PAN`, `MORENA`, `NAZ`.
- Una combinación de coalición: siglas unidas por `-` (2021, `PAN-PRI-PRD`) o por `_` (2024,
  `PVEM_MORENA`). El archivo de 2021 trae espacios sueltos (`MORENA- NAZ`): se ignoran al leer las siglas,
  pero `clave_columna` guarda el encabezado tal cual.
- Una candidatura independiente: `CAND_IND_1`.
- Candidaturas no registradas: `NO_REGISTRADOS` (2021) o `NOREG` (2024).
- Votos nulos: `NUM_VOTOS_NULOS` (2021) o `NULOS` (2024).

Las columnas que no son votos (identificación de la casilla, lista nominal, totales, boletas) están en
`NO_SON_VOTOS`. Las columnas de reserva del formato de 2021 (`PL_1`, `PL_X`, `CAND_IND_X`) no son opciones:
se devuelven aparte para que el procesador compruebe que vienen en cero. Cualquier otro encabezado que no se
pueda leer detiene la lectura: una columna nueva del IEEZ no se adivina (RT-18).

Las siglas no se comparan contra un catálogo fijo: los partidos se siembran a partir de lo que traen los
archivos y su nombre se edita en la app. Solo se traducen las siglas que el IEEZ escribió distinto en un
mismo archivo (`ALIAS_IEEZ_2021`).
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

# Confirmado por el IEEZ (4 nov 2026): en 2021 la columna propia de Nueva Alianza Zacatecas dice `NA`
# (en las combinaciones, `NAZ`), y `MD` es Movimiento Dignidad Zacatecas.
ALIAS_IEEZ_2021: Mapping[str, str] = {"NA": "NAZ", "MD": "MDZ"}

NULOS = frozenset({"NUM_VOTOS_NULOS", "NULOS"})
NO_REGISTRADOS = frozenset({"NO_REGISTRADOS", "NOREG"})

# Encabezados de los formatos de 2021 y 2024 que no son votos, con los espacios ya colapsados.
NO_SON_VOTOS = frozenset(
    {
        # 2021
        "ID_ESTADO",
        "NOMBRE_ESTADO",
        "ID_DISTRITO_LOCAL",
        "CABECERA_DISTRITAL_LOCAL",
        "ID_MUNICIPIO_LOCAL",
        "MUNICIPIO_LOCAL",
        "SECCION",
        "ID_CASILLA",
        "TIPO_CASILLA",
        "EXT_CONTIGUA",
        "ID_TIPO_CANDIDATURA",
        "ESTATUS_ACTA",
        "CASILLA_INSTALADA",
        "ESTATUS_PAQUETE",
        "ID_INCIDENTE",
        "NUM_ACTA_IMPRESO",
        "LISTA_NOMINAL_CASILLA",
        "NUMERO_VOTOS_VALIDOS",
        "TOTAL_VOTOS",
        "NUM_BOLETAS_RECIBIDAS",
        "NUM_BOLETAS_SOBRANTES",
        "NUM_ESCRITOS",
        "BOLETAS_OTRA_ELECCION",
        # 2024
        "DISTRITO",
        "MUNICIPIO",
        "SECCIÓN",
        "CASILLA",
        "LISTA NOMINAL",
        "SOBRANTES",
        "PERSONAS QUE VOTARON",
        "REPRESENTANTES QUE VOTARON",
        "T VOTARON",
        "V SACADOS",
        "VTOTAL",
        "% DE VOTACIÓN",
    }
)

_INDEPENDIENTE = re.compile(r"CAND_IND_\d+")
_RESERVA = re.compile(r"PL_(\d+|X)|CAND_IND_X")
_SIGLA = re.compile(r"[A-ZÑ]+")


class EncabezadoDesconocido(ValueError):
    pass


@dataclass(frozen=True)
class Opcion:
    """Una opción de la boleta. `partidos` lleva las claves en minúsculas (`pri`, `naz`)."""

    clave_columna: str
    tipo: str
    partidos: tuple[str, ...] = ()


@dataclass(frozen=True)
class Boleta:
    opciones: tuple[Opcion, ...]
    reservadas: tuple[str, ...]

    def partidos(self) -> tuple[str, ...]:
        """Todos los partidos que aparecen en la boleta, en orden de primera aparición."""
        vistos: dict[str, None] = {}
        for opcion in self.opciones:
            vistos.update(dict.fromkeys(opcion.partidos))
        return tuple(vistos)


def colapsar(encabezado: str) -> str:
    """Un solo espacio entre palabras, sin espacios ni saltos de línea en los extremos."""
    return " ".join(encabezado.split())


def leer_opcion(encabezado: str, alias: Mapping[str, str] | None = None) -> Opcion:
    """Lee una columna de votos. Falla si el encabezado no es partido, combinación, independiente,
    no registrado ni nulo."""
    clave = colapsar(encabezado)
    if clave in NULOS:
        return Opcion(clave, "nulo")
    if clave in NO_REGISTRADOS:
        return Opcion(clave, "no_registrado")
    if _INDEPENDIENTE.fullmatch(clave):
        return Opcion(clave, "independiente")
    siglas = [s.strip() for s in re.split(r"[-_]", clave)]
    if not all(_SIGLA.fullmatch(s) for s in siglas):
        raise EncabezadoDesconocido(f"«{encabezado}» no es una opción de boleta que se sepa leer")
    partidos = tuple((alias or {}).get(s, s).lower() for s in siglas)
    if len(set(partidos)) != len(partidos):
        raise EncabezadoDesconocido(f"«{encabezado}» repite un partido")
    return Opcion(clave, "partido" if len(partidos) == 1 else "combinacion", partidos)


def leer_boleta(encabezados: Iterable[str], alias: Mapping[str, str] | None = None) -> Boleta:
    """Separa los encabezados de un acta en opciones de boleta y columnas de reserva; ignora las que no
    son votos. Falla ante un encabezado desconocido o una opción repetida."""
    opciones: list[Opcion] = []
    reservadas: list[str] = []
    for encabezado in encabezados:
        clave = colapsar(encabezado)
        if not clave or clave in NO_SON_VOTOS:
            continue
        if _RESERVA.fullmatch(clave):
            reservadas.append(clave)
            continue
        opciones.append(leer_opcion(clave, alias))
    _sin_repetidas(opciones)
    return Boleta(tuple(opciones), tuple(reservadas))


def _sin_repetidas(opciones: list[Opcion]) -> None:
    columnas = [o.clave_columna for o in opciones]
    combinaciones = [frozenset(o.partidos) for o in opciones if o.partidos]
    if len(set(columnas)) != len(columnas) or len(set(combinaciones)) != len(combinaciones):
        raise EncabezadoDesconocido("La boleta repite una opción (mismo encabezado o mismos partidos)")
