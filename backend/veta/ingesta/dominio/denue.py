"""DENUE por API, método Cuantificar (E7, Sesión 3, Q6, R4): solo conteos, nunca registros.

La API del DENUE (INEGI) con `Cuantificar` devuelve solo el conteo por área y actividad:
`{"AE", "AG", "Total"}`, sin ningún registro ni dato personal. VETA solo lee esos tres campos
(RT-13): nunca llegan nombres, domicilios ni contactos. El cambio desde `BuscarAreaAct` lo
aprobó Lamama el 2026-11-08 ("sin datos personales"): bajar todos los establecimientos para
contarlos después era innecesario para I-015, que solo necesita el conteo.

- `url_cuantificar`: la URL del método, con las actividades, las áreas (claves municipales de
  5 dígitos), el estrato y el token (el revisor lo oculta en todo lo que guarda).
- `interpretar_cuantificar`: suma los conteos por área y se detiene si la respuesta no es de
  Cuantificar (no es una lista, trae campos de más, un `Total` que no es número, o un área o
  una actividad que no se pidió). Un área con `Total` "0" es un dato, no un hueco. Con la
  actividad «0» (todas) la API devuelve la jerarquía completa (sector, subsector, rama…), con cada
  establecimiento una vez por nivel: el total del área es el del nivel de sector y los demás
  niveles deben sumar lo mismo, o se detiene (ver `compartido/denue_niveles.py`).

Fuente de los campos y del ejemplo: página de la API del DENUE del INEGI
(https://www.inegi.org.mx/servicios/api_denue.html), método `Cuantificar`.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from veta.compartido.denue_niveles import nivel_de_actividad, total_del_area

# Lo único que VETA lee de la respuesta del DENUE (R4, RT-13): actividad, área y conteo.
COLUMNAS_CUANTIFICAR = ("AE", "AG", "Total")


def _actividad_valida(actividad: str) -> bool:
    """`0` (todas) o una lista de claves de 2 a 6 dígitos separadas por comas."""
    if actividad == "0":
        return True
    return bool(actividad) and all(parte.isdigit() and 2 <= len(parte) <= 6 for parte in actividad.split(","))


def _areas_validas(areas: Iterable[str]) -> bool:
    """Al menos un área, sin repetidas, cada una de 2, 5 o 9 dígitos (la API las admite)."""
    areas = list(areas)
    return (
        bool(areas)
        and len(set(areas)) == len(areas)
        and all(isinstance(a, str) and a.isdigit() and len(a) in (2, 5, 9) for a in areas)
    )


def url_cuantificar(
    base: str,
    actividades: str,
    areas: Iterable[str],
    estrato: str,
    token: str,
) -> str:
    """URL del método `Cuantificar` de la API del DENUE.

    `actividades` es `0` (todas) o claves de 2 a 6 dígitos separadas por comas; `areas`, las
    claves de área (2 dígitos entidad, 5 municipio, 9 localidad); `estrato` es `0` (todos) o un
    dígito del 1 al 7. El token va como último segmento, y el revisor lo oculta en todo lo que
    guarda.
    """
    if not _actividad_valida(actividades):
        raise ValueError("la actividad del DENUE es «0» o claves de 2 a 6 dígitos separadas por comas")
    areas = list(areas)
    if not _areas_validas(areas):
        raise ValueError("las áreas del DENUE son claves de 2, 5 o 9 dígitos, sin repetidas")
    if estrato not in ("0", "1", "2", "3", "4", "5", "6", "7"):
        raise ValueError("el estrato del DENUE es «0» o un dígito del 1 al 7")
    if not token:
        raise ValueError("el DENUE exige su token")
    base = base.rstrip("/") + "/"
    return f"{base}Cuantificar/{actividades}/{','.join(areas)}/{estrato}/{token}"


def interpretar_cuantificar(
    respuesta: Any,
    actividades: str,
    areas: Iterable[str],
    estrato: str,
) -> dict[str, int]:
    """Conteos por área de una respuesta de `Cuantificar`.

    Suma los `Total` por `AG` (una actividad por fila: con varias actividades el total del área
    es la suma). Se detiene si la respuesta no es la de Cuantificar: no es una lista, trae
    campos que no son `AE`/`AG`/`Total`, un `Total` que no es un entero no negativo, o un área
    o una actividad que no se pidió. El estrato no se valida aquí: ya lo filtró la llamada.
    """
    areas = list(areas)
    if not _actividad_valida(actividades):
        raise ValueError("la actividad del DENUE es «0» o claves de 2 a 6 dígitos separadas por comas")
    if not _areas_validas(areas):
        raise ValueError("las áreas del DENUE son claves de 2, 5 o 9 dígitos, sin repetidas")
    if not isinstance(respuesta, list):
        raise ValueError("la respuesta del DENUE debe ser una lista de conteos")
    pedidas = None if actividades == "0" else set(actividades.split(","))
    conteos: dict[str, int] = {}
    por_nivel: dict[str, dict[int, int]] = {}
    vistos: set[tuple[str, str]] = set()
    for fila in respuesta:
        if not isinstance(fila, Mapping) or set(fila) - set(COLUMNAS_CUANTIFICAR):
            raise ValueError("la respuesta del DENUE trae campos que no son AE, AG y Total")
        ae = fila.get("AE")
        ag = fila.get("AG")
        total = fila.get("Total")
        if not isinstance(ae, str) or not ae:
            raise ValueError("la respuesta del DENUE trae una actividad (AE) vacía")
        if pedidas is not None and ae not in pedidas:
            raise ValueError(f"la respuesta del DENUE trae una actividad (AE) no pedida: {ae}")
        if not isinstance(ag, str) or ag not in areas:
            raise ValueError(f"la respuesta del DENUE trae un área no pedida: {ag}")
        if not isinstance(total, str) or not total.isdigit():
            raise ValueError(f"el Total del DENUE debe ser un entero no negativo, no «{total}»")
        if actividades == "0":
            # «Todas las actividades» devuelve la jerarquía completa (sector, subsector, rama…): cada
            # establecimiento sale una vez por nivel. Se junta por nivel y se cuenta una sola vez.
            if (ag, ae) in vistos:
                raise ValueError(f"la respuesta del DENUE repite la actividad {ae} en el área {ag}")
            vistos.add((ag, ae))
            niveles = por_nivel.setdefault(ag, {})
            nivel = nivel_de_actividad(ae)
            niveles[nivel] = niveles.get(nivel, 0) + int(total)
            continue
        conteos[ag] = conteos.get(ag, 0) + int(total)
    for ag, niveles in por_nivel.items():
        conteos[ag] = total_del_area(ag, niveles)
    return conteos
