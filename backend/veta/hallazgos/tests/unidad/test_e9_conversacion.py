"""Reglas de la conversación (E9, sesión 3): alerta y ataque nuevo, y la conciliación por periodo.

Datos sintéticos; los valores esperados salen de los datos de la prueba y toda oración se comprueba contra sus
valores (R11).
"""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from veta.hallazgos.dominio.conversacion import (
    AVISO_R10,
    AlertaConversacion,
    AtaqueDiscurso,
    alertas,
    ataques_intensificados,
    ataques_nuevos,
    clave_alerta,
    clave_ataque,
    clave_intensificado,
    de_la_semana,
    de_la_ventana,
    en_la_ventana,
)
from veta.hallazgos.dominio.hallazgo import SIN_SUSTENTO, Vigente, conciliar, numeros_sin_sustento
from veta.hallazgos.dominio.motor import TEMA_SIN_CLASIFICAR

HOY = date(2026, 11, 11)
LUNES = date(2026, 11, 2)


def _alerta(**cambios: object) -> AlertaConversacion:
    datos: dict[str, object] = {
        "alcance": "estatal",
        "dimension": "sobre",
        "sujeto": "actor_a",
        "nombre": "Actor A",
        "actor_id": 1,
        "tema_id": None,
        "cvegeo": None,
        "municipio": None,
        "inicio": LUNES,
        "fin": LUNES + timedelta(days=6),
        "semanas": 1,
        "conteo": 6,
        "previos": (1, 2),
        "promedio": Decimal("1.5"),
        "umbral": Decimal("2"),
        "minimo": 3,
        "medio_propio": 1,
        "afirmaciones": tuple((i, f"lote_001-{i:03d}") for i in range(1, 7)),
        "documentos": 4,
    }
    datos.update(cambios)
    return AlertaConversacion(**datos)  # type: ignore[arg-type]


def test_cada_alerta_es_un_hallazgo_con_sus_absolutos_y_su_evidencia() -> None:
    a = _alerta()
    [h] = alertas([a], semana=LUNES, hoy=HOY, dias=30)
    assert h.tipo == "alerta" and h.clave_regla == clave_alerta(LUNES, a)
    assert numeros_sin_sustento(h.oracion, h.valores) == []
    assert str(a.conteo) in h.oracion and h.valores["promedio"] in h.oracion
    assert {e.clave for e in h.evidencia} == {k for _, k in a.afirmaciones}
    assert AVISO_R10 in (h.base_calculo or "") and "medio propio" in h.oracion
    assert h.marcas == ("medio_propio",) and h.actores == (a.actor_id,)
    assert h.confianza == "media"  # sin el medio propio también llega al mínimo


def test_las_alertas_de_actores_que_no_son_contendientes_no_entran() -> None:
    a, tema = _alerta(), _alerta(dimension="tema", sujeto="agua", nombre="Agua", actor_id=None, tema_id=10)
    hs = alertas([a, tema], semana=LUNES, hoy=HOY, dias=30, contendientes={99})
    assert [h.clave_regla for h in hs] == [clave_alerta(LUNES, tema)]


def test_la_alerta_que_depende_del_medio_propio_baja_su_confianza() -> None:
    a = _alerta(medio_propio=_alerta().conteo - _alerta().minimo + 1)
    [h] = alertas([a], semana=LUNES, hoy=HOY, dias=30)
    assert a.conteo - a.medio_propio < a.minimo and h.confianza == "baja"


def test_la_alerta_municipal_dice_el_municipio_y_el_bloque() -> None:
    a = _alerta(alcance="municipal", cvegeo="32010", municipio="Municipio X", semanas=4, dimension="tema",
                sujeto="agua", nombre="Agua", actor_id=None, tema_id=10)  # fmt: skip
    [h] = alertas([a], semana=LUNES, hoy=HOY, dias=30)
    assert h.clave_regla.endswith(":32010") and h.municipios == ("32010",) and h.temas == (10,)
    assert a.municipio and a.municipio in h.oracion and "bloques" in h.oracion
    assert numeros_sin_sustento(h.oracion, h.valores) == []


def test_las_alertas_de_otra_semana_no_caducan_sin_sustento() -> None:
    a = _alerta()
    anterior = clave_alerta(LUNES - timedelta(weeks=1), a)
    misma = clave_alerta(LUNES, replace(a, sujeto="actor_b"))
    ultimos = {anterior: Vigente(1, "x", "borrador", False), misma: Vigente(2, "y", "borrador", False)}
    plan = conciliar(ultimos, [], ["alerta"], {"alerta": de_la_semana(LUNES)})
    assert plan.caducar == ((2, SIN_SUSTENTO),)
    assert conciliar(ultimos, [], ["alerta"]).caducar == ((1, SIN_SUSTENTO), (2, SIN_SUSTENTO))


# --- ataque nuevo

A, B = 1, 2
NOMBRES = {A: "Actor A", B: "Actor B"}


def _ataque(
    n: int, dias_atras: int, actor: int = A, blanco: str = "partido_x", **cambios: object
) -> AtaqueDiscurso:
    datos: dict[str, object] = {
        "afirmacion_id": n,
        "clave": f"lote_002-{n:03d}",
        "actor_id": actor,
        "blanco": blanco,
        "blanco_nombre": blanco.replace("_", " ").title(),
        "fecha": HOY - timedelta(days=dias_atras),
        "medio_propio": False,
        "verificada": False,
    }
    datos.update(cambios)
    return AtaqueDiscurso(**datos)  # type: ignore[arg-type]


VENTANA = 90
DESDE = HOY - timedelta(days=60)
ATAQUES = (
    _ataque(1, 200),  # episodio viejo, fuera de la ventana del discurso
    _ataque(2, 30),  # nuevo: el anterior fue hace 170 días
    _ataque(3, 30),  # el mismo día: misma evidencia
    _ataque(4, 10),  # 20 días después: no es nuevo
    _ataque(5, 5, actor=B, blanco="gobierno_estatal"),  # B empieza tarde: no se sabe si es nuevo
    _ataque(6, 5, actor=3),  # no es contendiente
)
DATOS_DESDE = {A: HOY - timedelta(days=400), B: HOY - timedelta(days=40)}


def _correr(ataques: tuple[AtaqueDiscurso, ...] = ATAQUES) -> dict[str, object]:
    hs = ataques_nuevos(ataques, nombres=NOMBRES, datos_desde=DATOS_DESDE, desde=DESDE, hoy=HOY,
                        dias_ventana=VENTANA, dias=30)  # fmt: skip
    return {h.clave_regla: h for h in hs}


def _esperadas() -> set[str]:
    """Desde los datos: inicio de episodio (sin otro igual antes) dentro de la ventana del discurso."""
    claves = set()
    for x in ATAQUES:
        if x.actor_id not in NOMBRES or not DESDE <= x.fecha <= HOY:
            continue
        previos = [
            y for y in ATAQUES if (y.actor_id, y.blanco) == (x.actor_id, x.blanco) and y.fecha < x.fecha
        ]
        if not any(y.fecha >= x.fecha - timedelta(days=VENTANA) for y in previos):
            claves.add(clave_ataque(x.actor_id, x.blanco, x.fecha))
    return claves


def test_ataque_nuevo_por_par_y_ventana() -> None:
    hs = _correr()
    assert set(hs) == _esperadas()
    h = hs[clave_ataque(A, "partido_x", ATAQUES[1].fecha)]
    assert h.tipo == "ataque_nuevo"  # type: ignore[attr-defined]
    assert {e.clave for e in h.evidencia} == {ATAQUES[1].clave, ATAQUES[2].clave}  # type: ignore[attr-defined]
    assert numeros_sin_sustento(h.oracion, h.valores) == []  # type: ignore[attr-defined]
    assert h.confianza == "media"  # type: ignore[attr-defined]


def test_si_los_datos_del_actor_empiezan_despues_la_oracion_y_la_base_lo_dicen() -> None:
    h = _correr()[clave_ataque(B, "gobierno_estatal", ATAQUES[4].fecha)]
    assert h.confianza == "baja"  # type: ignore[attr-defined]
    assert DATOS_DESDE[B].isoformat() in h.oracion  # type: ignore[attr-defined]
    assert "no alcanzan" in (h.base_calculo or "")  # type: ignore[attr-defined]


def test_el_blanco_actor_entra_a_los_actores_del_hallazgo() -> None:
    con_actor = (_ataque(7, 3, blanco="actor_b", blanco_actor_id=B),)
    [h] = _correr(con_actor).values()
    assert h.actores == (A, B)  # type: ignore[attr-defined]


def test_los_ataques_fuera_de_la_ventana_no_caducan_sin_sustento() -> None:
    viejo = clave_ataque(A, "partido_x", DESDE - timedelta(days=1))
    dentro = clave_ataque(A, "partido_y", DESDE + timedelta(days=1))
    ultimos = {viejo: Vigente(1, "x", "borrador", False), dentro: Vigente(2, "y", "borrador", False)}
    plan = conciliar(ultimos, [], ["ataque_nuevo"], {"ataque_nuevo": en_la_ventana(DESDE, HOY)})
    assert plan.caducar == ((2, SIN_SUSTENTO),)


def test_la_alerta_del_tema_sin_clasificar_no_entra() -> None:
    """Fase 4 (dic 2026): que «No cabe en los anteriores» suba no dice de qué se habla."""
    otro = _alerta(dimension="tema", sujeto=TEMA_SIN_CLASIFICAR, nombre="No cabe", actor_id=None, tema_id=99)
    agua = _alerta(dimension="tema", sujeto="agua", nombre="Agua", actor_id=None, tema_id=10)
    hs = alertas([otro, agua], semana=LUNES, hoy=HOY, dias=30)
    assert [h.clave_regla for h in hs] == [clave_alerta(LUNES, agua)]


# --- ataque intensificado (8 dic 2026)


def _en(
    n: int, dia: date, actor: int = A, blanco: str = "gobierno_estatal", **cambios: object
) -> AtaqueDiscurso:
    return _ataque(n, (HOY - dia).days, actor=actor, blanco=blanco, **cambios)


SEMANA = date(2026, 11, 2)  # la última semana cerrada antes de HOY (miércoles 11 nov)


def _intensificados(ataques: tuple[AtaqueDiscurso, ...], **cambios: object) -> dict[str, object]:
    parametros: dict[str, object] = {
        "nombres": NOMBRES, "datos_desde": DATOS_DESDE, "desde": DESDE, "hoy": HOY, "ventana": 2,
        "umbral": Decimal(2), "minimo": 3, "dias_ventana": VENTANA, "dias": 30,
    }  # fmt: skip
    parametros.update(cambios)
    return {h.clave_regla: h for h in ataques_intensificados(ataques, **parametros)}  # type: ignore[arg-type]


def test_un_ataque_que_sube_al_doble_de_su_promedio_es_intensificado() -> None:
    ataques = (
        _en(1, SEMANA - timedelta(days=12)),  # semanas anteriores: 1 y 0 -> promedio 0.5
        *(_en(n, SEMANA + timedelta(days=n % 3)) for n in range(2, 5)),  # 3 en la semana evaluada
    )
    hs = _intensificados(ataques)
    h = hs[clave_intensificado(A, "gobierno_estatal", SEMANA)]
    assert h.tipo == "ataque_intensificado"  # type: ignore[attr-defined]
    assert len(h.evidencia) == 3 and h.datos["previos"] == [1, 0]  # type: ignore[attr-defined]
    assert numeros_sin_sustento(h.oracion, h.valores) == []  # type: ignore[attr-defined]
    assert h.confianza == "media"  # type: ignore[attr-defined]


def test_sin_llegar_al_minimo_o_al_umbral_no_hay_hallazgo() -> None:
    pocos = (_en(1, SEMANA - timedelta(days=20)), _en(2, SEMANA), _en(3, SEMANA + timedelta(days=1)))
    assert _intensificados(pocos) == {}
    parejo = (
        *(_en(n, SEMANA - timedelta(days=7)) for n in range(1, 3)),
        *(_en(n, SEMANA - timedelta(days=14)) for n in range(3, 5)),
        *(_en(n, SEMANA) for n in range(5, 8)),  # 3 contra un promedio de 2: no llega al doble
    )
    assert _intensificados(parejo) == {}


def test_un_primer_ataque_o_un_ataque_nuevo_no_cuenta_como_intensificado() -> None:
    primero = tuple(_en(n, SEMANA + timedelta(days=n)) for n in range(1, 4))
    assert _intensificados(primero) == {}
    vuelve = (_en(1, SEMANA - timedelta(days=150)), *(_en(n, SEMANA) for n in range(2, 5)))
    assert _intensificados(vuelve) == {}  # es ataque nuevo (más de 90 días sin atacarlo)


def test_la_semana_en_curso_no_se_evalua_y_los_no_contendientes_no_entran() -> None:
    en_curso = (_en(1, SEMANA - timedelta(days=20)), *(_en(n, HOY) for n in range(2, 6)))
    assert _intensificados(en_curso) == {}
    otro = (_en(1, SEMANA - timedelta(days=20), actor=3), *(_en(n, SEMANA, actor=3) for n in range(2, 6)))
    assert _intensificados(otro) == {}


def test_si_depende_del_medio_propio_o_faltan_datos_la_confianza_es_baja() -> None:
    propio = (_en(1, SEMANA - timedelta(days=20)), *(_en(n, SEMANA, medio_propio=True) for n in range(2, 5)))
    [h] = _intensificados(propio).values()
    assert h.confianza == "baja" and "medio_propio" in h.marcas  # type: ignore[attr-defined]
    tarde = (_en(1, SEMANA - timedelta(days=3), actor=B), *(_en(n, SEMANA, actor=B) for n in range(2, 5)))
    [h] = _intensificados(tarde, datos_desde={B: SEMANA - timedelta(days=5)}).values()
    assert h.confianza == "baja" and "no cubren" in (h.base_calculo or "")  # type: ignore[attr-defined]


def test_los_intensificados_fuera_de_la_ventana_no_caducan_sin_sustento() -> None:
    viejo = clave_intensificado(A, "pri", DESDE - timedelta(days=7))
    dentro = clave_intensificado(A, "pri", SEMANA)
    ultimos = {viejo: Vigente(1, "x", "borrador", False), dentro: Vigente(2, "y", "borrador", False)}
    alcance = {"ataque_intensificado": de_la_ventana(DESDE, HOY)}
    plan = conciliar(ultimos, [], ["ataque_intensificado"], alcance)
    assert plan.caducar == ((2, SIN_SUSTENTO),)
