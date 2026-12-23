"""Integración (PostGIS real): reglas `prioritario_sin_atencion` y `coincidencia_demanda` (E11, sesión 3).

Sobre el paquete sintético de `test_e11_cobertura` (actores ficticios, municipios 32010 a 32056) y los
indicadores sintéticos de territorial (municipios 32001 a 32003). Lo esperado se calcula en Python desde las
listas de las pruebas, nunca a mano:

- prioritario sin atención: los prioritarios del índice sin visita del candidato en la ventana, con base
  suficiente; su evidencia son las afirmaciones del candidato que lo nombran en la ventana y su última visita;
- coincidencia: documentos independientes de demanda del tema en el quintil adverso del indicador asignado;
  su evidencia son las señales independientes (tipo nuevo `demanda_ciudadana`, que el disparador acepta) y el
  valor del indicador;
- `territorial.prioridad_actualizada` corre la familia en la campaña.
"""

from datetime import date
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction

from tests.test_e11_cobertura import AFIRMACIONES, EVENTOS, FECHAS, HOY, PROPIOS, RepoConMunicipios
from tests.test_e11_cobertura import conjunto as conjunto
from tests.test_e11_cobertura import e11 as e11
from veta.compartido.eventos import EventoDominio
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura as refrescar_entorno
from veta.gira.aplicacion.cobertura import actualizar_cobertura
from veta.gira.dominio.cobertura import periodo as periodo_de
from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo, HallazgoEvidencia
from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.adaptadores.tareas import motor as tareas
from veta.hallazgos.aplicacion.motor import GIRA, correr_reglas
from veta.hallazgos.dominio.hallazgo import numeros_sin_sustento
from veta.plataforma.aplicacion import configuracion, seguridad
from veta.territorial.tests.integracion.datos_sinteticos import CIFRAS, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)

Documento = apps.get_model("entorno", "Documento")
TemaDiscurso = apps.get_model("entorno", "TemaDiscurso")
DemandaCiudadana = apps.get_model("entorno", "DemandaCiudadana")
PrioridadMunicipio = apps.get_model("territorial", "PrioridadMunicipio")
IndicadorDemanda = apps.get_model("gira", "IndicadorDemanda")

INDICES = {"32010": "80", "32017": "60", "32034": "40"}  # 32056 sin índice
DEFICIT = "0.5"
INDICADOR = "I-047.PCN_DESP_INSEG"  # «más es peor»: el quintil adverso es el valor más alto
# (documento, municipio) de las señales de agua: d-5 es de medio propio.
SENALES = [(1, "32001"), (2, "32001"), (3, "32001"), (5, "32001"), (1, "32003")]


@pytest.fixture
def gira(e11: tuple[Any, Any]) -> tuple[Any, Any]:
    campana, usuario = e11
    sembrar_lectura()
    agua = TemaDiscurso.objects.get(clave="agua")
    for doc, cvegeo in SENALES:
        d = Documento.objects.get(doc_id=f"d-{doc}")
        DemandaCiudadana.objects.create(documento=d, tipo_id="queja", tema=agua, cvegeo=cvegeo, fecha=d.fecha)
    refrescar_entorno()
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        configuracion.cambiar_parametros(
            campana.pk, {"minimo_documentos_cobertura": 3}, usuario_id=usuario.pk
        )
        actualizar_cobertura(campana.pk, repo=RepoConMunicipios(), hoy=HOY)
        for cvegeo in ("32010", "32017", "32034", "32056"):
            PrioridadMunicipio.objects.create(
                campana=campana, cvegeo=cvegeo, indice=INDICES.get(cvegeo), deficit_atencion=DEFICIT,
                clave_calculo="prueba",
            )  # fmt: skip
        IndicadorDemanda.objects.create(campana=campana, tema="agua", indicador=INDICADOR)
    return campana, usuario


def _correr(campana_id: int) -> Any:
    with seguridad.con_contexto(None, [campana_id]), transaction.atomic():
        return correr_reglas(campana_id, repo=RepositorioMotorOrm(), hoy=HOY, familias=(GIRA,))


def _vigentes(campana_id: int) -> dict[str, tuple[Hallazgo, list[tuple[str, str]]]]:
    with seguridad.con_contexto(None, [campana_id]):
        return {
            h.clave_regla: (
                h,
                sorted(
                    HallazgoEvidencia.objects.filter(hallazgo=h).values_list("tipo_evidencia_id", "clave")
                ),
            )
            for h in Hallazgo.objects.filter(origen_id="regla", caducado_en__isnull=True)
            if h.clave_regla
        }


def test_prioritario_sin_atencion_con_su_evidencia(gira: tuple[Any, Any]) -> None:
    campana, _ = gira
    r = _correr(campana.pk)
    assert r is not None
    p = periodo_de(HOY, configuracion.vigentes(campana.pk).parametros.ventana_atencion_dias)
    en_ventana = {f"d-{i}" for i, f in FECHAS.items() if p.inicio <= date.fromisoformat(f) <= p.fin}
    visitados = {
        e["municipio_clave"]
        for e in EVENTOS
        if e["fecha"]
        and p.inicio <= date.fromisoformat(e["fecha"]) <= p.fin
        and (e["actor_id"] == "actor_a" or "Actor A" in e["con_quien"].split(";"))
    }
    mencionados = {
        c: [a for a in AFIRMACIONES if a["actor"] == "actor_a" and c in a["municipios_clave"].split(";")
            and a["doc_id"] in en_ventana]
        for c in INDICES
    }  # fmt: skip
    sin_visita = sorted((c for c in INDICES if c not in visitados), key=lambda c: (-int(INDICES[c]), c))
    vigentes = _vigentes(campana.pk)
    claves = {k for k in vigentes if k.startswith("prioritario_sin_atencion:")}
    clases = {c: "solo_de_palabra" if mencionados[c] else "ignorado" for c in sin_visita}
    assert claves == {f"prioritario_sin_atencion:{c}:{clases[c]}" for c in sin_visita}
    for c in sin_visita:
        h, evidencia = vigentes[f"prioritario_sin_atencion:{c}:{clases[c]}"]
        lugar = sorted(INDICES, key=lambda x: (-int(INDICES[x]), x)).index(c) + 1
        assert f"prioritario n.º {lugar} de la campaña y Actor A no tiene visitas" in h.oracion
        assert numeros_sin_sustento(h.oracion, h.valores or {}) == []
        ultima = max(
            (e for e in EVENTOS if e["municipio_clave"] == c and e["actor_id"] == "actor_a"),
            key=lambda e: e["fecha"],
            default=None,
        )
        esperada = [("afirmacion", a["afirmacion_id"]) for a in mencionados[c]]
        if ultima is not None:
            esperada.append(("evento", ultima["evento_id"]))
            assert ultima["fecha"] in h.oracion
            assert ("fecha de la nota" in h.oracion) == (ultima["fecha_es_publicacion"] == "si")
        assert evidencia == sorted(esperada)
        assert h.estado_id == "borrador" and h.tipo_id == "prioritario_sin_atencion"
        assert "el déficit de atención aporta 7.5 de ellos" in (h.base_calculo or "")  # 0.5 × peso 15
    # Repetir no duplica.
    otra = _correr(campana.pk)
    assert otra is not None and otra.creados == 0


def test_coincidencia_de_demanda_con_las_senales_independientes(gira: tuple[Any, Any]) -> None:
    campana, _ = gira
    _correr(campana.pk)
    vigentes = _vigentes(campana.pk)
    municipales = {c: v for c, v in CIFRAS.items() if len(c) == 5}
    peor = max(municipales.values(), key=float)
    adversos = {c for c, v in municipales.items() if v == peor}  # 1 de 3 municipios, con empates
    minimo = configuracion.vigentes(campana.pk).parametros.minimo_documentos_dolor
    independientes = {
        c: {d for d, m in SENALES if m == c and d not in PROPIOS} for c in {m for _, m in SENALES}
    }
    esperados = {c for c in adversos if len(independientes.get(c, set())) >= minimo}
    assert {k for k in vigentes if k.startswith("coincidencia_demanda:")} == {
        f"coincidencia_demanda:agua:{INDICADOR}:{c}" for c in esperados
    }
    for c in esperados:
        h, evidencia = vigentes[f"coincidencia_demanda:agua:{INDICADOR}:{c}"]
        assert f"coinciden {len(independientes[c])} documentos" in h.oracion and "no una causa" in h.oracion
        assert numeros_sin_sustento(h.oracion, h.valores or {}) == []
        assert [t for t, _ in evidencia].count("demanda_ciudadana") == len(independientes[c])
        assert [t for t, _ in evidencia].count("indicador_valor") == 1


def test_el_evento_de_prioridad_corre_la_familia_de_gira(gira: tuple[Any, Any]) -> None:
    campana, _ = gira
    with transaction.atomic():
        tareas.al_actualizar_prioridad(
            EventoDominio("territorial.prioridad_actualizada", {"campana_id": campana.pk}, "p:1")
        )
    assert any(k.startswith("prioritario_sin_atencion:") for k in _vigentes(campana.pk))


def test_sin_base_suficiente_no_hay_prioritarios(gira: tuple[Any, Any]) -> None:
    campana, usuario = gira
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        configuracion.cambiar_parametros(
            campana.pk, {"minimo_documentos_cobertura": 500}, usuario_id=usuario.pk
        )
        actualizar_cobertura(campana.pk, repo=RepoConMunicipios(), hoy=HOY)
    _correr(campana.pk)
    assert not any(k.startswith("prioritario_sin_atencion:") for k in _vigentes(campana.pk))
