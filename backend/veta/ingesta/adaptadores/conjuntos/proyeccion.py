"""¿La proyección de un archivo es la del INEGI (EPSG:6372, Lambert cónica conforme de México)?

El Marco Geoestadístico Integrado 2025 declara su proyección sin código EPSG («MEXICO_ITRF_2008_LCC», datum
ITRF2008), mientras que los archivos estatales del mismo producto declaran EPSG:6372 (datum «Mexico
ITRF2008»). Para no adivinar, se comparan uno por uno el método, sus parámetros, las unidades y el elipsoide;
solo si todo coincide se considera 6372, sin transformar coordenadas.
"""

import math

from pyproj import CRS
from pyproj.exceptions import CRSError

_REFERENCIA = CRS.from_epsg(6372)
_TOLERANCIA = 1e-9


def _parametros(crs: CRS) -> dict[str, float] | None:
    operacion = crs.coordinate_operation
    if operacion is None:
        return None
    return {p.name: float(p.value) for p in operacion.params}


def coincide_con_6372(crs: object) -> bool:
    if crs is None:
        return False
    try:
        candidato = CRS.from_user_input(crs)
    except CRSError:
        return False
    if not candidato.is_projected:
        return False
    operacion, referencia = candidato.coordinate_operation, _REFERENCIA.coordinate_operation
    if operacion is None or referencia is None or operacion.method_name != referencia.method_name:
        return False
    propios, esperados = _parametros(candidato), _parametros(_REFERENCIA)
    if propios is None or esperados is None or propios.keys() != esperados.keys():
        return False
    if any(not math.isclose(propios[k], esperados[k], abs_tol=_TOLERANCIA) for k in esperados):
        return False
    elipsoide, esperado = candidato.ellipsoid, _REFERENCIA.ellipsoid
    if elipsoide is None or esperado is None:
        return False
    return (
        math.isclose(elipsoide.semi_major_metre, esperado.semi_major_metre, abs_tol=1e-6)
        and math.isclose(elipsoide.inverse_flattening, esperado.inverse_flattening, abs_tol=1e-9)
        and candidato.axis_info[0].unit_name == _REFERENCIA.axis_info[0].unit_name
    )
