"""E11, sesión 3: reglas `prioritario_sin_atencion` y `coincidencia_demanda` (dominio puro, sintéticos)."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from veta.hallazgos.dominio.gira import (
    CoincidenciaLeida,
    DemandaLeida,
    GiraCandidato,
    PrioritarioSinVisita,
    coincidencias_demanda,
    prioritarios_sin_atencion,
    reglas_gira,
)
from veta.hallazgos.dominio.hallazgo import Evidencia

HOY = date(2026, 11, 12)
INICIO = HOY - timedelta(days=89)
VALOR = Evidencia("indicador_valor", 501, "501")
AFIRMACION = Evidencia("afirmacion", 7, "l01-007")
EVENTO = Evidencia("evento", 3, "ev-0003")


def _prioritario(**cambios: object) -> PrioritarioSinVisita:
    base = PrioritarioSinVisita(
        lugar=2,
        cvegeo="32010",
        municipio="Municipio Uno",
        clasificacion="ignorado",
        indice=Decimal("71.25"),
        aporte_atencion=Decimal("15"),
        menciones=0,
        documentos=0,
        ultima_visita=None,
        ultima_es_publicacion=None,
        evidencia=(VALOR,),
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


def _gira(*prioritarios: PrioritarioSinVisita, suficiente: bool = True) -> GiraCandidato:
    return GiraCandidato(
        candidato_id=9,
        candidato="Actor A",
        inicio=INICIO,
        fin=HOY,
        documentos_base=43 if suficiente else 5,
        minimo=20,
        suficiente=suficiente,
        con_indice=58,
        prioritarios_n=10,
        prioritarios=prioritarios,
    )


def test_ignorado_sin_visita_registrada() -> None:
    [h] = prioritarios_sin_atencion(_gira(_prioritario()), hoy=HOY, dias=180)
    assert h.clave_regla == "prioritario_sin_atencion:32010:ignorado"
    assert h.tipo == "prioritario_sin_atencion" and h.confianza == "media"
    assert h.oracion == (
        "Municipio Uno es el prioritario n.º 2 de la campaña y Actor A no tiene visitas ni menciones "
        "publicadas en los últimos 90 días; no hay una visita suya registrada."
    )
    assert h.evidencia == (VALOR,) and h.actores == (9,) and h.municipios == ("32010",)
    assert h.caducidad == HOY + timedelta(days=180)
    assert h.base_calculo is not None
    assert "lugar 2 de 58 municipios con índice (71.3 puntos; el déficit de atención aporta 15 de ellos)" in (
        h.base_calculo
    )
    assert "43 documentos en el estado (mínimo 20)" in h.base_calculo
    assert "no es la agenda de nadie" in h.base_calculo


def test_solo_de_palabra_con_la_fecha_de_la_nota_rotulada() -> None:
    p = _prioritario(
        clasificacion="solo_de_palabra",
        menciones=3,
        documentos=2,
        ultima_visita=date(2026, 5, 4),
        ultima_es_publicacion=True,
        evidencia=(VALOR, AFIRMACION, EVENTO),
    )
    [h] = prioritarios_sin_atencion(_gira(p), hoy=HOY, dias=180)
    assert h.clave_regla == "prioritario_sin_atencion:32010:solo_de_palabra"
    assert h.oracion == (
        "Municipio Uno es el prioritario n.º 2 de la campaña y Actor A no tiene visitas publicadas en los "
        "últimos 90 días, aunque lo mencionó en 2 documentos; su última visita publicada es del 2026-05-04, "
        "fecha de la nota."
    )
    assert h.evidencia == (VALOR, AFIRMACION, EVENTO)
    assert "3 menciones en 2 documentos y ninguna visita" in (h.base_calculo or "")


def test_la_oracion_no_cambia_con_los_dias() -> None:
    p = _prioritario(ultima_visita=date(2026, 5, 4), ultima_es_publicacion=False)
    [hoy] = prioritarios_sin_atencion(_gira(p), hoy=HOY, dias=180)
    [manana] = prioritarios_sin_atencion(_gira(p), hoy=HOY + timedelta(days=1), dias=180)
    assert hoy.huella == manana.huella  # mismo hallazgo: no obliga a revisar otra vez


def test_sin_base_suficiente_sin_evidencia_o_con_visita_no_hay_hallazgo() -> None:
    assert prioritarios_sin_atencion(_gira(_prioritario(), suficiente=False), hoy=HOY, dias=180) == []
    assert prioritarios_sin_atencion(_gira(_prioritario(evidencia=())), hoy=HOY, dias=180) == []
    assert (
        prioritarios_sin_atencion(_gira(_prioritario(clasificacion="solo_de_paso")), hoy=HOY, dias=180) == []
    )
    assert prioritarios_sin_atencion(None, hoy=HOY, dias=180) == []


def _coincidencia(**cambios: object) -> CoincidenciaLeida:
    base = CoincidenciaLeida(
        cvegeo="32017",
        municipio="Municipio Dos",
        tema_id=4,
        tema="agua",
        tema_nombre="Agua",
        indicador_clave="I-050.AGUA",
        indicador="Viviendas sin agua entubada",
        unidad="porcentaje",
        periodo="2020",
        fuente="INEGI, Censo 2020",
        valor=Decimal("31.46"),
        valor_id=88,
        documentos=4,
        independientes=3,
        senales=(11, 12, 13),
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


def _demanda(*c: CoincidenciaLeida, meses: int = 12) -> DemandaLeida:
    return DemandaLeida(meses, date(2025, 11, 12) if meses else None, HOY, 3, c)


def test_coincidencia_de_demanda_con_su_evidencia() -> None:
    [h] = coincidencias_demanda(_demanda(_coincidencia()), hoy=HOY, dias=180)
    assert h.clave_regla == "coincidencia_demanda:agua:I-050.AGUA:32017"
    assert h.oracion == (
        "En Municipio Dos coinciden 3 documentos con demanda ciudadana sobre «Agua» en los últimos 12 meses, "
        "sin contar medio propio, y un valor de «Viviendas sin agua entubada» de 31.5 % (2020) en el quintil "
        "más desfavorable del estado; es una coincidencia, no una causa."
    )
    assert [e.tipo for e in h.evidencia] == ["demanda_ciudadana"] * 3 + ["indicador_valor"]
    assert [e.referencia_id for e in h.evidencia] == [11, 12, 13, 88]
    assert h.temas == (4,) and h.municipios == ("32017",) and h.actores == ()
    assert "4 documentos del tema en el municipio del 2025-11-12 al 2026-11-12, 1 de medio propio" in (
        h.base_calculo or ""
    )
    assert "no encuesta" in (h.base_calculo or "")


def test_todo_el_historial_y_unidad_con_numeros() -> None:
    c = _coincidencia(unidad="tasa_100mil", valor=Decimal("40"))
    [h] = coincidencias_demanda(_demanda(c, meses=0), hoy=HOY, dias=180)
    assert "en todo lo registrado" in h.oracion
    assert "de 40 por cada 100 mil habitantes (2020)" in h.oracion  # el 100 de la unidad tiene sustento
    assert "del el primer registro" not in (h.base_calculo or "")


def test_bajo_el_minimo_o_sin_senales_no_hay_coincidencia() -> None:
    assert coincidencias_demanda(_demanda(_coincidencia(independientes=2)), hoy=HOY, dias=180) == []
    assert coincidencias_demanda(_demanda(_coincidencia(senales=())), hoy=HOY, dias=180) == []
    assert coincidencias_demanda(None, hoy=HOY, dias=180) == []


def test_reglas_gira_junta_las_dos() -> None:
    hallazgos = reglas_gira(_gira(_prioritario()), _demanda(_coincidencia()), hoy=HOY, dias=180)
    assert [h.regla for h in hallazgos] == ["prioritario_sin_atencion", "coincidencia_demanda"]
