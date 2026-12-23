"""Rupturas metodológicas y confiabilidad baja (E7, Sesión 1, RT-15, R11).

- **Ruptura:** dos cifras solo se comparan si usan la misma versión metodológica y caen del mismo lado
  de cada fecha de ruptura. La del SESNSP es 2026-01-01: la serie nueva no se compara con los años
  previos (el conjunto la trae en `revision_conjuntos.json`, clave `rupturas`). Un periodo que cruza una
  ruptura no es comparable con ninguno.
- **Confiabilidad baja y CV alto:** siempre visibles, nunca ocultos. Una fuente de confiabilidad baja
  (RNPDNO, F-17) marca sus cifras como `cuestionado`; un CV de 30% o más marca `precision_baja`
  (`dom_tipo_marca`). Las marcas viajan con el valor hasta la pantalla (RF-M1-09).

Quién lo usa hoy: `marcas_visibles` lo usa el comparador (UI-05). `comparables`, `cruza_ruptura` y
`advertencia_confiabilidad` son las primitivas que esperan las tendencias y la consistencia (E8): el
comparador solo junta cifras del mismo periodo y la misma versión metodológica, así que no cruza rupturas.
El umbral de CV vive en `veta.compartido.calidad`, compartido con la ingesta y con «lo que destaca».
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from veta.compartido.calidad import UMBRAL_CV_PRECISION_BAJA

CONFIABILIDADES = ("alta", "media", "baja")


def _lado(inicio: date, fin: date, ruptura: date) -> str | None:
    """De qué lado de una ruptura cae un periodo; None si el periodo la cruza."""
    if fin < ruptura:
        return "antes"
    if inicio >= ruptura:
        return "desde"
    return None


def cruza_ruptura(
    inicio_a: date,
    fin_a: date,
    inicio_b: date,
    fin_b: date,
    rupturas: tuple[date, ...] = (),
) -> bool:
    """True si una ruptura metodológica separa los dos periodos (o uno la cruza)."""
    for ruptura in rupturas:
        lado_a = _lado(inicio_a, fin_a, ruptura)
        lado_b = _lado(inicio_b, fin_b, ruptura)
        if lado_a is None or lado_b is None or lado_a != lado_b:
            return True
    return False


def comparables(
    *,
    version_a: str,
    version_b: str,
    inicio_a: date,
    fin_a: date,
    inicio_b: date,
    fin_b: date,
    rupturas: tuple[date, ...] = (),
) -> bool:
    """Dos cifras se comparan solo con la misma metodología y sin ruptura entre sus periodos (R11)."""
    if version_a != version_b:
        return False
    return not cruza_ruptura(inicio_a, fin_a, inicio_b, fin_b, rupturas)


def advertencia_confiabilidad(confiabilidad: str | None) -> str | None:
    """Aviso que acompaña a una cifra de confiabilidad baja; None en los demás casos (RT-15)."""
    if confiabilidad is not None and confiabilidad not in CONFIABILIDADES:
        raise ValueError(f"La confiabilidad «{confiabilidad}» no es una de {sorted(CONFIABILIDADES)}")
    if confiabilidad == "baja":
        return "Confiabilidad baja: la cifra se muestra con reserva y nunca se oculta"
    return None


def marcas_visibles(
    *,
    cv: Decimal | None,
    confiabilidad: str | None,
    marcas: Iterable[str] = (),
) -> tuple[str, ...]:
    """Marcas de calidad de un valor: las que trae, más `precision_baja` y `cuestionado` si tocan."""
    if confiabilidad is not None and confiabilidad not in CONFIABILIDADES:
        raise ValueError(f"La confiabilidad «{confiabilidad}» no es una de {sorted(CONFIABILIDADES)}")
    todas = list(marcas)
    if cv is not None and cv >= UMBRAL_CV_PRECISION_BAJA and "precision_baja" not in todas:
        todas.append("precision_baja")
    if confiabilidad == "baja" and "cuestionado" not in todas:
        todas.append("cuestionado")
    return tuple(dict.fromkeys(todas))
