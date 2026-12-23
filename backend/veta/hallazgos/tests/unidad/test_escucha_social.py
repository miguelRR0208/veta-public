"""9 dic 2026: reglas de escucha social del motor (R-01, R-02, R-04, R-05, R-07). Dominio puro, sintéticos."""

from dataclasses import replace
from datetime import date, timedelta

from veta.hallazgos.dominio.escucha import (
    MIN_PERCEPCIONES,
    AfirmacionOtro,
    Escucha,
    PercepcionEscucha,
    SenalEscucha,
    discurso_contra_demanda,
    dolores_persistentes,
    dolores_que_crecen,
    dolores_sin_voz,
    habla_del_asunto,
    percepcion_por_emisor,
    raices,
    reglas_escucha,
)
from veta.hallazgos.dominio.motor import AfirmacionDiscurso, Contendiente, Discurso, TemaDiscurso

HOY = date(2026, 12, 9)
DESDE = date(2025, 12, 9)
TEMAS = (
    TemaDiscurso(1, "seguridad", "Seguridad", True),
    TemaDiscurso(2, "agua", "Agua", True),
    TemaDiscurso(3, "campo", "Campo", True),
    TemaDiscurso(4, "economia_empleo", "Economía y empleo", True),
)
CONTENDIENTES = (Contendiente(10, "Candidato Uno", True), Contendiente(20, "Rival Dos", False))
_ids = iter(range(1, 100_000))


def _senal(asunto: str, cvegeo: str, fuente: str, fecha: date, tema: str = "seguridad") -> SenalEscucha:
    return SenalEscucha(
        id=next(_ids),
        cvegeo=cvegeo,
        municipio=f"Municipio {cvegeo[-2:]}",
        tema=tema,
        asunto=asunto,
        asunto_clave=asunto.lower(),
        formulada_por="ciudadania",
        fecha=fecha,
        fuente=fuente,
    )


def _afirmacion(
    actor: int, tema: int, texto: str, fecha: date, municipios: tuple[str, ...] = ()
) -> AfirmacionDiscurso:
    n = next(_ids)
    return AfirmacionDiscurso(
        id=n, clave=f"l-{n:03d}", actor_id=actor, tema_id=tema, documento_id=n, fecha=fecha,
        medio_propio=False, verificada=True, tipo="diagnostico", texto=texto, municipios=municipios,
    )  # fmt: skip


def _discurso(afirmaciones: tuple[AfirmacionDiscurso, ...] = ()) -> Discurso:
    return Discurso(
        contendientes=CONTENDIENTES, temas=TEMAS, afirmaciones=afirmaciones, propuestas=(), cifras=()
    )


def _escucha(senales, percepciones=(), otros=()) -> Escucha:
    return Escucha(
        meses=12,
        desde=DESDE,
        hasta=HOY,
        senales=tuple(senales),
        percepciones=tuple(percepciones),
        otros=tuple(otros),
    )


def _desaparecidos(n_mun: int = 3, n_fuentes: int = 3) -> list[SenalEscucha]:
    return [
        _senal(
            "personas desaparecidas",
            f"320{10 + i % n_mun}",
            f"medio{i % n_fuentes}",
            date(2026, 11, 1) + timedelta(days=i),
        )
        for i in range(max(n_mun, n_fuentes) * 2)
    ]


# ------------------------------------------------------------------------------------- palabras


def test_raices_quitan_palabras_vacias_y_recortan():
    assert raices("Falta de agua en la colonia") == ("agua", "coloni")
    assert raices("personas desaparecidas") == ("person", "desapa")


def test_habla_del_asunto_con_la_mitad_de_las_palabras():
    r = raices("personas desaparecidas")
    assert habla_del_asunto("Pidió buscar a las personas desaparecidas", r)
    assert not habla_del_asunto("Habló de la Guardia Nacional", r)
    assert not habla_del_asunto("Las personas mayores necesitan medicinas", r)  # una palabra común no basta
    assert not habla_del_asunto("cualquier texto", ())


# ---------------------------------------------------------------------------------- R-01 dolor sin voz


def test_dolor_sin_voz_dispara_si_ningun_contendiente_habla_del_asunto():
    d = _discurso((_afirmacion(10, 1, "Hay que reforzar a la policía estatal", date(2026, 11, 3)),))
    hs = dolores_sin_voz(_escucha(_desaparecidos()), d, hoy=HOY, dias=30)
    assert len(hs) == 1
    h = hs[0]
    assert h.regla == "dolor_sin_voz" and h.tipo == "dolor_sin_voz"
    assert "ninguna afirmación de los contendientes lo menciona" in h.oracion
    assert "aunque del tema «Seguridad» hablan Candidato Uno (1)" in h.oracion
    assert h.clave_regla == "dolor_sin_voz:personas desaparecidas"
    assert all(e.tipo == "demanda_ciudadana" for e in h.evidencia)
    assert h.datos["fuentes"] == 3 and len(h.datos["municipios"]) == 3


def test_dolor_sin_voz_menciona_al_unico_contendiente_y_a_quien_no_compite():
    d = _discurso((_afirmacion(20, 1, "Pidió buscar a las personas desaparecidas", date(2026, 11, 5)),))
    otro = AfirmacionOtro(
        1,
        "o-1",
        "El Gobernador",
        "seguridad",
        "Hay avances en la búsqueda de personas desaparecidas",
        date(2026, 11, 6),
    )
    h = dolores_sin_voz(_escucha(_desaparecidos(), otros=(otro,)), d, hoy=HOY, dias=30)[0]
    assert "solo una afirmación de Rival Dos lo menciona" in h.oracion
    assert "fuera de los contendientes, habla de ello El Gobernador" in h.oracion
    assert any(e.tipo == "afirmacion" for e in h.evidencia)


def test_dolor_sin_voz_no_dispara_si_hablan_de_ello_o_falta_amplitud():
    habla = tuple(
        _afirmacion(a, 1, "Las personas desaparecidas no pueden esperar", date(2026, 11, 4)) for a in (10, 20)
    )
    assert dolores_sin_voz(_escucha(_desaparecidos()), _discurso(habla), hoy=HOY, dias=30) == []
    assert dolores_sin_voz(_escucha(_desaparecidos(n_mun=2)), _discurso(), hoy=HOY, dias=30) == []
    assert dolores_sin_voz(_escucha(_desaparecidos(n_fuentes=2)), _discurso(), hoy=HOY, dias=30) == []


def test_dolor_sin_voz_cuenta_el_subtema_aunque_el_texto_no_nombre_el_asunto():
    # Caso real (9 dic 2026): la cita de Bañuelos pide cuentas «de la contención y las brigadas» sin decir
    # «gusano barrenador», pero quien extrajo anotó ese subtema.
    habla = tuple(
        replace(
            _afirmacion(a, 1, "Que rindan cuentas de las brigadas de búsqueda", date(2026, 11, 4)),
            subtema="personas desaparecidas",
        )
        for a in (10, 20)
    )
    assert dolores_sin_voz(_escucha(_desaparecidos()), _discurso(habla), hoy=HOY, dias=30) == []


# ------------------------------------------------------------------------------ R-04 dolor persistente


def test_dolor_persistente_cuenta_meses_distintos():
    senales = [
        _senal("agua cada 8 días", f"3201{m % 2}", "m", date(2026, m, 5), "agua") for m in range(1, 13)
    ]
    h = dolores_persistentes(_escucha(senales), hoy=HOY, dias=30)[0]
    assert h.oracion.startswith("«agua cada 8 días» aparece en la demanda en 12 de los últimos 12 meses")
    assert len(h.datos["meses"]) == 12


def test_dolor_persistente_no_dispara_con_pocos_meses():
    senales = [_senal("bache", f"3201{m % 2}", "m", date(2026, m, 10), "agua") for m in (10, 11)]
    assert dolores_persistentes(_escucha(senales), hoy=HOY, dias=30) == []


# -------------------------------------------------------------------------------- R-05 dolor que crece


def _base(n: int, mes: int) -> list[SenalEscucha]:
    return [_senal(f"otro asunto {i % 7}", "32010", "m", date(2026, mes, 1 + i % 25)) for i in range(n)]


def test_dolor_que_crece_en_proporcion_del_ultimo_mes_cerrado():
    previas = _base(60, 9) + [_senal("precio del frijol", "32010", "m", date(2026, 9, 3), "campo")] * 2
    noviembre = _base(30, 11) + [
        _senal("precio del frijol", "32010", "m", date(2026, 11, d), "campo") for d in range(1, 9)
    ]
    h = dolores_que_crecen(_escucha(previas + noviembre), hoy=HOY, dias=30)[0]
    assert h.clave_regla == "dolor_que_crece:precio del frijol:2026-11"
    assert "en noviembre de 2026 (8 señales)" in h.oracion
    assert h.datos["p1"] > 2 * h.datos["p0"]


def test_dolor_que_crece_no_dispara_sin_base_o_sin_crecimiento():
    noviembre = [_senal("precio del frijol", "32010", "m", date(2026, 11, d), "campo") for d in range(1, 9)]
    assert dolores_que_crecen(_escucha(_base(10, 9) + noviembre), hoy=HOY, dias=30) == []  # sin base
    previas = _base(40, 9) + [
        _senal("precio del frijol", "32010", "m", date(2026, 9, d), "campo") for d in range(1, 21)
    ]
    assert dolores_que_crecen(_escucha(previas + noviembre + _base(30, 11)), hoy=HOY, dias=30) == []


# ------------------------------------------------------------------------- R-07 discurso contra demanda


def _municipio(tema_actor: int, tema_demanda: str) -> tuple[Discurso, Escucha]:
    afs = tuple(_afirmacion(10, tema_actor, "texto", date(2026, 11, i + 1), ("32010",)) for i in range(5))
    senales = [_senal(f"asunto {i}", "32010", "m", date(2026, 11, i + 1), tema_demanda) for i in range(10)]
    return _discurso(afs), _escucha(senales)


def test_discurso_contra_demanda_no_coinciden_y_coinciden():
    d, e = _municipio(4, "seguridad")
    h = discurso_contra_demanda(e, d, hoy=HOY, dias=30)[0]
    assert h.datos["sentido"] == "no_coinciden"
    assert "«Seguridad», no está entre los tres de los que más habla" in h.oracion
    d, e = _municipio(1, "seguridad")
    assert discurso_contra_demanda(e, d, hoy=HOY, dias=30)[0].datos["sentido"] == "coinciden"


def test_discurso_contra_demanda_pide_base_suficiente():
    d, e = _municipio(4, "seguridad")
    poco = Escucha(meses=12, desde=DESDE, hasta=HOY, senales=e.senales[:9])
    assert discurso_contra_demanda(poco, d, hoy=HOY, dias=30) == []


# ---------------------------------------------------------------------------- R-02 percepción por emisor


def test_percepcion_por_emisor_describe_tonos_y_quien_lo_dice():
    ps = [
        PercepcionEscucha(i, 10, "favorable", "columnista" if i % 2 else "partido_propio", date(2026, 11, 10))
        for i in range(MIN_PERCEPCIONES)
    ]
    h = percepcion_por_emisor(_escucha([], ps), _discurso(), hoy=HOY, dias=30)[0]
    assert h.oracion.startswith(f"Sobre Candidato Uno se registran {MIN_PERCEPCIONES} percepciones")
    assert "Ninguna viene de la ciudadanía." in h.oracion
    assert all(e.tipo == "percepcion" for e in h.evidencia)
    assert percepcion_por_emisor(_escucha([], ps[:-1]), _discurso(), hoy=HOY, dias=30) == []


def test_reglas_escucha_sin_datos():
    assert reglas_escucha(None, _discurso(), hoy=HOY, dias=30) == []


def test_dolor_que_crece_cuando_antes_no_aparecia():
    previas = _base(60, 9)
    frijol = [_senal("precio del frijol", "32010", "m", date(2026, 11, d), "campo") for d in range(1, 9)]
    h = dolores_que_crecen(_escucha(previas + _base(30, 11) + frijol), hoy=HOY, dias=30)[0]
    assert "no aparecía en las señales desde septiembre de 2026" in h.oracion
    assert "en noviembre de 2026 suma 8 señales" in h.oracion
