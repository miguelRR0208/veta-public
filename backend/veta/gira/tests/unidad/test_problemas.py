"""Unidad: «Dolor y demanda» por problema concreto (asunto), con datos sintéticos (nada real).

La unidad es el asunto: se cuentan municipios, fuentes distintas (medios o grupos; la misma nota o el mismo
medio cuentan una vez) y señales; el orden es por amplitud (municipios × fuentes). Persistente: en 2 o más
meses distintos; nuevo: su primera señal es de los últimos 30 días. Filtros de quién lo dice y de fuente.
"""

from datetime import date

import pytest

from veta.gira.dominio.problemas import (
    PercepcionLeida,
    SenalDetalle,
    clave_asunto,
    filtrar_percepciones,
    filtrar_senales,
    fuente_de,
    grupo_de_redes,
    oracion_municipio,
    origen_de_redes,
    percepcion_por_sobre,
    problemas,
    redes,
    resumen_municipios,
    sin_cobertura,
)

HOY = date(2026, 12, 3)
GRUPO_A = "Publicación en el grupo «Vecinos de A» (1200 miembros)"
GRUPO_B = "Publicación en el grupo «Mercado de B» (90 miembros)"


def _s(
    i: int,
    asunto: str = "baches en la colonia",
    cvegeo: str = "32010",
    medio: str = "medio_a",
    fecha: date = date(2026, 11, 20),
    documento: int | None = None,
    formulada_por: str = "ciudadania",
    tipo_doc: str = "prensa",
    titulo: str = "Una nota",
    tema: str = "infraestructura",
    cita: str | None = None,
    verificada: bool = True,
) -> SenalDetalle:
    return SenalDetalle(
        id=i,
        cvegeo=cvegeo,
        tema=tema,
        asunto=asunto,
        tipo="queja",
        formulada_por=formulada_por,
        documento_id=documento if documento is not None else i,
        fecha=fecha,
        documento_tipo=tipo_doc,
        documento_titulo=titulo,
        medio_clave=medio,
        medio_nombre=medio.replace("_", " ").title(),
        cita=cita,
        cita_verificada=verificada,
    )


def _p(
    i: int, sobre: str = "gobierno_estatal", tono: str = "desfavorable", **cambios: object
) -> PercepcionLeida:
    base: dict[str, object] = {
        "id": i,
        "cvegeo": "32010",
        "sobre": sobre,
        "sobre_nombre": sobre.replace("_", " ").capitalize(),
        "sobre_tipo": "gobierno",
        "tono": tono,
        "quien": "ciudadania",
        "tema": "seguridad",
        "asunto": "hartazgo con la policía",
        "documento_id": 100 + i,
        "fecha": date(2026, 11, 25),
        "documento_tipo": "redes",
        "documento_titulo": GRUPO_A,
        "medio_clave": "facebook",
        "medio_nombre": "Facebook",
        "cita": None,
        "cita_verificada": False,
    }
    base.update(cambios)
    return PercepcionLeida(**base)  # type: ignore[arg-type]


# --- piezas


def test_el_grupo_sale_del_titulo_de_la_publicacion() -> None:
    assert grupo_de_redes(GRUPO_A) == "Vecinos de A"
    assert grupo_de_redes("Una nota cualquiera") is None


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        ("Publicación en el grupo «Vecinos de A» (1200 miembros)", ("grupo", "Vecinos de A")),
        ("Publicación en la página «Noticias B» (5400 seguidores)", ("página", "Noticias B")),
        ("Publicación en la pagina «Noticias B» (5400 seguidores)", ("página", "Noticias B")),
        ("Publicación en Facebook (grupo o página no identificado por el bot)", None),
    ],
)
def test_el_origen_de_redes_distingue_grupo_y_pagina(titulo: str, esperado: tuple[str, str] | None) -> None:
    assert origen_de_redes(titulo) == esperado


def test_las_paginas_no_colapsan_en_una_sola_fuente() -> None:
    def pub(i: int, titulo: str) -> SenalDetalle:
        return _s(i, tipo_doc="redes", medio="facebook", titulo=titulo)

    pagina_b = pub(1, "Publicación en la página «Noticias B» (5400 seguidores)")
    pagina_c = pub(2, "Publicación en la página «Diario C» (90 seguidores)")
    grupo_b = pub(3, "Publicación en el grupo «Noticias B» (12 miembros)")
    assert fuente_de(pagina_b) == ("página:noticias b", "Facebook, página «Noticias B»")
    (p,) = problemas([pagina_b, pagina_c, grupo_b], HOY, None)
    assert p.fuentes == 3  # dos páginas y un grupo con el mismo nombre que una página


def test_la_fuente_de_redes_es_el_grupo_y_la_de_prensa_el_medio() -> None:
    assert fuente_de(_s(1)) == ("medio:medio_a", "Medio A")
    redes_a = _s(2, tipo_doc="redes", medio="facebook", titulo=GRUPO_A)
    assert fuente_de(redes_a) == ("grupo:vecinos de a", "Facebook, grupo «Vecinos de A»")
    sin_grupo = _s(3, tipo_doc="redes", medio="facebook", titulo="Publicación")
    assert fuente_de(sin_grupo) == ("medio:facebook", "Facebook")


def test_el_asunto_se_agrupa_sin_importar_mayusculas_acentos_ni_espacios() -> None:
    assert clave_asunto("  Accidentes   VIALES ") == clave_asunto("accidentes viales")
    assert clave_asunto("Agua potáble.") == clave_asunto("agua potable")


# --- problemas


def test_la_misma_nota_y_el_mismo_medio_cuentan_como_una_fuente() -> None:
    senales = [
        _s(1, documento=1),
        _s(2, documento=1, cvegeo="32017"),  # misma nota, otro municipio
        _s(3, documento=2),  # otra nota del mismo medio
        _s(4, medio="medio_b"),
    ]
    (p,) = problemas(senales, HOY, None)
    assert (p.senales, p.fuentes, len(p.municipios), p.amplitud) == (4, 2, 2, 4)


def test_el_orden_es_por_amplitud_y_desempata_por_senales() -> None:
    senales = [
        # «agua»: 1 municipio × 1 fuente, pero 5 señales
        *[_s(i, asunto="agua", documento=i) for i in range(1, 6)],
        # «baches»: 2 municipios × 2 fuentes = 4
        _s(10, cvegeo="32010"),
        _s(11, cvegeo="32017", medio="medio_b"),
        # «basura»: 2 municipios × 1 fuente = 2, con 3 señales; «alumbrado»: 2 × 1 = 2, con 2 señales
        _s(20, asunto="basura", cvegeo="32010"),
        _s(21, asunto="basura", cvegeo="32017"),
        _s(22, asunto="basura", cvegeo="32017"),
        _s(30, asunto="alumbrado", cvegeo="32010"),
        _s(31, asunto="alumbrado", cvegeo="32017"),
    ]
    assert [p.asunto for p in problemas(senales, HOY, None)] == [
        "baches en la colonia",
        "basura",
        "alumbrado",
        "agua",
    ]


def test_quien_lo_plantea_es_un_desglose_de_las_senales() -> None:
    senales = [_s(1), _s(2, formulada_por="autoridad"), _s(3, formulada_por="autoridad")]
    (p,) = problemas(senales, HOY, None)
    assert p.quien == {"ciudadania": 1, "autoridad": 2}


def test_el_asunto_y_el_tema_que_se_muestran_son_los_mas_frecuentes() -> None:
    senales = [_s(1, asunto="Baches"), _s(2, asunto="baches"), _s(3, asunto="baches", tema="obras")]
    (p,) = problemas(senales, HOY, None)
    assert (p.asunto, p.tema) == ("baches", "infraestructura")


def test_persistente_si_aparece_en_dos_meses_y_nuevo_si_empezo_hace_menos_de_30_dias() -> None:
    senales = [
        _s(1, asunto="viejo", fecha=date(2026, 9, 1)),
        _s(2, asunto="viejo", fecha=date(2026, 11, 28)),
        _s(3, asunto="reciente", fecha=date(2026, 11, 10)),
        _s(4, asunto="reciente", fecha=date(2026, 11, 30)),
        _s(5, asunto="frontera", fecha=date(2026, 11, 2)),  # hace 31 días: ya no es nuevo
    ]
    por = {p.asunto: p for p in problemas(senales, HOY, None)}
    assert (por["viejo"].persistente, por["viejo"].nuevo, por["viejo"].meses) == (True, False, 2)
    assert (por["reciente"].persistente, por["reciente"].nuevo) == (False, True)
    assert (por["frontera"].nuevo, por["frontera"].primera, por["frontera"].ultima) == (
        False,
        date(2026, 11, 2),
        date(2026, 11, 2),
    )


def test_el_periodo_recorta_lo_que_se_cuenta_pero_no_la_historia() -> None:
    senales = [_s(1, fecha=date(2026, 3, 1)), _s(2, fecha=date(2026, 11, 20), medio="medio_b")]
    (p,) = problemas(senales, HOY, date(2026, 9, 3))
    assert (p.senales, p.fuentes) == (1, 1)
    assert (p.primera, p.persistente, p.nuevo) == (date(2026, 3, 1), True, False)


def test_un_asunto_sin_senales_en_el_periodo_no_aparece() -> None:
    assert problemas([_s(1, fecha=date(2026, 1, 1))], HOY, date(2026, 6, 1)) == ()


def test_una_senal_sin_asunto_no_forma_problema() -> None:
    assert problemas([_s(1, asunto="  ")], HOY, None) == ()


def test_la_cita_de_ejemplo_es_la_mas_reciente_verificada_con_su_origen() -> None:
    senales = [
        _s(1, cita="Cita vieja", fecha=date(2026, 10, 1)),
        _s(2, cita="Cita reciente sin verificar", fecha=date(2026, 11, 30), verificada=False),
        _s(
            3,
            cita="Cita reciente",
            fecha=date(2026, 11, 20),
            tipo_doc="redes",
            medio="facebook",
            titulo=GRUPO_A,
        ),
        _s(4, fecha=date(2026, 12, 1)),  # sin cita
    ]
    (p,) = problemas(senales, HOY, None)
    assert p.cita is not None
    assert (p.cita.texto, p.cita.fuente, p.cita.fecha, p.cita.redes) == (
        "Cita reciente",
        "Facebook, grupo «Vecinos de A»",
        date(2026, 11, 20),
        True,
    )


def test_sin_citas_verificadas_no_hay_cita_de_ejemplo() -> None:
    (p,) = problemas([_s(1, cita="dudosa", verificada=False)], HOY, None)
    assert p.cita is None


# --- filtros


@pytest.mark.parametrize(
    ("quien", "esperados"),
    [
        ("todos", {1, 2, 3, 4, 5}),
        ("gente", {1}),
        ("organizaciones", {2}),
        ("medios_autoridades", {3, 4}),
    ],
)
def test_filtro_quien_lo_dice(quien: str, esperados: set[int]) -> None:
    senales = [
        _s(1),
        _s(2, formulada_por="organizacion"),
        _s(3, formulada_por="autoridad"),
        _s(4, formulada_por="medio"),
        _s(5, formulada_por="no_se_sabe"),
    ]
    assert {s.id for s in filtrar_senales(senales, quien, "todas")} == esperados


@pytest.mark.parametrize(("fuente", "esperados"), [("todas", {1, 2, 3}), ("prensa", {1, 3}), ("redes", {2})])
def test_filtro_de_fuente(fuente: str, esperados: set[int]) -> None:
    senales = [_s(1), _s(2, tipo_doc="redes", medio="facebook", titulo=GRUPO_A), _s(3, tipo_doc="video")]
    assert {s.id for s in filtrar_senales(senales, "todos", fuente)} == esperados


def test_filtros_desconocidos_se_rechazan() -> None:
    with pytest.raises(ValueError):
        filtrar_senales([], "vecinos", "todas")
    with pytest.raises(ValueError):
        filtrar_senales([], "todos", "tele")


def test_filtro_quien_en_la_percepcion() -> None:
    ps = [_p(1), _p(2, quien="columnista"), _p(3, quien="partido_propio"), _p(4, quien="organizacion")]
    assert {p.id for p in filtrar_percepciones(ps, "medios_autoridades")} == {2, 3}
    assert {p.id for p in filtrar_percepciones(ps, "gente")} == {1}


# --- resumen por municipio


def test_la_oracion_del_municipio_es_de_plantilla() -> None:
    texto = oracion_municipio("Fresnillo", [("accidentes viales", 7, 3), ("personas desaparecidas", 1, 1)])
    assert texto == (
        "En Fresnillo lo más reportado: accidentes viales (7 señales, 3 fuentes) "
        "y personas desaparecidas (1 señal, 1 fuente)."
    )
    tres = oracion_municipio("Jerez", [("a", 2, 1), ("b", 1, 1), ("c", 1, 1)])
    assert tres.startswith("En Jerez lo más reportado: a (2 señales, 1 fuente), b (") and " y c (" in tres


def test_el_resumen_por_municipio_lleva_los_tres_asuntos_mas_reportados() -> None:
    senales = [
        *[_s(i, asunto="accidentes viales", medio=f"m{i % 3}") for i in range(1, 8)],
        _s(10, asunto="agua"),
        _s(11, asunto="basura"),
        _s(12, asunto="alumbrado"),
        _s(13, asunto="agua", medio="medio_b"),
        _s(20, asunto="agua", cvegeo="32017"),
    ]
    r = resumen_municipios(senales, HOY, None, {"32010": "Fresnillo", "32017": "Jerez"})
    assert [m.cvegeo for m in r] == ["32010", "32017"]
    fres = r[0]
    assert (fres.senales, [a for a, _, _ in fres.asuntos]) == (11, ["accidentes viales", "agua", "alumbrado"])
    assert fres.asuntos[0] == ("accidentes viales", 7, 3)
    assert fres.oracion.startswith("En Fresnillo lo más reportado: accidentes viales (7 señales, 3 fuentes)")


def test_los_municipios_sin_senales_son_sin_cobertura_no_cero() -> None:
    nombres = {"32010": "Fresnillo", "32017": "Jerez", "32001": "Apozol", "14001": "Fuera"}
    assert sin_cobertura(nombres, {"32010"}, ("32",)) == (("32001", "Apozol"), ("32017", "Jerez"))


# --- redes


def test_la_percepcion_se_agrega_por_actor_y_tono_sin_personas() -> None:
    ps = [
        _p(1),
        _p(2, tono="favorable"),
        _p(3),
        _p(4, sobre="actor_a", sobre_tipo="actor", tono="mixto", asunto="promesas"),
    ]
    r = percepcion_por_sobre(ps)
    assert [(x.sobre, x.desfavorable, x.favorable, x.mixto, x.total) for x in r] == [
        ("gobierno_estatal", 2, 1, 0, 3),
        ("actor_a", 0, 0, 1, 1),
    ]
    assert r[0].asuntos == ("hartazgo con la policía",)


def test_el_apartado_de_redes_cuenta_grupos_publicaciones_y_municipios() -> None:
    senales = [
        _s(1, tipo_doc="redes", medio="facebook", titulo=GRUPO_A, documento=50),
        _s(2, tipo_doc="redes", medio="facebook", titulo=GRUPO_A, documento=50, asunto="agua"),
        _s(3, tipo_doc="redes", medio="facebook", titulo=GRUPO_B, documento=51, cvegeo="32017"),
        _s(4),  # prensa: no entra
    ]
    ps = [_p(1, documento_id=52, cvegeo="32017", documento_titulo=GRUPO_B), _p(2, cvegeo=None)]
    r = redes(senales, ps, HOY, None, {"32010": "Fresnillo", "32017": "Jerez"})
    assert (r.senales, r.percepciones, r.publicaciones, r.grupos) == (3, 2, 4, 2)
    assert r.problemas[0].asunto == "baches en la colonia"
    assert [(m.cvegeo, m.publicaciones, m.senales, m.percepciones, m.grupos) for m in r.municipios] == [
        ("32017", 2, 1, 1, 1),
        ("32010", 1, 2, 0, 1),
    ]
    assert r.percepcion[0].sobre == "gobierno_estatal"


def test_voces_por_separado_y_sin_voz_ciudadana():
    """R-17 (9 dic 2026): señales y fuentes de cada voz, sin porcentajes; marca solo por ausencia."""
    hoy = date(2026, 11, 30)
    senales = [
        _s(1, formulada_por="ciudadania", medio="medio_a"),
        _s(2, formulada_por="organizacion", medio="medio_a"),
        _s(3, formulada_por="autoridad", medio="medio_b"),
        _s(4, formulada_por="medio", medio="medio_c"),
        _s(5, formulada_por="no_se_sabe", medio="medio_d"),
    ]
    p = problemas(senales, hoy, None)[0]
    assert p.voces == {"gente": (2, 1), "autoridad_medio": (2, 2)}
    assert not p.sin_voz_ciudadana
    solo_autoridad = problemas([_s(6, formulada_por="autoridad"), _s(7, formulada_por="medio")], hoy, None)[0]
    assert solo_autoridad.sin_voz_ciudadana
