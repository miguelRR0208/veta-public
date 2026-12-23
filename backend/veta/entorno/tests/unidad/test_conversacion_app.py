"""Unidad: consultas de la conversación (E9, sesión 2) con un lector falso.

Los valores esperados se calculan desde los datos del lector falso, nunca a mano. Actores ficticios.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from veta.entorno.aplicacion import conversacion as app
from veta.entorno.dominio import conversacion as c
from veta.entorno.dominio.parametros import ParametrosRecoleccion
from veta.entorno.puertos.conversacion import (
    AnuncioLeido,
    CatalogoConversacion,
    DetalleMencion,
    PercepcionLeida,
    PropuestaLeida,
    TextoPrensa,
    VisitasDeActor,
)
from veta.plataforma.aplicacion.configuracion import Parametros

LUNES = date(2026, 10, 5)
HOY = date(2026, 10, 15)  # la última semana cerrada empieza el 5 de octubre


def _m(n: int, actor: str = "actor_a", **cambios: object) -> c.Mencion:
    base = c.Mencion(
        clave=f"l-{n:03d}",
        actor=actor,
        tipo="vision",
        tema="agua",
        concrecion="idea_general",
        fecha=LUNES,
        documento=f"d-{n}",
        fuente="prensa",
        medio_propio=False,
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


MENCIONES = [
    _m(1),
    _m(2, tipo="ataque", blancos=("pri", "pan"), sobre=("actor_b",)),
    _m(3, actor="actor_b", tipo="propuesta", tema="campo", sobre=("actor_a",)),
    _m(4, actor="actor_b", tipo="defensa", blancos=("actor_b",), medio_propio=True, documento="d-1"),
    _m(5, actor="actor_c", sobre=("actor_a", "actor_b"), fecha=LUNES - timedelta(days=40)),
    _m(6, actor="actor_b", tipo="compromiso", tema="agua", subtema="Más pozos"),
    _m(7, actor="actor_b", tema="agua", subtema="mas pozos", fecha=LUNES + timedelta(days=2)),
]


def _texto(doc: str, medio: str, dia: int, propio: bool = False, texto: str = "") -> TextoPrensa:
    palabras = texto or " ".join(f"boletin{i}" for i in range(80))
    return TextoPrensa(
        doc, LUNES + timedelta(days=dia), medio, propio, f"T {doc}", f"https://x.mx/{doc}", palabras
    )


class Falso:
    def __init__(self, menciones: Sequence[c.Mencion] = MENCIONES) -> None:
        self.datos = list(menciones)
        self.pedidos: list[tuple[date | None, date | None]] = []
        self.percs: list[PercepcionLeida] = []
        self.textos = [
            _texto("p-1", "Medio 1", 0),
            _texto("p-2", "Medio 2", 1),
            _texto("p-3", "Medio 3", 1),
            _texto("p-4", "Medio P", 0, propio=True),
            _texto("p-5", "Medio 4", 0, texto=" ".join(f"otra{i}" for i in range(80))),
        ]
        self.props = [
            PropuestaLeida("prop-1", "actor_b", "campo", "propuesta", "Riego", ("l-003",), (), LUNES, LUNES),
        ]
        self.ads = [
            AnuncioLeido("1", "actor_b", "Página B", "", LUNES, None, Decimal(100), Decimal(199), "MXN", None,
                         "Resumen", "https://www.facebook.com/ads/library/?id=1", LUNES, ("facebook",)),
            AnuncioLeido("2", "actor_b", "Página B", "", LUNES, LUNES, Decimal(1000), None, "MXN", None,
                         "Resumen", "https://www.facebook.com/ads/library/?id=2", LUNES, ("instagram",)),
            AnuncioLeido("3", "actor_b", "Página B", "", LUNES, LUNES, None, None, "MXN", None,
                         "Resumen", "https://www.facebook.com/ads/library/?id=3", LUNES, ()),
        ]  # fmt: skip

    def menciones(self, desde: date | None, hasta: date | None) -> list[c.Mencion]:
        self.pedidos.append((desde, hasta))
        return [m for m in self.datos if (not desde or m.fecha >= desde) and (not hasta or m.fecha <= hasta)]

    def detalle(self, claves: Sequence[str]) -> list[DetalleMencion]:
        por = {m.clave: m for m in self.datos}
        return [
            DetalleMencion(k, por[k].actor, por[k].tipo, por[k].tema, "parafrasis", "texto", "§1",
                           "verificado", por[k].documento, "T", "Medio", por[k].medio_propio, "https://x.mx",
                           por[k].fecha)
            for k in claves
        ]  # fmt: skip

    def propuestas(self) -> list[PropuestaLeida]:
        return list(self.props)

    def catalogo(self) -> CatalogoConversacion:
        return CatalogoConversacion(
            {"agua": "Agua", "campo": "Campo"},
            frozenset({"agua", "campo"}),
            {"idea_general": 1, "propuesta": 2, "compromiso_cifra_fecha": 3},
        )

    def textos_prensa(self, desde: date | None, hasta: date | None) -> list[TextoPrensa]:
        return [t for t in self.textos if (not desde or t.fecha >= desde) and (not hasta or t.fecha <= hasta)]

    def parametros_boletin(self) -> ParametrosRecoleccion:
        return replace(
            _PARAMETROS, tejas_k=5, umbral_misma_pieza=0.8, umbral_derivada=0.5, min_palabras_comparar=50
        )

    def anuncios(self, actor: str | None, desde: date | None, hasta: date | None) -> list[AnuncioLeido]:
        return [a for a in self.ads if actor is None or a.actor == actor]

    def marcas(self, campana_id: int) -> dict[tuple[str, str], str]:
        return {("grupo_boletin", "b-" + ("2026-10-05p-1")[-12:]): "marcada"}

    def percepciones(
        self, desde: date | None, hasta: date | None, municipio: str | None = None
    ) -> list[PercepcionLeida]:
        return [
            p
            for p in self.percs
            if (not desde or p.fecha >= desde)
            and (not hasta or p.fecha <= hasta)
            and municipio in (None, p.cvegeo)
        ]


def _parametros_recoleccion() -> ParametrosRecoleccion:
    from veta.entorno.adaptadores import semillas

    return semillas.parametros()


_PARAMETROS = _parametros_recoleccion()

CTX = app.Contexto(
    candidato="actor_a",
    rivales=("actor_b",),
    nombres={"actor_a": "Actor A", "actor_b": "Actor B", "actor_c": "Actor C", "pri": "PRI"},
    parametros=Parametros(),
    campana_id=1,
)
PER = app.Periodo(LUNES - timedelta(days=60), LUNES + timedelta(days=6))


def _visitas(actor: str, desde: date | None, hasta: date | None) -> VisitasDeActor:
    return VisitasDeActor(0, (), 0, None, None, ())


def test_el_periodo_por_omision_es_la_ventana_hasta_hoy_y_debe_estar_en_orden() -> None:
    assert app.periodo(None, None, hoy=HOY, dias=90) == app.Periodo(HOY - timedelta(days=90), HOY)
    assert app.periodo(LUNES, None, hoy=HOY, dias=90) == app.Periodo(LUNES, HOY)
    with pytest.raises(app.PeriodoNoValido):
        app.periodo(HOY, LUNES, hoy=HOY, dias=90)


def test_todo_el_periodo_empieza_en_la_primera_afirmacion() -> None:
    assert app.periodo_completo(HOY, lector=Falso()) == app.Periodo(min(m.fecha for m in MENCIONES), HOY)
    assert app.periodo_completo(HOY, lector=Falso([])) == app.Periodo(HOY, HOY)


def test_lo_que_dice_y_lo_que_dicen_de_van_por_separado() -> None:
    f = Falso()
    r = app.menciones(CTX, "actor_b", PER, lector=f)
    dice = [m for m in MENCIONES if m.actor == "actor_b"]
    de = [m for m in MENCIONES if m.actor != "actor_b" and "actor_b" in m.sobre]
    assert r.dice == c.conteo_de(dice) and r.dicen_de == c.conteo_de(de)
    assert r.dice.afirmaciones_medio_propio == sum(m.medio_propio for m in dice)
    assert set(r.dicen_de_por_actor) == {m.actor for m in de}
    assert set(r.ataques_y_defensas) == {m.tipo for m in dice if m.tipo in ("ataque", "defensa")}
    assert [d.clave for d in r.recientes_dice] == [
        m.clave for m in sorted(dice, key=lambda m: (m.fecha, m.clave), reverse=True)
    ]
    assert r.base == c.base_calculo(MENCIONES, "actor_b")
    assert f.pedidos == [(PER.desde, PER.hasta)]


def test_un_actor_fuera_del_catalogo_se_dice() -> None:
    with pytest.raises(app.ActorDesconocido, match="actor_z"):
        app.menciones(CTX, "actor_z", PER, lector=Falso())


def test_las_narrativas_filtran_por_actor_y_tema_y_traen_los_encuadres() -> None:
    r = app.narrativas(CTX, PER, actor="actor_b", lector=Falso())
    suyas = [m for m in MENCIONES if m.actor == "actor_b"]
    assert {(s.actor, s.tema) for s in r.series} == {(m.actor, m.tema) for m in suyas}
    assert r.total == c.conteo_de(suyas)
    assert r.encuadres == tuple(c.encuadres(suyas, CTX.parametros.minimo_encuadre))
    assert r.encuadres and r.encuadres[0].subtema == "mas pozos"
    solo_agua = app.narrativas(CTX, PER, tema="agua", lector=Falso())
    assert {s.tema for s in solo_agua.series} == {"agua"}
    assert solo_agua.municipio is None
    assert solo_agua.sin_municipio == sum(1 for m in MENCIONES if m.tema == "agua" and not m.municipios)


MUNICIPIO = "32010"
CON_MUNICIPIO = [
    replace(m, municipios=(MUNICIPIO,)) if m.clave in {"l-002", "l-003", "l-007"} else m for m in MENCIONES
]


def test_las_menciones_filtran_por_municipio_y_dicen_cuantas_no_lo_traen() -> None:
    r = app.menciones(CTX, "actor_b", PER, municipio=MUNICIPIO, lector=Falso(CON_MUNICIPIO))
    aqui = [m for m in CON_MUNICIPIO if MUNICIPIO in m.municipios]
    assert r.municipio == MUNICIPIO
    assert r.dice == c.conteo_de(c.lo_que_dice(aqui, "actor_b"))
    assert r.dicen_de == c.conteo_de(c.lo_que_dicen_de(aqui, "actor_b"))
    assert r.base == c.base_calculo(aqui, "actor_b")
    del_actor = {
        m.clave for m in c.lo_que_dice(CON_MUNICIPIO, "actor_b") + c.lo_que_dicen_de(CON_MUNICIPIO, "actor_b")
    }
    assert r.sin_municipio == sum(1 for m in CON_MUNICIPIO if m.clave in del_actor and not m.municipios)
    assert {d.clave for d in r.recientes_dice} <= {m.clave for m in aqui}
    todo = app.menciones(CTX, "actor_b", PER, lector=Falso(CON_MUNICIPIO))
    assert todo.municipio is None and todo.sin_municipio == r.sin_municipio


def test_las_narrativas_filtran_por_municipio_y_dicen_cuantas_no_lo_traen() -> None:
    r = app.narrativas(CTX, PER, municipio=MUNICIPIO, lector=Falso(CON_MUNICIPIO))
    aqui = [m for m in CON_MUNICIPIO if MUNICIPIO in m.municipios]
    assert r.municipio == MUNICIPIO and r.total == c.conteo_de(aqui)
    assert {(s.actor, s.tema) for s in r.series} == {(m.actor, m.tema) for m in aqui}
    assert r.sin_municipio == sum(1 for m in CON_MUNICIPIO if not m.municipios)


def test_la_alerta_se_pide_por_una_semana_cerrada_y_lee_la_historia_que_necesita() -> None:
    f = Falso()
    r = app.alertas(CTX, hoy=HOY, lector=f)
    p = CTX.parametros
    assert r.semana == LUNES and r.fin == LUNES + timedelta(days=6)
    assert f.pedidos[0] == (
        LUNES - timedelta(weeks=p.semanas_alerta_municipio * (p.ventana_alerta_semanas + 1)),
        r.fin,
    )
    assert r.base == c.conteo_de(m for m in MENCIONES if LUNES <= m.fecha <= r.fin)
    for mala in (LUNES + timedelta(days=1), LUNES + timedelta(weeks=1)):
        with pytest.raises(app.PeriodoNoValido):
            app.alertas(CTX, hoy=HOY, semana=mala, lector=Falso())


def test_la_senal_coordinada_no_cuenta_el_medio_propio_y_trae_su_marca() -> None:
    r = app.senales_coordinadas(CTX, app.Periodo(LUNES, LUNES + timedelta(days=6)), lector=Falso())
    assert len(r) == 1
    (s,) = r
    assert s.senal.medios == ("Medio 1", "Medio 2", "Medio 3") and s.senal.medios_propios == ("Medio P",)
    assert {d.documento for d in s.documentos} == set(s.senal.documentos) and "p-5" not in s.senal.documentos
    assert s.marca == "marcada"
    pocos = replace(CTX, parametros=replace(CTX.parametros, minimo_medios_coordinados=4))
    assert app.senales_coordinadas(pocos, app.Periodo(LUNES, LUNES + timedelta(days=6)), lector=Falso()) == ()


def test_los_temas_cuentan_lo_por_consolidar_y_avisan_si_la_comparacion_es_desigual() -> None:
    r = app.temas(CTX, PER, lector=Falso())
    agua = next(f for f in r.filas if f.tema == "agua")
    assert agua.celdas["actor_b"].por_consolidar == ("l-006",)
    assert "disputado" not in agua.etiquetas  # el candidato no propone agua
    assert r.contendientes == ("actor_a", "actor_b")
    assert [b.actor for b in r.bases] == ["actor_a", "actor_b"]
    assert not r.comparabilidad.comparable and "pocos_documentos" in r.comparabilidad.motivos


def test_las_propuestas_de_un_actor_traen_las_consolidadas_y_las_por_consolidar() -> None:
    r = app.propuestas_de(CTX, "actor_b", lector=Falso())
    assert [p.clave for p in r.propuestas] == ["prop-1"]
    assert {d.clave for d in r.por_consolidar} == {
        m.clave
        for m in MENCIONES
        if m.actor == "actor_b" and m.tipo in c.TIPOS_PROPUESTA and m.clave != "l-003"
    }
    assert r.por_tema == {"campo": 1}
    # cada afirmación que sostiene una propuesta trae de dónde salió (documento, medio, fecha y liga)
    ligadas = {k for p in r.propuestas for k in p.afirmaciones}
    assert set(r.respaldo) == ligadas
    assert all(d.documento and d.url for d in r.respaldo.values())


def test_un_actor_sin_propuestas_no_pide_respaldo() -> None:
    f = Falso()
    f.props = []
    assert app.propuestas_de(CTX, "actor_a", lector=f).respaldo == {}


def _p(n: int, sobre: str = "actor_a", **cambios: object) -> PercepcionLeida:
    base = PercepcionLeida(
        id=n, sobre=sobre, sobre_nombre=sobre.replace("_", " ").title(), sobre_tipo="actor",
        tono="favorable", quien="columnista", tema="agua", tema_descripcion="Agua", asunto="asunto",
        cita="cita", cita_verificada=True, fecha=LUNES, documento_tipo="prensa", documento_titulo="T",
        medio="Medio", medio_propio=False, cvegeo=None,
    )  # fmt: skip
    return replace(base, **cambios)  # type: ignore[arg-type]


PERCEPCIONES = [
    _p(1),
    _p(2, tono="desfavorable", quien="partido_propio", cvegeo="32010"),
    _p(3, tono="mixto", fecha=LUNES + timedelta(days=3)),
    _p(4, sobre="actor_b", tono="desfavorable"),
    _p(5, sobre="gobierno_estatal", sobre_tipo="gobierno", tono="desfavorable", quien="ciudadania"),
    _p(6, fecha=LUNES - timedelta(days=60)),
]


def test_la_percepcion_cuenta_por_tono_y_por_quien_y_separa_al_partido_propio() -> None:
    f = Falso()
    f.percs = PERCEPCIONES
    per = app.Periodo(LUNES - timedelta(days=30), HOY)
    r = app.percepcion(per, sobre="actor_a", lector=f)
    suyas = [p for p in PERCEPCIONES if p.sobre == "actor_a" and per.desde <= p.fecha <= per.hasta]
    assert r.total == len(suyas)
    assert r.por_tono == {t: sum(p.tono == t for p in suyas) for t in app.TONOS}
    assert r.por_quien["partido_propio"]["desfavorable"] == sum(p.quien == "partido_propio" for p in suyas)
    assert [p.id for p in r.recientes] == [
        p.id for p in sorted(suyas, key=lambda p: (p.fecha, p.id), reverse=True)
    ]


def test_el_resumen_de_percepcion_trae_a_todos_los_sujetos_aunque_se_filtre_uno() -> None:
    f = Falso()
    f.percs = PERCEPCIONES
    per = app.Periodo(LUNES - timedelta(days=30), HOY)
    r = app.percepcion(per, sobre="actor_b", lector=f)
    en_periodo = [p for p in PERCEPCIONES if per.desde <= p.fecha <= per.hasta]
    assert {x.sobre for x in r.resumen} == {p.sobre for p in en_periodo}
    assert all(set(x.por_tono) == set(app.TONOS) for x in r.resumen)
    assert r.total == sum(p.sobre == "actor_b" for p in en_periodo)


def test_la_percepcion_con_limite_cero_solo_trae_los_conteos() -> None:
    f = Falso()
    f.percs = PERCEPCIONES
    r = app.percepcion(app.Periodo(LUNES - timedelta(days=30), HOY), limite=0, lector=f)
    assert r.recientes == () and r.total > 0 and r.resumen


def test_la_percepcion_de_un_sujeto_sin_datos_da_ceros_y_conserva_el_resumen() -> None:
    f = Falso()
    f.percs = PERCEPCIONES
    r = app.percepcion(app.Periodo(LUNES - timedelta(days=30), HOY), sobre="nadie", lector=f)
    assert (r.total, r.por_tono, r.por_quien, r.recientes) == (0, dict.fromkeys(app.TONOS, 0), {}, ())
    assert r.resumen


def test_la_percepcion_con_municipio_solo_cuenta_las_de_ese_municipio() -> None:
    f = Falso()
    f.percs = PERCEPCIONES
    r = app.percepcion(app.Periodo(LUNES - timedelta(days=30), HOY), municipio="32010", lector=f)
    assert r.total == sum(p.cvegeo == "32010" for p in PERCEPCIONES)


def test_el_gasto_suma_los_rangos_y_dice_si_alguno_no_tiene_tope() -> None:
    f = Falso()
    (g,) = app.gasto(f.ads)
    con = [a for a in f.ads if a.gasto_minimo is not None]
    assert (g.anuncios, g.con_gasto) == (len(f.ads), len(con))
    assert g.minimo == sum(a.gasto_minimo for a in con if a.gasto_minimo) and g.maximo is None
    (con_tope,) = app.gasto([f.ads[0]])
    assert con_tope.maximo == f.ads[0].gasto_maximo


def test_la_ficha_de_rival_compara_con_el_candidato_y_usa_las_visitas_conectadas() -> None:
    pedidas: list[str] = []

    def visitas(actor: str, desde: date | None, hasta: date | None) -> VisitasDeActor:
        pedidas.append(actor)
        return _visitas(actor, desde, hasta)

    r = app.rival(CTX, "actor_b", PER, lector=Falso(), visitas=visitas)
    assert r.base_candidato == c.base_calculo(MENCIONES, "actor_a")
    assert r.comparabilidad == c.comparabilidad(
        [c.base_calculo(MENCIONES, "actor_a"), c.base_calculo(MENCIONES, "actor_b")],
        CTX.parametros.minimo_documentos_comparable,
        CTX.nombres,
    )
    pendientes = [
        m for m in MENCIONES if m.actor == "actor_b" and m.tipo in c.TIPOS_PROPUESTA and m.clave != "l-003"
    ]
    assert r.propuestas == 1 and r.por_consolidar == len(pendientes) and pedidas == ["actor_b"]
    assert all(e.actor == "actor_b" for e in r.encuadres) and r.encuadres


def test_la_actividad_trae_todas_las_semanas_del_periodo_con_las_vacias_en_cero() -> None:
    r = app.actividad(CTX, "actor_b", PER, lector=Falso(), visitas=_visitas)
    assert r.semanas[0][0] == c.semana(PER.desde) and r.semanas[-1][0] == c.semana(PER.hasta)
    assert all((b - a).days == 7 for (a, _), (b, _) in zip(r.semanas, r.semanas[1:], strict=False))
    assert sum(x.afirmaciones for _, x in r.semanas) == sum(1 for m in MENCIONES if m.actor == "actor_b")
    assert len(r.anuncios) == 3


def test_sin_visitas_conectadas_se_avisa_con_claridad(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "_visitas", None)
    with pytest.raises(RuntimeError, match=r"config/conexiones\.py"):
        app.actividad(CTX, "actor_b", PER, lector=Falso())


def test_las_citas_de_unas_afirmaciones_traen_su_detalle_por_clave() -> None:
    claves = ["l-002", "l-001", "l-002"]
    r = app.citas(claves, lector=Falso())
    assert set(r) == set(claves)
    assert all(r[k].clave == k and r[k].url for k in r)
    assert app.citas([], lector=Falso()) == {}
