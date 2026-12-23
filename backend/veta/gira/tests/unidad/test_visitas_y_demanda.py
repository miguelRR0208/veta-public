"""Unidad: temas de una visita, visitas registradas en VETA y demanda de todo el estado con su cruce (E11).

Lo esperado se calcula desde los datos de la prueba, no se escribe a mano."""

import csv
import io
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

import pytest
from django.conf import settings

from veta.compartido.periodos import desde_meses
from veta.gira.dominio.demanda import (
    DemandaInvalida,
    IndicadorDelTema,
    SenalLeida,
    agregar,
    cruzar,
    desfavorables,
    leer_por_omision,
)
from veta.gira.dominio.visitas import (
    VisitaInvalida,
    VisitaNueva,
    siguiente_id,
    temas_tratados,
    validar_contra_documento,
)

HOY = date(2026, 11, 12)


# ----------------------------------------------------------------------------------------------- visitas


def test_temas_de_una_visita_son_los_de_sus_actores_en_el_documento() -> None:
    afirmaciones = [(1, "agua"), (1, "agua"), (2, "campo"), (3, "seguridad"), (1, None)]
    actores = {1, 2}
    esperados: dict[str, int] = {}
    for actor, tema in afirmaciones:
        if tema and actor in actores:
            esperados[tema] = esperados.get(tema, 0) + 1
    assert dict(temas_tratados(afirmaciones, actores)) == esperados
    assert temas_tratados(afirmaciones, actores)[0] == ("agua", 2)


def test_el_id_de_una_visita_de_veta_es_consecutivo_por_anio() -> None:
    assert siguiente_id(2026, []) == "v-2026-0001"
    assert siguiente_id(2026, ["v-2026-0001", "v-2026-0009", "ev-0003", "v-2025-0040"]) == "v-2026-0010"


def _visita(**cambios: object) -> VisitaNueva:
    datos: dict[str, object] = {
        "actor_id": 1,
        "doc_id": "d-1",
        "cvegeo": "32010",
        "fecha": HOY,
        "fecha_es_publicacion": False,
        "tipo": "gira",
        "acompanantes": (2,),
    }
    datos.update(cambios)
    return VisitaNueva(**datos)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "cambios",
    [
        {"doc_id": " "},  # sin documento público (G1 a G4)
        {"cvegeo": "320"},
        {"acompanantes": (1,)},
        {"acompanantes": (2, 2)},
        {"localidad": "Una\nlínea"},
    ],
)
def test_una_visita_invalida_se_rechaza(cambios: dict[str, object]) -> None:
    with pytest.raises(VisitaInvalida):
        _visita(**cambios)


def test_la_fecha_de_la_nota_debe_ser_la_del_documento_y_no_futura() -> None:
    validar_contra_documento(_visita(), HOY, HOY)
    validar_contra_documento(_visita(fecha_es_publicacion=True), HOY, HOY)
    with pytest.raises(VisitaInvalida):
        validar_contra_documento(_visita(fecha_es_publicacion=True), HOY - timedelta(days=1), HOY)
    with pytest.raises(VisitaInvalida):
        validar_contra_documento(_visita(fecha=HOY + timedelta(days=1)), None, HOY)


# ----------------------------------------------------------------------------------------------- demanda

SENALES = [
    SenalLeida("32010", "agua", "queja", 1, date(2026, 10, 1), False),
    SenalLeida("32010", "agua", "peticion", 1, date(2026, 10, 1), False),  # mismo documento: cuenta una vez
    SenalLeida("32010", "agua", "queja", 2, date(2026, 10, 5), True),
    SenalLeida("32010", "seguridad", "queja", 3, date(2026, 9, 1), False),
    SenalLeida("32017", "agua", "queja", 4, date(2026, 10, 2), False),
    SenalLeida("32017", "agua", "queja", 5, date(2025, 1, 2), False),  # fuera del periodo de 12 meses
]


def _esperado(senales: list[SenalLeida]) -> dict[tuple[str, str], tuple[int, int]]:
    docs: dict[tuple[str, str], dict[int, bool]] = {}
    for s in senales:
        docs.setdefault((s.cvegeo, s.tema), {})[s.documento_id] = s.medio_propio
    return {k: (len(v), sum(v.values())) for k, v in docs.items()}


def test_la_demanda_cuenta_documentos_distintos_por_tema_y_municipio() -> None:
    desde = desde_meses(12, HOY)
    dentro = [s for s in SENALES if desde is None or s.fecha >= desde]
    esperado = _esperado(dentro)
    d = agregar(SENALES, desde=desde)
    obtenido = {
        (m.clave, c.clave): (c.documentos, c.en_medio_propio) for m in d.por_municipio for c in m.detalle
    }
    assert obtenido == esperado
    assert (d.documentos, d.en_medio_propio, d.municipios) == (
        len({s.documento_id for s in dentro}),
        len({s.documento_id for s in dentro if s.medio_propio}),
        len({s.cvegeo for s in dentro}),
    )
    # Ranking: más documentos primero, empate por clave.
    assert [t.clave for t in d.por_tema] == ["agua", "seguridad"]
    assert [m.clave for m in d.por_tema[0].detalle] == ["32010", "32017"]


def test_por_tema_y_por_municipio_cuentan_lo_mismo() -> None:
    d = agregar(SENALES)
    por_municipio = {(m.clave, c.clave): c.documentos for m in d.por_municipio for c in m.detalle}
    por_tema = {(c.clave, t.clave): c.documentos for t in d.por_tema for c in t.detalle}
    assert por_municipio == por_tema


def test_desfavorables_es_el_quintil_adverso_con_empates() -> None:
    valores: dict[str, Fraction | None] = {
        f"320{i:02d}": Fraction(i) for i in range(1, 11)
    }  # 10 municipios: el quintil son 2
    valores["32099"] = None
    assert desfavorables(valores, "mas_es_peor") == {"32010", "32009"}
    assert desfavorables(valores, "mas_es_mejor") == {"32001", "32002"}
    valores["32011"] = Fraction(9)  # empate con el corte: entra
    assert "32011" in desfavorables(valores, "mas_es_peor")
    with pytest.raises(DemandaInvalida):
        desfavorables(valores, "neutro")
    assert desfavorables({}, "mas_es_peor") == frozenset()


def test_el_cruce_coincide_con_documentos_de_todos_los_medios_y_quintil_adverso() -> None:
    d = agregar(SENALES)
    # Agua entubada (más es mejor): 32010 la peor; 5 municipios, el quintil es 1.
    valores = {
        "32010": Fraction(50),
        "32017": Fraction(90),
        "32020": Fraction(95),
        "32030": Fraction(99),
        "32040": Fraction(97),
    }
    ind = IndicadorDelTema("agua", "I-050.X", "Agua entubada", "mas_es_mejor", "2025", valores)
    filas = {f.cvegeo: f for f in cruzar(d, [ind], minimo_documentos=1)}
    malos = desfavorables(valores, "mas_es_mejor")
    esperado = _esperado(SENALES)
    for cvegeo, f in filas.items():
        docs, propios = esperado[(cvegeo, "agua")]
        assert (f.documentos, f.en_medio_propio, f.desfavorable) == (docs, propios, cvegeo in malos)
        assert f.coincide == (cvegeo in malos and docs >= 1)
    assert filas["32010"].coincide and not filas["32017"].coincide
    # El medio propio cuenta como cualquier medio (C-19): con mínimo 2 alcanzan sus 2 documentos, con 3 no.
    assert {f.cvegeo: f for f in cruzar(d, [ind], minimo_documentos=2)}["32010"].coincide
    assert not {f.cvegeo: f for f in cruzar(d, [ind], minimo_documentos=3)}["32010"].coincide
    with pytest.raises(DemandaInvalida):
        cruzar(d, [ind], minimo_documentos=0)


def test_la_semilla_por_omision_es_valida() -> None:
    ruta = Path(settings.BASE_DIR) / "catalogos" / "indicador_demanda_por_omision.csv"
    with ruta.open(encoding="utf-8") as f:
        pares = leer_por_omision(csv.DictReader(f))
    assert ("agua", "I-050.PCN_VPH_AGUADV") in pares and len(pares) == len(set(pares))
    with pytest.raises(DemandaInvalida):
        leer_por_omision(csv.DictReader(io.StringIO("tema,indicador\nagua,I-1\nagua,I-1\n")))
    with pytest.raises(DemandaInvalida):
        leer_por_omision(csv.DictReader(io.StringIO("tema,indicador\n,I-1\n")))


def test_desde_meses() -> None:
    assert desde_meses(0, HOY) is None
    assert desde_meses(12, HOY) == date(2025, 11, 12)
    assert desde_meses(3, date(2026, 5, 31)) == date(2026, 2, 28)
    with pytest.raises(ValueError):
        desde_meses(-1, HOY)
