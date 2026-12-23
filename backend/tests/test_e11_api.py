"""Integración (PostGIS real): rutas estatales de gira de E11, sesión 2 (`/api/gira/visitas`,
`/api/gira/cobertura` y `/api/demanda`), con sesión, segundo factor y campaña activa.

Sobre el paquete sintético de `test_e11_cobertura`. Lo esperado se calcula en Python desde las listas de la
prueba y las filas guardadas, nunca a mano. La demanda se siembra con señales sintéticas cuyas notas llevan un
nombre de persona inventado: no debe salir en ninguna respuesta (R5).
"""

from datetime import date
from typing import Any

import pytest
from django.apps import apps
from django.utils import timezone

from tests.test_e11_cobertura import EVENTOS, HOY, RepoConMunicipios
from tests.test_e11_cobertura import conjunto as conjunto
from tests.test_e11_cobertura import e11 as e11
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura as refrescar_entorno
from veta.gira.adaptadores.orm.cobertura import CoberturaMunicipio
from veta.gira.adaptadores.orm.lectura import refrescar_lectura as refrescar_gira
from veta.gira.aplicacion.cobertura import actualizar_cobertura
from veta.gira.dominio.demanda import NOTA_R10
from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.aplicacion import seguridad

pytestmark = pytest.mark.django_db(transaction=True)

CLAVE_SESION_CAMPANA = "campana_activa_id"
NOMBRE_INVENTADO = "Eufrosina Quintanilla Ficticia"
Actor = apps.get_model("plataforma", "Actor")
Documento = apps.get_model("entorno", "Documento")
TemaDiscurso = apps.get_model("entorno", "TemaDiscurso")
DemandaCiudadana = apps.get_model("entorno", "DemandaCiudadana")
PrioridadMunicipio = apps.get_model("territorial", "PrioridadMunicipio")

# (documento, municipio, tema, tipo): las señales sintéticas de demanda.
SENALES = [
    ("d-1", "32010", "agua", "queja"),
    ("d-2", "32010", "agua", "peticion"),
    ("d-2", "32010", "agua", "queja"),  # mismo documento: cuenta una vez
    ("d-5", "32010", "campo", "problema_reportado"),  # d-5 es de medio propio
    ("d-3", "32017", "agua", "queja"),
]
INDICES = {"32010": "80", "32017": "60", "32034": "40"}  # 32056 sin índice (incompleto)


@pytest.fixture
def api(e11: tuple[Any, Any], cliente_verificado: Any, operador: tuple[Any, Any]) -> tuple[Any, Any]:
    campana, usuario = e11
    with seguridad.con_contexto(None, [campana.pk]):
        Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
    for doc, cvegeo, tema, tipo in SENALES:
        d = Documento.objects.get(doc_id=doc)
        DemandaCiudadana.objects.create(
            documento=d, tipo_id=tipo, tema=TemaDiscurso.objects.get(clave=tema), cvegeo=cvegeo,
            fecha=d.fecha,
            notas=f"Lo dijo {NOMBRE_INVENTADO}",
        )  # fmt: skip
    refrescar_entorno()
    refrescar_gira()
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        actualizar_cobertura(campana.pk, repo=RepoConMunicipios(), hoy=HOY)
        for cvegeo in ("32010", "32017", "32034", "32056"):
            PrioridadMunicipio.objects.create(
                campana=campana, cvegeo=cvegeo, indice=INDICES.get(cvegeo), deficit_atencion="5",
                clave_calculo="prueba",
            )  # fmt: skip
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return cliente_verificado, campana


def test_las_visitas_del_estado_con_filtros(api: tuple[Any, Any]) -> None:
    cliente, _ = api
    r = cliente.get("/api/gira/visitas").json()
    con_municipio = [e for e in EVENTOS if e["municipio_clave"]]
    assert r["total"] == len(con_municipio)
    assert r["con_fecha_de_publicacion"] == sum(e["fecha_es_publicacion"] == "si" for e in con_municipio)
    assert sum(m["visitas"] for m in r["por_mes"]) == r["total"]
    assert "no es la agenda" in r["aviso"]
    # actor_a encabeza o acompaña («Actor A» en con_quien)
    del_a = [e for e in con_municipio if e["actor_id"] == "actor_a" or "Actor A" in e["con_quien"].split(";")]
    r_a = cliente.get("/api/gira/visitas", {"actor": "actor_a"}).json()
    assert {v["evento_id"] for v in r_a["visitas"]} == {e["evento_id"] for e in del_a}
    assert {v["evento_id"] for v in r_a["visitas"] if v["acompana"]} == {
        e["evento_id"] for e in del_a if e["actor_id"] != "actor_a"
    }
    r_m = cliente.get("/api/gira/visitas", {"municipio": "32010", "desde": "2026-10-02"}).json()
    assert {v["evento_id"] for v in r_m["visitas"]} == {
        e["evento_id"]
        for e in con_municipio
        if e["municipio_clave"] == "32010" and date.fromisoformat(e["fecha"]) >= date(2026, 10, 2)
    }
    assert cliente.get("/api/gira/visitas", {"desde": "2026-10-05", "hasta": "2026-10-01"}).status_code == 400


def test_los_temas_de_una_visita_son_los_de_sus_actores_en_su_documento(api: tuple[Any, Any]) -> None:
    from tests.test_e11_cobertura import AFIRMACIONES

    cliente, _ = api
    nombres = {"Actor A": "actor_a", "Actor B": "actor_b"}
    for v in cliente.get("/api/gira/visitas").json()["visitas"]:
        ev = next(e for e in EVENTOS if e["evento_id"] == v["evento_id"])
        actores = {ev["actor_id"], *(nombres[c] for c in ev["con_quien"].split(";") if c)}
        esperado: dict[str, int] = {}
        for a in AFIRMACIONES:
            if a["doc_id"] == ev["doc_id"] and a["actor"] in actores and a["tema"]:
                esperado[a["tema"]] = esperado.get(a["tema"], 0) + 1
        assert v["temas"] == esperado, v["evento_id"]


def test_la_cobertura_contra_prioridad_del_candidato_y_de_un_rival(api: tuple[Any, Any]) -> None:
    cliente, campana = api
    r = cliente.get("/api/gira/cobertura").json()
    assert r["actor"]["clave"] == "actor_a" and r["actor"]["es_candidato"]
    assert [a["clave"] for a in r["actores"]] == ["actor_a", "actor_b"]
    orden = sorted(INDICES, key=lambda c: (-int(INDICES[c]), c))
    assert [f["cvegeo"] for f in r["filas"]] == [*orden, "32056"]
    assert [f["lugar"] for f in r["filas"]] == [1, 2, 3, None]
    assert r["sin_indice"] == [{"cvegeo": "32056", "municipio": "32056"}]
    a = Actor.objects.get(clave="actor_a")
    with seguridad.con_contexto(None, [campana.pk]):
        guardadas = {f.cvegeo: f for f in CoberturaMunicipio.objects.filter(campana=campana, actor=a)}
    sin_visita = [c for c in orden if guardadas[c].visitas == 0]
    assert [p["cvegeo"] for p in r["prioritarios_sin_visita"]] == sin_visita
    hoy = timezone.localdate()
    for p in r["prioritarios_sin_visita"]:
        g = guardadas[p["cvegeo"]]
        assert p["lugar"] == orden.index(p["cvegeo"]) + 1 and p["deficit_atencion"] == "5"
        esperado = None if g.ultima_visita_historica is None else (hoy - g.ultima_visita_historica).days
        assert p["dias_desde_ultima"] == esperado
    for f in r["filas"]:
        g = guardadas[f["cvegeo"]]
        assert (f["visitas"], f["menciones"], f["clasificacion"], f["menciones_por_tipo"]) == (
            g.visitas,
            g.menciones,
            g.clasificacion,
            g.menciones_por_tipo,
        )
    rival = cliente.get("/api/gira/cobertura", {"actor": "actor_b"}).json()
    assert rival["actor"]["clave"] == "actor_b" and not rival["actor"]["es_candidato"]
    assert [f["lugar"] for f in rival["filas"]] == [1, 2, 3, None]  # la prioridad es la de la campaña
    assert cliente.get("/api/gira/cobertura", {"actor": "nadie"}).status_code == 404


def test_la_cobertura_pide_campana_activa(api: tuple[Any, Any]) -> None:
    cliente, _ = api
    sesion = cliente.session
    del sesion[CLAVE_SESION_CAMPANA]
    sesion.save()
    assert cliente.get("/api/gira/cobertura").status_code == 403


def test_la_demanda_estatal_cuenta_documentos_distintos_sin_nombres(api: tuple[Any, Any]) -> None:
    cliente, _ = api
    r = cliente.get("/api/demanda", {"meses": 0})
    texto = r.content.decode()
    assert r.status_code == 200 and NOMBRE_INVENTADO not in texto and "Quintanilla" not in texto
    d = r.json()
    assert d["nota"] == NOTA_R10 and d["meses"] == 0 and d["desde"] is None
    propios = {"d-5"}
    docs = {s[0] for s in SENALES}
    assert (d["documentos"], d["en_medio_propio"]) == (len(docs), len(docs & propios))
    por_tema: dict[str, set[str]] = {}
    for doc, _, tema, _ in SENALES:
        por_tema.setdefault(tema, set()).add(doc)
    assert {g["clave"]: (g["documentos"], g["en_medio_propio"]) for g in d["por_tema"]} == {
        t: (len(s), len(s & propios)) for t, s in por_tema.items()
    }
    assert [g["clave"] for g in d["por_tema"]] == sorted(por_tema, key=lambda t: (-len(por_tema[t]), t))
    agua_32010 = next(
        c for g in d["por_tema"] if g["clave"] == "agua" for c in g["detalle"] if c["clave"] == "32010"
    )
    assert agua_32010["documentos"] == len({doc for doc, c, t, _ in SENALES if c == "32010" and t == "agua"})
    assert d["cruce"] == []  # la campaña aún no tiene indicadores asignados


def test_la_demanda_sin_campana_no_trae_cruce(api: tuple[Any, Any]) -> None:
    cliente, _ = api
    sesion = cliente.session
    del sesion[CLAVE_SESION_CAMPANA]
    sesion.save()
    d = cliente.get("/api/demanda").json()
    assert d["cruce"] is None and d["meses"] == 12
    assert cliente.get("/api/demanda", {"meses": 5}).status_code == 400


def test_configurar_demanda_omite_lo_que_no_esta_cargado(api: tuple[Any, Any]) -> None:
    """La base de prueba no tiene los indicadores de la semilla: el comando avisa y no siembra nada."""
    import io

    from django.core.management import call_command

    _, campana = api
    salida = io.StringIO()
    call_command("configurar_demanda", campana.pk, stdout=salida)
    texto = salida.getvalue()
    assert "0 indicadores de la demanda sembrados" in texto and "Se omite" in texto
    IndicadorDemanda = apps.get_model("gira", "IndicadorDemanda")
    with seguridad.con_contexto(None, [campana.pk]):
        assert not IndicadorDemanda.objects.filter(campana=campana).exists()


def test_la_pagina_de_indicadores_de_la_demanda_abre_con_campana(api: tuple[Any, Any]) -> None:
    from django.urls import reverse

    cliente, _ = api
    assert cliente.get(reverse("admin:gira_indicadordemanda_changelist")).status_code == 200
    pagina = cliente.get(reverse("admin:gira_indicadordemanda_add"))
    assert pagina.status_code == 200 and "agua" in pagina.content.decode()


def test_la_demanda_por_asunto_cuenta_fuentes_distintas_filtra_y_no_trae_nombres(
    api: tuple[Any, Any],
) -> None:
    """Rediseño del 3 dic 2026: la unidad es el asunto; las notas (con un nombre inventado) nunca salen."""
    cliente, _ = api
    asuntos = {"d-1": "falta de agua", "d-2": "Falta de agua", "d-3": "falta de agua", "d-5": "plagas"}
    for doc, asunto in asuntos.items():
        DemandaCiudadana.objects.filter(documento__doc_id=doc).update(asunto=asunto)
    DemandaCiudadana.objects.filter(documento__doc_id="d-2", tipo_id="queja").update(
        formulada_por_id="autoridad"
    )
    refrescar_entorno()
    r = cliente.get("/api/demanda", {"meses": 0})
    texto = r.content.decode()
    assert r.status_code == 200 and NOMBRE_INVENTADO not in texto and "Quintanilla" not in texto
    d = r.json()
    assert d["nota_honestidad"].startswith("Son señales de lo que se publica, no una encuesta")
    medio = {x.doc_id: x.medio_id for x in Documento.objects.filter(doc_id__in=asuntos)}
    agua = d["problemas"][0]
    assert agua["clave"] == "falta de agua" and agua["senales"] == 4
    assert agua["fuentes"] == len({medio["d-1"], medio["d-2"], medio["d-3"]})
    assert sorted(m["cvegeo"] for m in agua["municipios"]) == ["32010", "32017"]
    assert agua["amplitud"] == 2 * agua["fuentes"] and agua["cita"] is None
    assert agua["quien"] == {"no_se_sabe": 3, "autoridad": 1}
    assert d["senales"] == 5 and d["senales_sin_asunto"] == 0
    assert {m["cvegeo"] for m in d["sin_cobertura"]}.isdisjoint({"32010", "32017"})
    assert d["resumen_municipios"][0]["oracion"].startswith("En ")
    assert d["redes"] is not None and d["redes"]["problemas"] == []
    auto = cliente.get("/api/demanda", {"meses": 0, "quien": "medios_autoridades"}).json()
    assert [(p["clave"], p["senales"]) for p in auto["problemas"]] == [("falta de agua", 1)]
    assert cliente.get("/api/demanda", {"meses": 0, "fuente": "prensa"}).json()["redes"] is None
    assert cliente.get("/api/demanda", {"quien": "vecinos"}).status_code == 400
    assert cliente.get("/api/demanda", {"fuente": "tele"}).status_code == 400


def test_lo_que_se_comenta_trae_las_citas_de_redes_por_fuente_sin_notas_ni_nombres(
    api: tuple[Any, Any],
) -> None:
    """4 dic 2026: `/api/demanda/redes` con una publicación de grupo; las notas (con nombre) nunca salen."""
    cliente, _ = api
    Documento.objects.filter(doc_id="d-3").update(
        tipo_id="redes", titulo="Publicación en el grupo «Vecinos de prueba» (1,200 miembros)"
    )
    DemandaCiudadana.objects.filter(documento__doc_id="d-3").update(
        asunto="falta de agua", cita="Llevamos dos semanas sin agua en la colonia", cita_coincide=True
    )
    refrescar_entorno()
    r = cliente.get("/api/demanda/redes", {"meses": 0, "limite": 1})
    texto = r.content.decode()
    assert r.status_code == 200 and NOMBRE_INVENTADO not in texto and "Quintanilla" not in texto
    d = r.json()
    assert d["nota"].startswith("Publicaciones públicas de grupos y páginas de Facebook")
    (fuente,) = d["fuentes"]
    assert (fuente["clase"], fuente["nombre"], fuente["tamano"], fuente["unidad"]) == (
        "grupo",
        "Vecinos de prueba",
        1200,
        "miembros",
    )
    assert fuente["municipios"] == [{"cvegeo": "32017", "municipio": fuente["municipios"][0]["municipio"]}]
    (cita,) = d["citas"]
    assert cita["texto"] == "Llevamos dos semanas sin agua en la colonia" and cita["clase"] == "queja"
    assert (cita["cvegeo"], cita["fuente"], d["total"], d["siguiente"]) == ("32017", fuente["clave"], 1, None)
    assert [m["clave"] for m in d["municipios"]] == ["32017"] and [t["clave"] for t in d["temas"]] == ["agua"]
    vacia = cliente.get("/api/demanda/redes", {"meses": 0, "quien": "medios_autoridades"}).json()
    assert vacia["citas"] == [] and vacia["fuentes"] == []
    assert cliente.get("/api/demanda/redes", {"quien": "vecinos"}).status_code == 400
    assert cliente.get("/api/demanda/redes", {"despues_de": "mañana"}).status_code == 400
    assert cliente.get("/api/demanda/redes", {"meses": 5}).status_code == 400
