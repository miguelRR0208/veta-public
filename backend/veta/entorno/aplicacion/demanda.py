"""Demanda ciudadana de un municipio (E10, sesión 2; RF-M2-04, UI-04).

Señales de queja, petición o problema reportado que el operador marcó en fragmentos públicos, agregadas por
tema y mes. Es señal de quien publica, nunca encuesta ni medición de opinión (R10, R11): cada cifra lleva el
número de documentos y cuántos son de medio propio (R8). Sin nombres de personas (R5). La vista estatal es de
E11. `EntornoConfig.ready()` conecta el lector del ORM (patrón de ADR-039).
"""

import calendar
import re
from datetime import date

from veta.entorno.puertos.captura import LectorDemanda, SenalesMunicipio

PERIODOS = (0, 3, 6, 12)  # meses hacia atrás; 0 = todo
LIMITE_RECIENTES = 20
_CVEGEO = re.compile(r"\d{5}")

_lector: LectorDemanda | None = None


class ClaveNoValida(ValueError):
    pass


def configurar(lector: LectorDemanda | None) -> None:
    global _lector
    _lector = lector


def desde_de(meses: int, hoy: date) -> date | None:
    """Primer día del periodo: `meses` meses antes de hoy (el mismo día; fin de mes si no existe)."""
    if meses not in PERIODOS:
        raise ClaveNoValida(f"El periodo debe ser uno de {PERIODOS} meses")
    if meses == 0:
        return None
    anio, mes = divmod(hoy.year * 12 + hoy.month - 1 - meses, 12)
    mes += 1
    return date(anio, mes, min(hoy.day, calendar.monthrange(anio, mes)[1]))


def demanda_del_municipio(
    cvegeo: str, *, meses: int, hoy: date, lector: LectorDemanda | None = None
) -> SenalesMunicipio:
    if not _CVEGEO.fullmatch(cvegeo):
        raise ClaveNoValida(f"«{cvegeo}» no es una clave de municipio de cinco dígitos")
    actual = lector or _lector
    if actual is None:
        raise RuntimeError(
            "Lector de demanda sin configurar: EntornoConfig.ready() debe llamar a configurar()"
        )
    return actual.demanda_municipio(cvegeo, desde_de(meses, hoy), LIMITE_RECIENTES)
