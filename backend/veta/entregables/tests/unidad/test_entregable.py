"""Unidad: reglas del entregable (E5, sesión 3; RF-G-08, RT-08, R7, L-05, IC-17).

Ningún valor esperado se escribe a mano cuando sale de un cálculo: se arma desde los mismos datos de prueba.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from veta.entregables.dominio.entregable import (
    COMPONENTES,
    FORMATOS,
    MARCA,
    Cita,
    EntregableInvalido,
    EnVeda,
    Fuente,
    HallazgoParaEntregable,
    NoExportable,
    Solicitud,
    componente_dominante,
    elegir_exportables,
    en_veda,
    fecha_larga,
    huella,
    marca,
    nombre_archivo,
    ordenar_destacados,
    ordenar_hallazgos,
    primeros,
    textos_fuentes,
    validar_veda,
)

# ------------------------------------------------------------------------------------------- solicitud


def test_formatos_acordados_el_5_nov() -> None:
    assert FORMATOS == {
        "resumen_municipal": ("pdf", "png"),
        "hallazgos": ("pdf", "png"),
        "diagnostico": ("pdf", "csv", "xlsx"),
        "escenarios": ("pdf", "csv", "xlsx"),
        # E9, sesión 4 (decisión del 11 nov): los dos en PDF y PNG
        "reporte_semanal": ("pdf", "png"),
        "ficha_rival": ("pdf", "png"),
        # E11, sesión 3: como el resumen municipal
        "resumen_informativo": ("pdf", "png"),
    }


LUNES = date(2026, 11, 2)
EXTRA: dict[str, dict[str, object]] = {
    "resumen_municipal": {"cvegeo": "32010"},
    "resumen_informativo": {"cvegeo": "32010"},
    "escenarios": {"escenario_id": 3},
    "reporte_semanal": {"semana": LUNES},
    "ficha_rival": {"actor": "actor_b"},
}


@pytest.mark.parametrize(("tipo", "formato"), [(t, f) for t, fs in FORMATOS.items() for f in fs])
def test_cada_formato_admitido(tipo: str, formato: str) -> None:
    extra = EXTRA.get(tipo, {})
    s = Solicitud(tipo, formato, "  Equipo de comunicación ", **extra)  # type: ignore[arg-type]
    assert s.destinatario == "Equipo de comunicación"


@pytest.mark.parametrize(
    ("tipo", "formato", "extra"),
    [
        ("resumen_municipal", "csv", {"cvegeo": "32010"}),  # sin tabla
        ("diagnostico", "png", {}),  # el PNG es solo para lo que se manda por mensajería
        ("reporte_semanal", "pdf", {}),  # sin semana
        ("reporte_semanal", "pdf", {"semana": LUNES + timedelta(days=1)}),  # no es lunes
        ("ficha_rival", "pdf", {}),  # sin rival
        ("ficha_rival", "pdf", {"actor": "Actor B"}),  # no es una clave
        ("diagnostico", "pdf", {"semana": LUNES}),  # solo el reporte lleva semana
        ("diagnostico", "pdf", {"actor": "actor_b"}),  # solo la ficha lleva actor
        ("resumen_municipal", "pdf", {}),  # sin municipio
        ("resumen_municipal", "pdf", {"cvegeo": "32"}),  # el estado no tiene resumen municipal
        ("escenarios", "pdf", {}),  # sin escenario
        ("escenarios", "pdf", {"escenario_id": 0}),
        ("hallazgos", "pdf", {"hallazgos": ()}),  # selección vacía
        ("hallazgos", "pdf", {"hallazgos": ("H-1",)}),
        ("diagnostico", "pdf", {"hallazgos": ("r-1",)}),  # solo la vista de hallazgos elige
    ],
)
def test_solicitudes_invalidas(tipo: str, formato: str, extra: dict[str, object]) -> None:
    with pytest.raises(EntregableInvalido):
        Solicitud(tipo, formato, "Equipo", **extra)  # type: ignore[arg-type]


@pytest.mark.parametrize("destinatario", ["", "   ", "x" * 121, "Equipo\nde campaña"])
def test_destinatario_obligatorio_corto_y_en_una_linea(destinatario: str) -> None:
    with pytest.raises(EntregableInvalido):
        Solicitud("diagnostico", "pdf", destinatario)


def test_la_seleccion_quita_repetidos_y_conserva_el_orden() -> None:
    s = Solicitud("hallazgos", "pdf", "Equipo", hallazgos=("r-2", "h-1", "r-2"))
    assert s.hallazgos == ("r-2", "h-1")


def test_parametros_ida_y_vuelta() -> None:
    for s in (
        Solicitud("resumen_municipal", "png", "Equipo", cvegeo="32010"),
        Solicitud("escenarios", "xlsx", "Equipo", escenario_id=7),
        Solicitud("hallazgos", "pdf", "Equipo", hallazgos=("r-1", "p-2")),
        Solicitud("hallazgos", "pdf", "Equipo"),
    ):
        assert Solicitud.desde_parametros(s.tipo, s.formato, s.destinatario, s.parametros()) == s


# ------------------------------------------------------------------------------------------------ veda

JORNADA = date(2027, 6, 6)


@pytest.mark.parametrize(
    ("hoy", "dias", "esperado"),
    [
        (JORNADA - timedelta(days=4), 3, False),
        (JORNADA - timedelta(days=3), 3, True),
        (JORNADA, 3, True),  # la veda llega hasta el cierre de las casillas: incluye la jornada
        (JORNADA + timedelta(days=1), 3, False),
        (JORNADA, 0, True),
        (JORNADA - timedelta(days=1), 0, False),
    ],
)
def test_en_veda(hoy: date, dias: int, esperado: bool) -> None:
    assert en_veda(hoy, JORNADA, dias) is esperado


def test_sin_jornada_no_hay_veda() -> None:
    assert en_veda(JORNADA, None, 3) is False


def test_la_veda_bloquea_solo_lo_que_trae_encuestas() -> None:
    validar_veda(con_encuestas=False, hoy=JORNADA, fecha_jornada=JORNADA, dias_veda=3)
    validar_veda(con_encuestas=True, hoy=JORNADA + timedelta(days=1), fecha_jornada=JORNADA, dias_veda=3)
    with pytest.raises(EnVeda, match="veda"):
        validar_veda(con_encuestas=True, hoy=JORNADA, fecha_jornada=JORNADA, dias_veda=3)


# -------------------------------------------------------------------------------- exportables (R7)


def _h(
    hid: str, estado: str = "revisado", *, caducado: bool = False, **otros: object
) -> HallazgoParaEntregable:
    base: dict[str, object] = {"confianza": "media", "fecha": date(2026, 11, 1)}
    base.update(otros)
    return HallazgoParaEntregable(hid, estado, caducado, base["confianza"], base["fecha"])  # type: ignore[arg-type]


def test_sin_seleccion_salen_solo_los_revisados_vigentes() -> None:
    todos = [_h("r-1"), _h("r-2", "borrador"), _h("r-3", caducado=True), _h("r-4", "descartado"), _h("h-5")]
    assert [h.hallazgo_id for h in elegir_exportables(todos, None)] == ["r-1", "h-5"]


def test_una_seleccion_con_algo_no_exportable_no_sale() -> None:
    todos = [_h("r-1"), _h("r-2", "borrador"), _h("r-3", caducado=True)]
    with pytest.raises(NoExportable, match=r"r-2.*r-3"):
        elegir_exportables(todos, ("r-1", "r-2", "r-3"))
    with pytest.raises(NoExportable, match="r-9"):
        elegir_exportables(todos, ("r-1", "r-9"))
    assert [h.hallazgo_id for h in elegir_exportables(todos, ("r-1",))] == ["r-1"]


def test_sin_exportables_no_hay_entregable_de_hallazgos() -> None:
    with pytest.raises(NoExportable):
        elegir_exportables([_h("r-1", "borrador")], None)


# ------------------------------------------------------------------------------- selección y topes


def test_hallazgos_del_resumen_por_confianza_y_luego_lo_mas_reciente() -> None:
    hs = [
        _h("r-1", confianza="media", fecha=date(2026, 11, 3)),
        _h("r-2", confianza="alta", fecha=date(2026, 10, 1)),
        _h("r-3", confianza="baja", fecha=date(2026, 11, 4)),
        _h("r-4", confianza="alta", fecha=date(2026, 11, 2)),
        _h("r-5", confianza="media", fecha=date(2026, 11, 3)),
    ]
    ordenados = ordenar_hallazgos(hs)
    assert [h.hallazgo_id for h in ordenados] == ["r-4", "r-2", "r-1", "r-5", "r-3"]
    elegidos, resto = primeros(ordenados, 4)
    assert (len(elegidos), resto) == (4, len(hs) - 4)


def test_destacados_primero_los_de_necesidad_y_los_extremos() -> None:
    claves = [
        ("I-2", "cambio_fuerte", True),
        ("I-1", "extremo_alto", False),
        ("I-3", "extremo_bajo", True),
        ("I-0", "cambio_fuerte", False),
    ]
    orden = ordenar_destacados(claves, clave=lambda d: d)
    assert orden == [claves[2], claves[0], claves[1], claves[3]]


# --------------------------------------------------------------------------- componente dominante


def test_componente_dominante_es_el_que_mas_aporta_al_indice() -> None:
    pesos = {
        "oportunidad": Decimal(40),
        "peso_electoral": Decimal(25),
        "necesidad": Decimal(20),
        "deficit_atencion": Decimal(15),
    }
    valores = {
        "oportunidad": Decimal("0.1"),
        "peso_electoral": Decimal("0.9"),
        "necesidad": Decimal("0.5"),
        "deficit_atencion": None,
    }
    aportes = {k: pesos[k] * v for k, v in valores.items() if v is not None}
    assert componente_dominante(valores, pesos) == max(aportes, key=lambda k: aportes[k])


def test_empate_en_el_orden_de_los_componentes_y_sin_valores_no_hay() -> None:
    pesos = dict.fromkeys(COMPONENTES, Decimal(25))
    assert componente_dominante(dict.fromkeys(COMPONENTES, Decimal("0.5")), pesos) == next(iter(COMPONENTES))
    assert componente_dominante(dict.fromkeys(COMPONENTES), pesos) is None


# -------------------------------------------------------------------------- marca, fuentes, archivo


def test_marca_de_uso_interno_con_campana_y_fecha() -> None:
    texto = marca("Campaña A", date(2026, 11, 5))
    assert texto == f"{MARCA} · Campaña A · {fecha_larga(date(2026, 11, 5))}"
    assert fecha_larga(date(2026, 11, 5)) == "5 de noviembre de 2026"


def test_fuentes_sin_repetir_y_ordenadas() -> None:
    eic = Fuente("INEGI", "Encuesta Intercensal 2025", date(2025, 3, 15), None)
    ieez = Fuente("IEEZ", "Cómputos 2024", None, date(2024, 6, 9))
    sin_fechas = Fuente("SEP", "Formato 911", None, None)
    textos = textos_fuentes([eic, ieez, eic, sin_fechas], ["Medio: El Sol de Zacatecas"])
    assert textos == tuple(
        sorted(
            {
                f"INEGI · Encuesta Intercensal 2025 · corte {fecha_larga(date(2025, 3, 15))}",
                f"IEEZ · Cómputos 2024 · publicada el {fecha_larga(date(2024, 6, 9))}",
                "SEP · Formato 911",
                "Medio: El Sol de Zacatecas",
            }
        )
    )


def test_cita_rotula_la_fecha_de_publicacion_de_la_nota() -> None:
    nota = Cita("El Sol de Zacatecas", date(2026, 10, 3), True, "§4")
    evento = Cita("Imagen", date(2026, 10, 2), False, None)
    dato = Cita("INEGI · Encuesta Intercensal 2025", None, False, "periodo 2025")
    assert nota.texto() == f"El Sol de Zacatecas · publicada el {fecha_larga(date(2026, 10, 3))} · §4"
    assert evento.texto() == f"Imagen · del {fecha_larga(date(2026, 10, 2))}"
    assert dato.texto() == "INEGI · Encuesta Intercensal 2025 · periodo 2025"


def test_nombre_de_archivo_y_huella() -> None:
    momento = datetime(2026, 11, 5, 15, 30, 12)
    assert nombre_archivo("resumen_municipal", "pdf", momento, "32010") == (
        "veta-resumen_municipal-32010-20261105-153012.pdf"
    )
    assert nombre_archivo("diagnostico", "xlsx", momento, None) == "veta-diagnostico-20261105-153012.xlsx"
    assert huella(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_reporte_y_ficha_guardan_y_recuperan_sus_parametros() -> None:
    for tipo, extra in (("reporte_semanal", EXTRA["reporte_semanal"]), ("ficha_rival", EXTRA["ficha_rival"])):
        s = Solicitud(tipo, "pdf", "Equipo", **extra)  # type: ignore[arg-type]
        assert Solicitud.desde_parametros(tipo, "pdf", "Equipo", s.parametros()) == s
        assert s.clave in (LUNES.isoformat(), "actor_b")


def test_la_semana_del_reporte_debe_estar_cerrada() -> None:
    from veta.entregables.dominio.entregable import ultima_semana_cerrada, validar_semana

    hoy = LUNES + timedelta(days=9)  # miércoles de la semana siguiente
    ultima = ultima_semana_cerrada(hoy)
    assert ultima.weekday() == 0 and ultima + timedelta(days=6) < hoy <= ultima + timedelta(days=13)
    validar_semana(ultima, hoy)
    with pytest.raises(EntregableInvalido):
        validar_semana(ultima + timedelta(weeks=1), hoy)
