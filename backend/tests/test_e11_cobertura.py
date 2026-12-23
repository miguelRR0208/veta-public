"""Integración (PostGIS real): cobertura por actor de E11, sesión 1.

Un paquete sintético (actores y medios ficticios) con documentos, afirmaciones con municipio y eventos
entra por los importadores reales de `entorno` y `gira`. Lo esperado se calcula en Python desde las mismas
listas de la prueba, sin SQL y nunca a mano: visitas (encabeza o acompaña), visitas en medio propio, última
visita de todo el historial con su marca de fecha de nota, menciones por tipo y tema, documentos del
municipio y base por actor.
La prioridad lee solo la fila del candidato.
"""

import csv
import io
from collections.abc import Iterable
from datetime import date
from typing import Any

import pytest
from django.apps import apps

from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.entorno.tests.integracion.test_conversacion_lector import conjunto as conjunto
from veta.gira.adaptadores.orm.cobertura import CoberturaMunicipio, RepositorioCoberturaOrm
from veta.gira.adaptadores.orm.eventos import Evento
from veta.gira.adaptadores.tareas.importacion import importar as importar_eventos
from veta.gira.aplicacion.cobertura import actualizar_cobertura
from veta.gira.dominio.cobertura import periodo as periodo_de
from veta.plataforma.adaptadores.orm.campana import CampanaActor
from veta.plataforma.aplicacion import catalogo_actores, configuracion, seguridad
from veta.plataforma.aplicacion.catalogo_actores import ActorNuevo
from veta.territorial.adaptadores.orm.repositorio_recalculo import RepositorioRecalculoOrm

pytestmark = pytest.mark.django_db(transaction=True)

HOY = date(2026, 10, 27)
MUNICIPIOS = ["32010", "32017", "32034", "32056"]
Actor = apps.get_model("plataforma", "Actor")

FECHAS = {
    1: "2026-10-01", 2: "2026-10-02", 3: "2026-10-03", 4: "2026-10-04", 5: "2026-10-05", 6: "2026-03-01",
}  # fmt: skip
PROPIOS = {5}
PROPIO = {"medio": "Medio P", "medio_propio": "si"}
DOCUMENTOS = [
    base._doc(i, fecha=f, url=f"https://{i}.mx/n", **(PROPIO if i in PROPIOS else {}))
    for i, f in FECHAS.items()
]
AFIRMACIONES = [
    base._af(1, "d-1", tipo="propuesta", tema="agua", municipios_clave="32010"),
    base._af(2, "d-2", tipo="diagnostico", tema="campo", municipios_clave="32010;32017"),
    base._af(
        3,
        "d-3",
        actor="actor_b",
        tipo="ataque",
        tema="agua",
        municipios_clave="32017",
        blanco="gobierno_estatal",
    ),
    base._af(4, "d-4", tipo="vision", tema="agua", municipios_clave=""),
    base._af(5, "d-5", tipo="propuesta", tema="campo", municipios_clave="32017"),
    base._af(6, "d-6", tipo="diagnostico", tema="agua", municipios_clave="32010"),  # fuera del periodo
]
COLUMNAS_EVENTOS = [
    "evento_id", "actor_id", "fecha", "fecha_es_publicacion", "municipio_clave", "localidad", "tipo",
    "con_quien", "doc_id", "notas",
]  # fmt: skip


def _ev(n: int, actor: str, cvegeo: str, doc: int, con: str = "", pub: str = "no") -> dict[str, str]:
    return {
        "evento_id": f"ev-000{n}", "actor_id": actor, "fecha": FECHAS[doc], "fecha_es_publicacion": pub,
        "municipio_clave": cvegeo, "localidad": "", "tipo": "reunion", "con_quien": con,
        "doc_id": f"d-{doc}", "notas": "",
    }  # fmt: skip


EVENTOS = [
    _ev(1, "actor_a", "32010", 1),
    _ev(2, "actor_b", "32010", 2, con="Actor A"),  # el candidato acompaña
    _ev(3, "actor_a", "32034", 5),  # solo en medio propio (R8)
    _ev(4, "actor_a", "32017", 6, pub="si"),  # fuera del periodo, con fecha de la nota
    _ev(5, "actor_b", "32056", 3),
]


def _csv(filas: list[dict[str, str]], columnas: list[str]) -> str:
    salida = io.StringIO()
    w = csv.DictWriter(salida, fieldnames=columnas, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    return salida.getvalue()


class RepoConMunicipios(RepositorioCoberturaOrm):
    """El repositorio real, con la lista de municipios fija (la prueba no carga el Marco Geoestadístico)."""

    def municipios(self, cve_ent: str) -> list[str]:
        return MUNICIPIOS


def _esperado(actor: str, p_inicio: date, p_fin: date) -> tuple[dict[str, dict[str, Any]], int]:
    nombre = {"actor_a": "Actor A", "actor_b": "Actor B"}[actor]
    fecha_doc = {f"d-{i}": date.fromisoformat(f) for i, f in FECHAS.items()}
    propio = {f"d-{i}" for i in PROPIOS}

    def dentro(f: date) -> bool:
        return p_inicio <= f <= p_fin

    por: dict[str, dict[str, Any]] = {}
    base_docs: set[str] = set()
    for e in EVENTOS:
        if e["actor_id"] != actor and nombre not in e["con_quien"].split(";"):
            continue
        f = date.fromisoformat(e["fecha"])
        d = por.setdefault(
            e["municipio_clave"],
            {
                "visitas": 0,
                "propias": 0,
                "historica": [],
                "tipos": {},
                "temas": {},
                "docs": set(),
                "menciones": 0,
            },
        )
        d["historica"].append((f, e["fecha_es_publicacion"] == "si"))
        if dentro(f):
            d["visitas"] += 1
            d["propias"] += e["doc_id"] in propio
            d["docs"].add(e["doc_id"])
            base_docs.add(e["doc_id"])
    for a in AFIRMACIONES:
        if a["actor"] != actor or not dentro(fecha_doc[a["doc_id"]]):
            continue
        base_docs.add(a["doc_id"])
        for cvegeo in filter(None, a["municipios_clave"].split(";")):
            d = por.setdefault(
                cvegeo,
                {
                    "visitas": 0,
                    "propias": 0,
                    "historica": [],
                    "tipos": {},
                    "temas": {},
                    "docs": set(),
                    "menciones": 0,
                },
            )
            d["menciones"] += 1
            d["tipos"][a["tipo"]] = d["tipos"].get(a["tipo"], 0) + 1
            d["temas"][a["tema"]] = d["temas"].get(a["tema"], 0) + 1
            d["docs"].add(a["doc_id"])
    return por, len(base_docs)


def _fila(d: dict[str, Any] | None) -> tuple[Any, ...]:
    if d is None:
        return (0, 0, None, None, 0, {}, {}, 0)
    historica = max(d["historica"], key=lambda x: (x[0], not x[1])) if d["historica"] else (None, None)
    return (d["visitas"], d["propias"], *historica, d["menciones"], d["tipos"], d["temas"], len(d["docs"]))


@pytest.fixture
def e11(conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any) -> tuple[Any, Any]:
    catalogo_actores.sembrar(
        [ActorNuevo("actor_a", "Actor A", "contendiente"), ActorNuevo("actor_b", "Actor B", "contendiente")]
    )
    miembros = base._miembros(
        documentos=DOCUMENTOS,
        afirmaciones=AFIRMACIONES,
        propuestas=[],
        cifras_citadas=[],
        textos={f"d-{i}": f"[titular] Titular {i}\n[§1] Texto {i}.\n" for i in FECHAS},
    )
    miembros["tablas/eventos.csv"] = _csv(EVENTOS, COLUMNAS_EVENTOS)
    v = base._version(conjunto, settings, miembros)
    assert base.importar_ok(v).estado == "completa"
    r = importar_eventos(v)
    assert r is not None and r.estado == "completa", r
    usuario = crear_usuario("operador-e11")
    a, b = (Actor.objects.get(clave=k) for k in ("actor_a", "actor_b"))
    campana = crear_campana("Campaña E11", miembros=(usuario,), candidato_actor_id=a.pk)
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        CampanaActor.objects.create(campana=campana, actor=b, rol_id="rival")
    return campana, usuario


def _filas(campana: Any, actor: int) -> Iterable[CoberturaMunicipio]:
    return CoberturaMunicipio.objects.filter(campana=campana, actor_id=actor).order_by("cvegeo")


def test_cobertura_por_actor_reproduce_el_calculo_desde_los_datos(e11: tuple[Any, Any]) -> None:
    campana, usuario = e11
    a, b = (Actor.objects.get(clave=k) for k in ("actor_a", "actor_b"))
    assert set(Evento.objects.values_list("origen_registro", flat=True)) == {"importado"}
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        r = actualizar_cobertura(campana.pk, repo=RepoConMunicipios(), hoy=HOY)
        assert r is not None and r.publicado
        p = periodo_de(HOY, configuracion.vigentes(campana.pk).parametros.ventana_atencion_dias)
        for clave, actor in (("actor_a", a), ("actor_b", b)):
            esperado, base_docs = _esperado(clave, p.inicio, p.fin)
            filas = list(_filas(campana, actor.pk))
            assert [f.cvegeo for f in filas] == MUNICIPIOS
            for f in filas:
                obtenido = (
                    f.visitas, f.visitas_solo_medio_propio, f.ultima_visita_historica,
                    f.ultima_visita_es_publicacion, f.menciones, f.menciones_por_tipo, f.temas_mencion,
                    f.documentos_municipio,
                )  # fmt: skip
                assert obtenido == _fila(esperado.get(f.cvegeo)), (clave, f.cvegeo)
                assert f.documentos_base == base_docs and f.es_candidato == (actor == a)
                assert (f.periodo_inicio, f.periodo_fin) == (p.inicio, p.fin)
        # Las cuatro clases salen de los mismos datos.
        clases = {f.cvegeo: f.clasificacion for f in _filas(campana, a.pk)}
        assert set(clases.values()) == {"atendido", "solo_de_paso", "solo_de_palabra", "ignorado"}
        # La prioridad lee solo la fila del candidato.
        leida = RepositorioRecalculoOrm().cobertura(campana.pk)
        assert {k: v.clasificacion for k, v in leida.items()} == clases


def test_una_visita_vieja_cuenta_para_los_dias_desde_la_ultima_pero_no_en_el_periodo(
    e11: tuple[Any, Any],
) -> None:
    campana, usuario = e11
    a = Actor.objects.get(clave="actor_a")
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        actualizar_cobertura(campana.pk, repo=RepoConMunicipios(), hoy=HOY)
        f = CoberturaMunicipio.objects.get(campana=campana, actor_id=a.pk, cvegeo="32017")
    vieja = next(e for e in EVENTOS if e["municipio_clave"] == "32017" and e["actor_id"] == "actor_a")
    assert f.ultima_visita is None and f.ultima_visita_historica == date.fromisoformat(vieja["fecha"])
    assert f.ultima_visita_es_publicacion is True
    assert f.ultima_visita_historica < f.periodo_inicio
