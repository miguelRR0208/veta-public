"""Valor canónico de un indicador (IC-14): la cifra con su precisión y sus marcas, y su periodo.

Los estimadores llegan de plata como texto exacto y pasan a Decimal sin redondeo. Las marcas viajan con el
valor hasta la pantalla (RF-M1-09): las de plata, más `censo_completo` (sin error de muestra) y `cuestionado`
(muestra insuficiente). Un valor con marca nunca se oculta.
"""

import calendar
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

ESTIMADORES = ("valor", "error_estandar", "limite_inferior", "limite_superior", "cv")


class ValorInvalido(ValueError):
    pass


@dataclass(frozen=True)
class ValorCanonico:
    valor: Decimal | None
    error_estandar: Decimal | None
    limite_inferior: Decimal | None
    limite_superior: Decimal | None
    cv: Decimal | None
    marcas: tuple[str, ...]


def _decimal(nombre: str, texto: str | None) -> Decimal | None:
    if texto is None or texto == "":
        return None
    try:
        numero = Decimal(texto)
    except InvalidOperation as error:
        raise ValorInvalido(f"{nombre}: «{texto}» no es un número") from error
    if not numero.is_finite():
        raise ValorInvalido(f"{nombre}: «{texto}» no es un número finito")
    return numero


def armar_valor(
    estimadores: Mapping[str, str | None],
    *,
    marcas: Iterable[str],
    censo_completo: bool,
    muestra_insuficiente: bool,
) -> ValorCanonico:
    numeros = {nombre: _decimal(nombre, estimadores.get(nombre)) for nombre in ESTIMADORES}
    todas = [*marcas]
    if censo_completo:
        todas.append("censo_completo")
    if muestra_insuficiente:
        todas.append("cuestionado")
    return ValorCanonico(
        valor=numeros["valor"],
        error_estandar=numeros["error_estandar"],
        limite_inferior=numeros["limite_inferior"],
        limite_superior=numeros["limite_superior"],
        cv=numeros["cv"],
        marcas=tuple(dict.fromkeys(todas)),
    )


def periodo_de_corte(fecha: date) -> tuple[date, date, str]:
    """Una encuesta o un censo se refiere a un día (su fecha de referencia): periodo de un día y,
    como etiqueta, el año."""
    return fecha, fecha, str(fecha.year)


def periodo_semestral(fecha: date) -> tuple[date, date, str]:
    """Periodo de un semestre (E7, Sesión 2, I-015 DENUE): del primer día del semestre al último,
    con etiqueta `AAAA-S1` o `AAAA-S2` (el primer semestre de 2026 es `2026-S1`)."""
    if fecha.month <= 6:
        return date(fecha.year, 1, 1), date(fecha.year, 6, 30), f"{fecha.year}-S1"
    return date(fecha.year, 7, 1), date(fecha.year, 12, 31), f"{fecha.year}-S2"


def periodo_trimestral(fecha: date) -> tuple[date, date, str]:
    """Periodo de un trimestre (E7, Sesión 2, I-061 remesas): del primer día del trimestre al
    último, con etiqueta `AAAA-Tn` (el primer trimestre de 2026 es `2026-T1`).

    Banxico fecha cada dato el primer día de su trimestre (`01/01/2013`, `01/04/2013`...), así que
    cualquier fecha dentro del trimestre da el mismo periodo; la etiqueta se calcula, no se escribe.
    """
    trimestre = (fecha.month - 1) // 3 + 1
    inicio = date(fecha.year, (trimestre - 1) * 3 + 1, 1)
    ultimo_mes = trimestre * 3
    fin = date(fecha.year, ultimo_mes, calendar.monthrange(fecha.year, ultimo_mes)[1])
    return inicio, fin, f"{fecha.year}-T{trimestre}"


def periodo_de_quincena(fecha: date) -> tuple[date, date, str]:
    """Periodo de una quincena del Monitor de Sequía (E7, Sesión 1, Q5).

    La quincena 1 va del día 1 al 15; la quincena 2, del 16 al último día del mes. La etiqueta es
    `AAAA-MM-Q1` o `AAAA-MM-Q2` (la primera quincena de enero de 2026 es `2026-01-Q1`).
    """
    if fecha.day <= 15:
        return (
            date(fecha.year, fecha.month, 1),
            date(fecha.year, fecha.month, 15),
            (f"{fecha.year}-{fecha.month:02d}-Q1"),
        )
    ultimo = calendar.monthrange(fecha.year, fecha.month)[1]
    return (
        date(fecha.year, fecha.month, 16),
        date(fecha.year, fecha.month, ultimo),
        f"{fecha.year}-{fecha.month:02d}-Q2",
    )
