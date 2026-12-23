"""Unidad: consultas estatales de gira (E11, sesión 2) con un lector falso y la configuración sustituida."""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import Any

import pytest

from veta.gira.aplicacion import consultas
from veta.gira.dominio.cobertura import FilaCobertura, HechosMunicipio
from veta.gira.dominio.demanda import IndicadorDelTema, SenalLeida
from veta.gira.dominio.problemas import PercepcionLeida, SenalDetalle
from veta.gira.puertos.consultas import BaseActor, PrioridadLeida
from veta.gira.puertos.lectura import ActorEvento, VisitaLeida
from veta.plataforma.aplicacion import catalogo_actores, configuracion
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo

HOY = date(2026, 11, 12)


def _fila(cvegeo: str, visitas: int, menciones: int, ultima: date | None = None) -> FilaCobertura:
    clase = "atendido" if visitas and menciones else "solo_de_paso" if visitas else (
        "solo_de_palabra" if menciones else "ignorado"
    )  # fmt: skip
    return FilaCobertura(
        1, cvegeo, HechosMunicipio(visitas, menciones=menciones, ultima_visita_historica=ultima), clase
    )


@dataclass
class LectorFalso:
    senales: list[SenalLeida]
    indicadores: list[IndicadorDelTema]
    detalle: list[SenalDetalle] = field(default_factory=list)
    percepcion: list[PercepcionLeida] = field(default_factory=list)

    def senales_detalle(self) -> list[SenalDetalle]:
        return self.detalle

    def percepciones(self) -> list[PercepcionLeida]:
        return self.percepcion

    def visitas_estado(self, actor: Any, cvegeo: Any, desde: Any, hasta: Any) -> list[VisitaLeida]:
        base = dict(
            tipo="gira", localidad=None, con_quien=(), documento_titulo=None, documento_url=None, medio=None
        )
        return [
            VisitaLeida("e-1", ActorEvento("a", "A", "contendiente"), date(2026, 10, 3), False, doc_id="d-1",
                        medio_propio=False, cvegeo="32010", **base),  # type: ignore[arg-type]
            VisitaLeida("e-2", ActorEvento("a", "A", "contendiente"), date(2026, 9, 9), True, doc_id="d-2",
                        medio_propio=True, cvegeo="32017", **base),  # type: ignore[arg-type]
        ]  # fmt: skip

    def afirmaciones_de_visitas(
        self, evento_ids: Collection[str]
    ) -> dict[str, tuple[frozenset[int], list[tuple[int, str | None]]]]:
        return {"e-1": (frozenset({1}), [(1, "agua"), (1, "agua"), (2, "campo"), (1, None)])}

    def cobertura(self, campana_id: int, actor_id: int) -> tuple[dict[str, FilaCobertura], BaseActor | None]:
        filas = {
            "32010": _fila("32010", 1, 2, date(2026, 10, 3)),
            "32017": _fila("32017", 0, 1, date(2026, 3, 1)),
            "32034": _fila("32034", 0, 0),
        }
        return filas, BaseActor(date(2026, 8, 14), HOY, 4, 20, False)

    def prioridad(self, campana_id: int) -> dict[str, PrioridadLeida]:
        return {
            "32010": PrioridadLeida(Fraction(90), Fraction(2)),
            "32017": PrioridadLeida(Fraction(70), Fraction(5)),
            "32034": PrioridadLeida(Fraction(70), Fraction(7)),
            "32056": PrioridadLeida(None, None),
        }

    def nombres_municipios(self) -> dict[str, str]:
        return {"32010": "Uno", "32017": "Dos"}

    def senales_demanda(self, desde: date | None) -> list[SenalLeida]:
        return [s for s in self.senales if desde is None or s.fecha >= desde]

    def nombres_temas(self) -> dict[str, str]:
        return {"agua": "Agua"}

    def indicadores_demanda(self, campana_id: int, cve_ent: str) -> list[IndicadorDelTema]:
        return self.indicadores


@pytest.fixture
def campana(monkeypatch: pytest.MonkeyPatch) -> None:
    @dataclass
    class C:
        id: int = 7
        cve_ent: str = "32"
        candidato_actor_id: int = 1
        rivales: tuple[int, ...] = (2,)

    monkeypatch.setattr(configuracion, "campana", lambda _id: C())
    p = configuracion.Parametros()
    monkeypatch.setattr(
        configuracion,
        "vigentes",
        lambda _id: configuracion.VersionConfiguracion(1, p),  # type: ignore[attr-defined]
    )
    monkeypatch.setattr(
        catalogo_actores,
        "catalogo",
        lambda: {
            "a": ActorDelCatalogo(1, "a", "A", "contendiente", True),
            "b": ActorDelCatalogo(2, "b", "B", "contendiente", True),
        },
    )


def test_las_visitas_llevan_sus_temas_y_su_conteo_por_mes() -> None:
    r = consultas.visitas_estado(lector=LectorFalso([], []))  # type: ignore[arg-type]
    assert (r.total, r.con_fecha_de_publicacion, r.en_medio_propio, r.municipios) == (2, 1, 1, 2)
    assert r.por_mes == (("2026-10", 1), ("2026-09", 1))
    assert r.visitas[0].temas == (("agua", 2),) and r.visitas[1].temas == ()
    assert r.visitas[0].municipio == "Uno"


def test_cobertura_contra_prioridad(campana: None) -> None:
    r = consultas.cobertura_contra_prioridad(7, None, HOY, lector=LectorFalso([], []))  # type: ignore[arg-type]
    assert r is not None and r.actor.clave == "a" and [a.clave for a in r.actores] == ["a", "b"]
    assert [f.cvegeo for f in r.filas] == ["32010", "32017", "32034", "32056"]
    assert [f.lugar for f in r.filas] == [1, 2, 3, None] and r.sin_indice == ("32056",)
    assert [p.cvegeo for p in r.prioritarios_sin_visita] == ["32017", "32034"]
    dos = next(p for p in r.prioritarios if p.cvegeo == "32017")
    assert dos.dias_desde_ultima == (HOY - date(2026, 3, 1)).days and dos.deficit_atencion == 5.0
    assert r.base is not None and not r.base.suficiente
    rival = consultas.cobertura_contra_prioridad(7, "b", HOY, lector=LectorFalso([], []))  # type: ignore[arg-type]
    assert rival is not None and rival.actor.clave == "b" and not rival.actor.es_candidato
    with pytest.raises(consultas.ActorNoValido):
        consultas.cobertura_contra_prioridad(7, "z", HOY, lector=LectorFalso([], []))  # type: ignore[arg-type]


def test_la_demanda_y_su_cruce(campana: None) -> None:
    s = [
        SenalLeida("32010", "agua", "queja", i, date(2026, 10, 1), propio)
        for i, propio in ((1, False), (2, False), (3, False), (4, True))
    ] + [SenalLeida("32017", "agua", "queja", 9, date(2025, 1, 1), False)]  # fuera de 12 meses
    valores = {f"320{i:02d}": Fraction(i) for i in range(10, 20)}  # 32010 es el más bajo
    ind = IndicadorDelTema("agua", "I-050.X", "Agua entubada", "mas_es_mejor", "2025", valores)
    r = consultas.demanda_estatal(None, HOY, 7, lector=LectorFalso(s, [ind]))  # type: ignore[arg-type]
    assert r.meses == 12 and (r.demanda.documentos, r.demanda.en_medio_propio) == (4, 1)
    assert r.cruce is not None and len(r.cruce) == 1
    fila = r.cruce[0].filas[0]
    assert (fila.cvegeo, fila.documentos, fila.desfavorable, fila.coincide) == ("32010", 4, True, True)
    todo = consultas.demanda_estatal(0, HOY, None, lector=LectorFalso(s, [ind]))  # type: ignore[arg-type]
    assert todo.cruce is None and todo.demanda.documentos == 5 and todo.desde is None
    with pytest.raises(ValueError, match="meses"):
        consultas.demanda_estatal(5, HOY, None, lector=LectorFalso(s, []))  # type: ignore[arg-type]


def _det(
    i: int, asunto: str, cvegeo: str, medio: str, formulada_por: str = "ciudadania", **c: Any
) -> SenalDetalle:
    base: dict[str, Any] = dict(
        id=i, cvegeo=cvegeo, tema="agua", asunto=asunto, tipo="queja", formulada_por=formulada_por,
        documento_id=i, fecha=date(2026, 10, 1), documento_tipo="prensa", documento_titulo="Nota",
        medio_clave=medio, medio_nombre=medio, cita=None, cita_verificada=False,
    )  # fmt: skip
    base.update(c)
    return SenalDetalle(**base)


def test_la_demanda_trae_los_problemas_el_resumen_y_lo_sin_cobertura(campana: None) -> None:
    detalle = [
        _det(1, "falta de agua", "32010", "m1"),
        _det(2, "falta de agua", "32017", "m2"),
        _det(3, "baches", "32010", "m1", formulada_por="autoridad"),
        _det(4, "baches", "32010", "facebook", documento_tipo="redes",
             documento_titulo="Publicación en el grupo «Vecinos» (10 miembros)"),
    ]  # fmt: skip
    ps = [
        PercepcionLeida(
            id=1, cvegeo=None, sobre="gobierno_estatal", sobre_nombre="Gobierno del estado",
            sobre_tipo="gobierno", tono="desfavorable", quien="ciudadania", tema="agua", asunto="no hay agua",
            documento_id=4, fecha=date(2026, 10, 1), documento_tipo="redes",
            documento_titulo="Publicación en el grupo «Vecinos»",
            medio_clave="facebook", medio_nombre="Facebook", cita=None, cita_verificada=False,
        )
    ]  # fmt: skip
    lector = LectorFalso([], [], detalle, ps)
    r = consultas.demanda_estatal(0, HOY, None, lector=lector, entidades=("32",))  # type: ignore[arg-type]
    assert [p.asunto for p in r.problemas] == ["falta de agua", "baches"]
    assert r.resumen[0].cvegeo == "32010" and r.sin_cobertura == ()  # el falso solo conoce dos municipios
    assert r.redes is not None and r.redes.publicaciones == 1 and r.redes.percepcion[0].desfavorable == 1
    assert (r.quien, r.fuente) == ("todos", "todas")

    gente = consultas.demanda_estatal(0, HOY, None, quien="gente", lector=lector)  # type: ignore[arg-type]
    assert [p.asunto for p in gente.problemas] == ["falta de agua", "baches"]
    assert gente.problemas[1].quien == {"ciudadania": 1}

    prensa = consultas.demanda_estatal(0, HOY, None, fuente="prensa", lector=lector)  # type: ignore[arg-type]
    assert prensa.redes is None and {p.asunto for p in prensa.problemas} == {"falta de agua", "baches"}
    assert next(p for p in prensa.problemas if p.asunto == "baches").fuentes == 1
    solo_redes = consultas.demanda_estatal(0, HOY, None, fuente="redes", lector=lector)  # type: ignore[arg-type]
    assert [p.asunto for p in solo_redes.problemas] == ["baches"] and solo_redes.sin_cobertura == (
        ("32017", "Dos"),
    )
    with pytest.raises(ValueError):
        consultas.demanda_estatal(0, HOY, None, quien="vecinos", lector=lector)  # type: ignore[arg-type]


def _redes(i: int, cvegeo: str, formulada_por: str = "ciudadania", **c: Any) -> SenalDetalle:
    base: dict[str, Any] = dict(
        documento_tipo="redes", documento_titulo="Publicación en el grupo «Vecinos» (1,500 miembros)",
        medio_nombre="Facebook", cita=f"cita {i}", cita_verificada=True, fecha=date(2026, 10, i),
    )  # fmt: skip
    base.update(c)
    return _det(i, f"asunto {i}", cvegeo, "facebook", formulada_por, **base)


def test_lo_que_se_comenta_pagina_las_citas_de_redes_con_los_filtros_de_la_pantalla(campana: None) -> None:
    detalle = [
        _redes(1, "32010"),
        _redes(2, "32017", formulada_por="autoridad"),
        _redes(3, "32010", documento_titulo="Publicación en la página «Noticias» (9 seguidores)"),
        _redes(4, "32010", cita_verificada=False),  # sin verificar: no es cita
        _det(5, "prensa", "32010", "m1", cita="de un periódico", cita_verificada=True),  # no es de redes
    ]
    lector = LectorFalso([], [], detalle)

    def leer(**kw: Any) -> consultas.LoQueSeComenta:
        return consultas.lo_que_se_comenta(0, HOY, None, lector=lector, **kw)  # type: ignore[arg-type]

    todo = leer(limite=2)
    assert [c.texto for c in todo.pagina.citas] == ["cita 3", "cita 2"] and todo.pagina.total == 3
    resto = leer(limite=2, despues_de=todo.pagina.siguiente)
    assert [c.texto for c in resto.pagina.citas] == ["cita 1"] and resto.pagina.siguiente is None
    assert [f.nombre for f in todo.fuentes] == ["Vecinos", "Noticias"]
    assert (todo.municipios, todo.temas, todo.meses, todo.desde) == (("32010", "32017"), ("agua",), 0, None)

    assert [c.texto for c in leer(quien="gente").pagina.citas] == ["cita 3", "cita 1"]
    assert [c.texto for c in leer(municipio="32017").pagina.citas] == ["cita 2"]
    vecinos = todo.fuentes[0].clave
    assert [c.texto for c in leer(fuente=vecinos).pagina.citas] == ["cita 2", "cita 1"]
    assert len(leer(fuente=vecinos).fuentes) == 2  # las fuentes no se filtran por fuente

    with pytest.raises(ValueError, match="meses"):
        consultas.lo_que_se_comenta(5, HOY, None, lector=lector)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        leer(quien="vecinos")
    with pytest.raises(ValueError):
        leer(despues_de="mañana")
