"""Unidad: planilla ganadora con coaliciones reconocidas en los cómputos (C-23)."""

from fractions import Fraction

from veta.territorial.dominio.ganadores import Columna, ganador, planillas, por_territorio


def _fresnillo_2024() -> list[Columna]:
    """Las columnas reales de Fresnillo, ayuntamiento 2024 (cómputo del IEEZ)."""
    datos = {
        "MORENA": ("partido", 28106),
        "PRI": ("partido", 26880),
        "PAN": ("partido", 12761),
        "MC": ("partido", 5059),
        "PAN_PRI_PRD": ("combinacion", 4768),
        "NULOS": ("nulo", 3663),
        "PVEM": ("partido", 3213),
        "PRD": ("partido", 2948),
        "PT": ("partido", 2755),
        "PVEM_MORENA": ("combinacion", 1673),
        "FMZ": ("partido", 1034),
        "PAN_PRI": ("combinacion", 820),
        "NAZ": ("partido", 731),
        "RPZ": ("partido", 681),
        "PES": ("partido", 585),
        "PAN_PRD": ("combinacion", 158),
        "MAZ": ("partido", 138),
        "PRI_PRD": ("combinacion", 101),
        "NOREG": ("no_registrado", 75),
        "PT_NAZ_PES": ("combinacion", 36),
        "NAZ_PES": ("combinacion", 23),
        "PT_NAZ": ("combinacion", 18),
        "PT_PES": ("combinacion", 10),
    }
    return [Columna(c, t, v) for c, (t, v) in datos.items()]


def test_la_coalicion_suma_sus_partidos_y_combinaciones() -> None:
    g = ganador(_fresnillo_2024())
    assert g is not None
    assert g.planilla.partidos == ("pri", "pan", "prd")
    assert g.planilla.principal == "pri"
    assert g.planilla.votos == 26880 + 12761 + 2948 + 4768 + 820 + 158 + 101
    assert g.votacion_total == 96_236
    assert g.porcentaje == Fraction(g.planilla.votos, 96_236)
    segunda = planillas(_fresnillo_2024())[1]
    assert segunda.partidos == ("morena", "pvem") and segunda.votos == 28106 + 3213 + 1673


def test_una_combinacion_sin_votos_no_une_partidos() -> None:
    columnas = [
        Columna("PAN", "partido", 50),
        Columna("PRI", "partido", 40),
        Columna("PAN_PRI", "combinacion", 0),
        Columna("MORENA", "partido", 70),
    ]
    g = ganador(columnas)
    assert g is not None and g.planilla.partidos == ("morena",)


def test_independiente_y_sin_votos() -> None:
    columnas = [
        Columna("CAND_IND_1", "independiente", 90),
        Columna("PAN", "partido", 10),
        Columna("NULOS", "nulo", 0),
    ]
    g = ganador(columnas)
    assert g is not None and g.planilla.independiente and g.planilla.partidos == ("CAND_IND_1",)
    assert ganador([Columna("PAN", "partido", 0)]) is None
    assert por_territorio([("32010", "PAN", "partido", 5), ("32017", "PRI", "partido", 0)]) == {
        "32010": ganador([Columna("PAN", "partido", 5)]),
        "32017": None,
    }
