"""Integración (PostGIS real): el lector de la conversación (E9, sesión 2) contra oro y plata.

Datos sintéticos del paquete de `test_importacion_discurso` (actores y medios ficticios). Los valores
esperados se calculan con el ORM sobre lo importado, nunca a mano. Con el paquete real (si está montado), la
matriz que sale del lector reproduce «Temas por actor» de `validacion.md`.
"""

import ast
import hashlib
import os
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command

from veta.entorno.adaptadores.orm.discurso import (
    Afirmacion,
    AfirmacionActorMencionado,
    AfirmacionBlanco,
    AfirmacionMunicipio,
    DocumentoTexto,
)
from veta.entorno.adaptadores.orm.lector_conversacion import LectorConversacionOrm
from veta.entorno.aplicacion import conversacion as app
from veta.entorno.dominio import conversacion as c
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.plataforma.aplicacion.configuracion import Parametros

pytestmark = pytest.mark.django_db(transaction=True)

PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")
VALIDACION = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe")) / "datos" / "veta" / "validacion.md"
BOLETIN = " ".join(f"palabra{i} del boletín oficial" for i in range(60))


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return base.Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _importar(conjunto: Any, settings: Any, variante: str = "") -> None:
    """Cinco documentos: tres medios independientes con el mismo boletín en dos días, uno en medio propio y
    otro con texto distinto; afirmaciones con blanco ligado a un actor, mencionados y municipios."""
    medios = {3: "Medio B", 4: "Medio C", 5: "Medio P"}
    documentos = [base._doc(1, titulo=f"Titular uno{variante}"), base._doc(2)] + [
        base._doc(i, medio=medios[i], url=f"https://{i}.mx/n", medio_propio="si" if i == 5 else "no",
                  fecha="2026-10-02")
        for i in (3, 4, 5)
    ]  # fmt: skip
    miembros = base._miembros(
        documentos=documentos,
        afirmaciones=[
            base._af(1),
            base._af(2, "d-2", localizador="00:00:10", municipios_clave="32010;32056"),
            base._af(3, "d-3", tipo="ataque", blanco="gobierno_estatal;actor_b"),
            base._af(4, "d-3", actor="actor_b", tema="campo", actores_mencionados="actor_a"),
            base._af(5, "d-5", tipo="propuesta"),
        ],
        textos={
            "d-1": f"[titular] Titular uno\n[§1] {BOLETIN}\n",
            "d-2": base.TEXTO_D2,
            "d-3": f"[titular] Titular tres\n[§1] {BOLETIN}\n",
            "d-4": f"[titular] Titular cuatro\n[§1] {BOLETIN}\n",
            "d-5": f"[titular] Titular cinco\n[§1] {BOLETIN}\n",
        },
    )
    miembros["catalogos/blancos.csv"] = base._csv(
        [
            {"blanco": "gobierno_estatal", "tipo": "gobierno", "descripcion": "Gobierno"},
            {"blanco": "actor_b", "tipo": "actor", "descripcion": "Actor B"},
        ]
    )
    miembros["catalogos/medios.csv"] = base._csv(
        [
            {"medio": m, "dominio": d, "medio_propio": p, "metodo": "wp_api", "notas": ""}
            for m, d, p in [("Medio A", "a.mx", "no"), ("Medio B", "3.mx", "no"), ("Medio C", "4.mx", "no"),
                            ("Medio P", "5.mx", "si")]
        ]
    )  # fmt: skip
    v = base._version(conjunto, settings, miembros)
    assert base.importar_ok(v).estado == "completa"


def test_las_menciones_son_las_afirmaciones_vigentes_con_sus_puentes(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    menciones = {m.clave: m for m in LectorConversacionOrm().menciones(None, None)}
    vigentes = Afirmacion.objects.filter(vigente=True).select_related("documento__medio", "actor")
    assert set(menciones) == {a.afirmacion_id for a in vigentes}
    for a in vigentes:
        m = menciones[a.afirmacion_id]
        blancos = AfirmacionBlanco.objects.filter(afirmacion=a).select_related("blanco__actor")
        sobre = {x.actor.clave for x in AfirmacionActorMencionado.objects.filter(afirmacion=a)} | {
            b.blanco.actor.clave for b in blancos if b.blanco.actor
        }
        assert m.actor == a.actor.clave and m.fecha == a.documento.fecha
        assert m.medio_propio == a.documento.medio.es_propio and m.fuente == a.documento.tipo_id
        assert set(m.blancos) == {b.blanco.clave for b in blancos} and set(m.sobre) == sobre
        assert set(m.municipios) == set(
            AfirmacionMunicipio.objects.filter(afirmacion=a).values_list("cvegeo", flat=True)
        )
    assert any(len(m.blancos) == 2 for m in menciones.values())  # el blanco compuesto llega separado
    assert any(m.sobre for m in menciones.values()) and any(m.medio_propio for m in menciones.values())


def test_la_ventana_es_por_fecha_de_publicacion(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    lector = LectorConversacionOrm()
    todas = lector.menciones(None, None)
    un_dia = min(m.fecha for m in todas)
    assert {m.clave for m in lector.menciones(un_dia, un_dia)} == {
        m.clave for m in todas if m.fecha == un_dia
    }


def test_el_detalle_trae_lo_necesario_para_citar(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    a = Afirmacion.objects.select_related("documento__medio").get(afirmacion_id="lote_001-003")
    (d,) = LectorConversacionOrm().detalle([a.afirmacion_id])
    assert (d.texto, d.localizador, d.documento, d.medio, d.fecha, d.url) == (
        a.texto, a.localizador, a.documento.doc_id, a.documento.medio.nombre, a.documento.fecha,
        a.documento.url,
    )  # fmt: skip


def test_los_textos_de_prensa_salen_sin_titular_y_el_boletin_se_senala(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    lector = LectorConversacionOrm()
    textos = {t.documento: t for t in lector.textos_prensa(None, None)}
    prensa = DocumentoTexto.objects.filter(documento__tipo_id="prensa", documento__vigente=True)
    assert set(textos) == {t.documento.doc_id for t in prensa if t.documento}
    assert all("Titular" not in t.texto for t in textos.values())
    ctx = app.Contexto("actor_a", ("actor_b",), {"actor_a": "A", "actor_b": "B"}, Parametros(), None)
    fechas = [t.fecha for t in textos.values()]
    senales = app.senales_coordinadas(ctx, app.Periodo(min(fechas), max(fechas)), lector=lector)
    independientes = {t.medio for t in textos.values() if BOLETIN in t.texto and not t.medio_propio}
    propios = {t.medio for t in textos.values() if BOLETIN in t.texto and t.medio_propio}
    assert [(s.senal.medios, s.senal.medios_propios) for s in senales] == [
        (tuple(sorted(independientes)), tuple(sorted(propios)))
    ]


def test_las_propuestas_traen_sus_afirmaciones_y_fechas(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    (p,) = LectorConversacionOrm().propuestas()
    ligadas = Afirmacion.objects.filter(propuestas__propuesta__propuesta_id=p.clave).select_related(
        "documento"
    )
    assert set(p.afirmaciones) == {a.afirmacion_id for a in ligadas}
    assert p.primera == min(a.documento.fecha for a in ligadas)


@pytest.mark.skipif(
    not PAQUETE or not Path(PAQUETE).is_file() or not VALIDACION.is_file(),
    reason="sin VETA_PAQUETE_DISCURSO o sin VETA_PROTOTIPO",
)
def test_con_el_paquete_real_el_lector_reproduce_temas_por_actor(conjunto: Any, settings: Any) -> None:
    origen = Path(str(PAQUETE))
    datos = origen.read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    v = base.Version.objects.create(
        conjunto=conjunto, sha256=sha, ruta=destino.name, nombre_original=origen.name, bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z", mecanismo_usado_id="M-08", obtenido_por="sistema",
        estado_id="recibida", ficha={},
    )  # fmt: skip
    assert base.importar_ok(v.pk).estado == "completa"
    cuerpo = VALIDACION.read_text(encoding="utf-8").split("## Temas por actor (afirmaciones)", 1)[1]
    control = {
        linea[2:].split(": ", 1)[0]: ast.literal_eval(linea[2:].split(": ", 1)[1])
        for linea in cuerpo.split("\n## ", 1)[0].splitlines()
        if linea.startswith("- ")
    }
    lector = LectorConversacionOrm()
    matriz = c.matriz_temas(lector.menciones(None, None), [], set(), lector.catalogo().orden_concrecion)
    assert (
        control
        and {t: {a: x.afirmaciones for a, x in celdas.items()} for t, celdas in matriz.items()} == control
    )
