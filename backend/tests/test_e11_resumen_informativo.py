"""Integración (PostGIS real): resumen informativo por la API de exportaciones (E11, sesión 3; RF-M2-03).

Sobre el paquete sintético de `test_e11_cobertura` y los datos de `test_e11_reglas_gira`, con el municipio
32010 agregado al catálogo territorial. Lo esperado se calcula desde las listas de las pruebas, nunca a mano:
lo que se dice (afirmaciones que nombran el municipio), las visitas del candidato (encabeza o acompaña) y la
demanda en documentos distintos. Comprueba también que no salen nombres del público (R5), que no hay palabras
de agenda y que, sin encuestas, se exporta en veda (L-05).
"""

from datetime import date, timedelta
from typing import Any

import pytest
from django.apps import apps
from django.utils import timezone

from tests.test_e11_api import CLAVE_SESION_CAMPANA
from tests.test_e11_cobertura import AFIRMACIONES, EVENTOS, PROPIOS
from tests.test_e11_cobertura import conjunto as conjunto
from tests.test_e11_cobertura import e11 as e11
from tests.test_e11_reglas_gira import gira as gira
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura as refrescar_entorno
from veta.entregables.dominio.entregable import NOTA_DEMANDA, palabras_de_agenda
from veta.gira.adaptadores.orm.lectura import refrescar_lectura as refrescar_gira
from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.aplicacion import configuracion, seguridad
from veta.territorial.adaptadores.orm.repositorio import RepositorioTerritorioOrm
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.tests.integracion.datos_sinteticos import _cuadro

pytestmark = pytest.mark.django_db(transaction=True)

NOMBRE_INVENTADO = "Eufrosina Quintanilla Ficticia"
Documento = apps.get_model("entorno", "Documento")
TemaDiscurso = apps.get_model("entorno", "TemaDiscurso")
DemandaCiudadana = apps.get_model("entorno", "DemandaCiudadana")
Version = apps.get_model("ingesta", "Version")
PrioridadMunicipio = apps.get_model("territorial", "PrioridadMunicipio")
DEMANDA_32010 = [(1, "agua"), (2, "agua"), (5, "campo")]  # d-5 es de medio propio


@pytest.fixture
def cliente(gira: tuple[Any, Any], cliente_verificado: Any, operador: tuple[Any, Any]) -> tuple[Any, Any]:
    campana, _ = gira
    version = Version.objects.get(sha256="f" * 64)
    RepositorioTerritorioOrm().guardar_municipio(
        "32010", "32", "010", "Municipio Diez", _cuadro(2_530_000), version.pk
    )
    assert Territorio.objects.filter(cvegeo="32010").exists()
    for doc, tema in DEMANDA_32010:
        d = Documento.objects.get(doc_id=f"d-{doc}")
        DemandaCiudadana.objects.create(
            documento=d, tipo_id="queja", tema=TemaDiscurso.objects.get(clave=tema), cvegeo="32010",
            fecha=d.fecha, notas=f"Lo dijo {NOMBRE_INVENTADO}",
        )  # fmt: skip
    refrescar_entorno()
    refrescar_gira()
    with seguridad.con_contexto(None, [campana.pk]):
        Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
    sesion = cliente_verificado.session
    sesion[CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    return cliente_verificado, campana


def _previa(cliente: Any) -> Any:
    cuerpo = {
        "tipo": "resumen_informativo",
        "formato": "pdf",
        "destinatario": "Equipo de gira",
        "cvegeo": "32010",
    }
    return cliente.post("/api/exportaciones/vista-previa", cuerpo, content_type="application/json")


def test_el_resumen_informativo_del_municipio(cliente: tuple[Any, Any]) -> None:
    c, campana = cliente
    r = _previa(c)
    assert r.status_code == 200, r.content
    texto = r.content.decode()
    d = r.json()
    assert d["tipo"] == "resumen_informativo" and d["titulo"] == "Resumen informativo · Municipio Diez"
    assert "USO INTERNO" in d["encabezado"]["marca"]
    # (d) sin nombres del público y (b) sin palabras de agenda
    assert NOMBRE_INVENTADO not in texto and "Quintanilla" not in texto
    assert palabras_de_agenda(texto) == []

    # Lo que se dice: afirmaciones vigentes que nombran el municipio, de cualquier actor.
    del_municipio = [a for a in AFIRMACIONES if "32010" in a["municipios_clave"].split(";")]
    assert d["discurso"]["afirmaciones"] == len(del_municipio)
    assert d["discurso"]["documentos"] == len({a["doc_id"] for a in del_municipio})
    assert len(d["discurso"]["citas"]) == min(2, len(del_municipio))

    # Visitas del candidato (encabeza o acompaña), de todo lo registrado.
    suyas = [
        e for e in EVENTOS
        if e["municipio_clave"] == "32010"
        and (e["actor_id"] == "actor_a" or "Actor A" in e["con_quien"].split(";"))
    ]  # fmt: skip
    v = d["visitas"]
    assert v["actor"] == "Actor A" and v["total"] == len(suyas)
    ultima = max(suyas, key=lambda e: e["fecha"])
    hoy = timezone.localdate()
    assert v["ultima"]["fecha"] == ultima["fecha"]
    assert v["ultima"]["dias"] == (hoy - date.fromisoformat(ultima["fecha"])).days
    assert v["ultima"]["fecha_es_publicacion"] == (ultima["fecha_es_publicacion"] == "si")

    # (c) La demanda: documentos distintos, medio propio aparte y la nota R10.
    dem = d["demanda"]
    docs = {doc for doc, _ in DEMANDA_32010}
    assert (dem["documentos"], dem["medio_propio"]) == (len(docs), len(docs & PROPIOS))
    assert dem["nota"] == NOTA_DEMANDA
    por_tema: dict[str, set[int]] = {}
    for doc, tema in DEMANDA_32010:
        por_tema.setdefault(tema, set()).add(doc)
    nombres = dict(TemaDiscurso.objects.values_list("clave", "descripcion"))
    assert {x["tema"]: (x["documentos"], x["medio_propio"]) for x in dem["temas"]} == {
        nombres[t]: (len(s), len(s & PROPIOS)) for t, s in por_tema.items()
    }

    # Prioridad y cobertura del candidato: las de la fila de prioridad que usó el índice.
    with seguridad.con_contexto(None, [campana.pk]):
        fila = PrioridadMunicipio.objects.get(campana=campana, cvegeo="32010")
    assert d["prioridad"]["lugar"] == 1 and d["prioridad"]["cobertura"] == fila.clasificacion_cobertura


def test_h_sin_encuestas_se_exporta_en_veda(cliente: tuple[Any, Any]) -> None:
    c, campana = cliente
    with seguridad.con_contexto(None, [campana.pk]):
        manana = timezone.localdate() + timedelta(days=1)
        configuracion.cambiar_parametros(campana.pk, {"fecha_jornada": manana}, usuario_id=None)
    assert _previa(c).status_code == 200
