"""Transversal (PostGIS real): revisión de hallazgos y notas por la API (E5, sesión 2; R7, RT-05, ADR-031).

Datos sintéticos (los de `datos_sinteticos`, sin personas ni cifras reales). Cubre:

- la bandeja lista por estado y vigencia, con la regla que produjo cada hallazgo y su evidencia;
- revisar, descartar, corregir y reemplazar por la API, con bitácora y rastro;
- una corrección no la pisa la siguiente corrida que dice lo mismo; un reemplazo no hace renacer al anterior;
- nada pasa a revisado sin evidencia, ni por la API;
- notas privadas: alta, cambio y baja ligadas a un territorio;
- RT-05: otra campaña no ve ni toca los hallazgos ni las notas.
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from django.db import transaction
from django.test import Client
from django.utils import timezone

from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo, HallazgoEvidencia, Nota
from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.aplicacion.motor import DATOS, correr_reglas
from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.territorial.adaptadores.orm.campana import IndicadorNecesidad
from veta.territorial.adaptadores.orm.indicadores import Indicador
from veta.territorial.tests.integracion.datos_sinteticos import INDICADORES, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)


def _en(campana_id: int) -> Any:
    return contexto_seguridad(None, [campana_id])


def _correr(campana_id: int) -> None:
    with _en(campana_id), transaction.atomic():
        correr_reglas(campana_id, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DATOS,))


def _activar(cliente: Client, campana_id: int) -> None:
    sesion = cliente.session
    sesion[CLAVE_SESION_CAMPANA] = campana_id
    sesion.save()


@pytest.fixture
def bandeja(
    cliente_verificado: Client, operador: tuple[Any, Any], crear_campana: Callable[..., Any]
) -> tuple[Client, Any, Any]:
    sembrar_lectura()
    a, b = crear_campana("Campaña A"), crear_campana("Campaña B", anio=2030)
    for campana in (a, b):
        with _en(campana.pk):
            Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
            for clave in INDICADORES:
                IndicadorNecesidad.objects.create(
                    campana=campana, indicador=Indicador.objects.get(clave=clave)
                )
    _correr(a.pk)
    _activar(cliente_verificado, a.pk)
    return cliente_verificado, a, b


def _lista(cliente: Client, **filtros: str) -> dict[str, Any]:
    respuesta = cliente.get("/api/hallazgos", filtros)
    assert respuesta.status_code == 200, respuesta.content
    return respuesta.json()  # type: ignore[no-any-return]


def _vigentes_de_regla(campana_id: int) -> dict[str, Hallazgo]:
    with _en(campana_id):
        return {
            str(h.clave_regla): h
            for h in Hallazgo.objects.filter(caducado_en__isnull=True, clave_regla__isnull=False)
        }


def test_la_bandeja_lista_por_estado_con_la_regla_y_abre_el_detalle(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    vigentes = _vigentes_de_regla(a.pk)
    salida = _lista(cliente, estado="borrador")
    assert salida["conteos"] == {"borrador": len(vigentes), "revisado": 0, "descartado": 0, "caducados": 0}
    assert {h["hallazgo_id"] for h in salida["hallazgos"]} == {h.hallazgo_id for h in vigentes.values()}
    assert {h["regla"] for h in salida["hallazgos"]} == {"extremo_estatal"}
    uno = next(iter(vigentes.values()))
    detalle = cliente.get(f"/api/hallazgos/{uno.hallazgo_id}").json()
    with _en(a.pk):
        citadas = set(
            HallazgoEvidencia.objects.filter(hallazgo=uno).values_list("tipo_evidencia_id", "clave")
        )
        municipios = set(uno.municipios.values_list("cvegeo", flat=True))
    assert {(e["tipo"], e["clave"]) for e in detalle["evidencia"]} == citadas
    assert set(detalle["municipios"]) == municipios
    assert (detalle["base_calculo"], detalle["exportable"], detalle["rastro"]) == (
        uno.base_calculo,
        False,
        [],
    )
    assert cliente.get("/api/hallazgos/r-99999").status_code == 404


def test_revisar_descartar_y_la_bitacora(bandeja: tuple[Client, Any, Any], operador: tuple[Any, Any]) -> None:
    cliente, a, _ = bandeja
    uno, otro = sorted(_vigentes_de_regla(a.pk).values(), key=lambda h: h.hallazgo_id)[:2]
    revisado = cliente.post(f"/api/hallazgos/{uno.hallazgo_id}/revisar")
    assert revisado.status_code == 200 and revisado.json()["estado"] == "revisado"
    assert revisado.json()["exportable"] is True
    assert cliente.post(f"/api/hallazgos/{otro.hallazgo_id}/descartar").json()["estado"] == "descartado"
    with _en(a.pk):
        uno.refresh_from_db()
    assert uno.revisado_por == operador[0].pk and uno.revisado_en is not None
    assert _lista(cliente, estado="revisado")["conteos"]["descartado"] == 1
    with _en(a.pk):  # la bitácora de una campaña también es privada (RT-05)
        acciones = [
            (e.detalle or {}).get("accion")
            for e in BitacoraOrm.objects.filter(accion_id="revision", objeto_tipo="campana.hallazgo")
        ]
    assert sorted(str(a) for a in acciones) == ["descartar", "revisar"]


def test_corregir_deja_rastro_y_la_regla_no_lo_pisa(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    clave, original = sorted(_vigentes_de_regla(a.pk).items(), key=lambda kv: kv[0])[0]
    valores = original.valores or {}
    numero = next(v for k, v in valores.items() if k.endswith(".valor"))
    oracion = f"Redacción del operador con la cifra {numero} de la evidencia."
    malo = cliente.post(
        f"/api/hallazgos/{original.hallazgo_id}/corregir",
        {"oracion": "Con 123456"},
        content_type="application/json",
    )
    assert malo.status_code == 422
    r = cliente.post(
        f"/api/hallazgos/{original.hallazgo_id}/corregir",
        {"oracion": oracion},
        content_type="application/json",
    )
    assert r.status_code == 200, r.content
    nuevo = r.json()
    assert (nuevo["oracion"], nuevo["estado"], nuevo["origen"], nuevo["regla"]) == (
        oracion,
        "revisado",
        "persona",
        "extremo_estatal",
    )
    assert nuevo["hallazgo_id"].startswith("p-") and nuevo["rastro"][0]["hallazgo_id"] == original.hallazgo_id
    # UI-10 muestra la fecha de cada paso del rastro.
    assert nuevo["rastro"][0]["fecha"] == original.fecha.isoformat()
    with _en(a.pk):
        original.refresh_from_db()
        assert original.motivo_caducidad == "reemplazado"
        assert HallazgoEvidencia.objects.filter(hallazgo__hallazgo_id=nuevo["hallazgo_id"]).count() == (
            HallazgoEvidencia.objects.filter(hallazgo=original).count()
        )
    _correr(a.pk)
    assert _vigentes_de_regla(a.pk)[clave].hallazgo_id == nuevo["hallazgo_id"]
    # Lo caducado queda como rastro: no se vuelve a corregir.
    otra = cliente.post(
        f"/api/hallazgos/{original.hallazgo_id}/corregir",
        {"oracion": "Otra"},
        content_type="application/json",
    )
    assert otra.status_code == 409


def test_reemplazar_por_uno_del_paquete_no_hace_renacer_al_de_regla(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    clave, de_regla = sorted(_vigentes_de_regla(a.pk).items(), key=lambda kv: kv[0])[0]
    with _en(a.pk):
        del_paquete = Hallazgo.objects.create(
            campana=a,
            hallazgo_id="h-0001",
            fecha=timezone.localdate(),
            oracion="Lo mismo, dicho por el prototipo.",
            tipo_id="contraste",
            confianza_id="media",
            caducidad=timezone.localdate() + timedelta(days=30),
            origen_id="importado",
        )
        evidencia = HallazgoEvidencia.objects.filter(hallazgo=de_regla).first()
        assert evidencia is not None
        HallazgoEvidencia.objects.create(
            campana=a,
            hallazgo=del_paquete,
            tipo_evidencia_id=evidencia.tipo_evidencia_id,
            referencia_id=evidencia.referencia_id,
            clave=evidencia.clave,
        )
    r = cliente.post(
        f"/api/hallazgos/{de_regla.hallazgo_id}/reemplazar",
        {"por": "h-0001"},
        content_type="application/json",
    )
    assert r.status_code == 200, r.content
    assert (
        r.json()["hallazgo_id"] == "h-0001" and r.json()["rastro"][0]["hallazgo_id"] == de_regla.hallazgo_id
    )
    _correr(a.pk)
    assert _vigentes_de_regla(a.pk)[clave].hallazgo_id == "h-0001"


def test_sin_evidencia_no_pasa_a_revisado_por_la_api(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    with _en(a.pk):
        Hallazgo.objects.create(
            campana=a,
            hallazgo_id="p-00099",
            fecha=timezone.localdate(),
            oracion="Idea sin respaldo",
            tipo_id="riesgo",
            confianza_id="baja",
            caducidad=timezone.localdate() + timedelta(days=5),
            origen_id="persona",
        )
    assert cliente.post("/api/hallazgos/p-00099/revisar").status_code == 422
    with _en(a.pk):
        assert Hallazgo.objects.get(hallazgo_id="p-00099").estado_id == "borrador"


def test_notas_privadas_ligadas_a_un_territorio(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, _ = bandeja
    r = cliente.post(
        "/api/notas",
        {"texto": "Revisar con el equipo", "ligada_tipo": "territorio", "ligada_clave": "32001"},
        content_type="application/json",
    )
    assert r.status_code == 201, r.content
    nota = r.json()
    assert (nota["ligada_tipo"], nota["ligada_clave"]) == ("territorio", "32001")
    malo = cliente.post(
        "/api/notas",
        {"texto": "x", "ligada_tipo": "territorio", "ligada_clave": "99999"},
        content_type="application/json",
    )
    assert malo.status_code == 404
    editada = cliente.put(f"/api/notas/{nota['id']}", {"texto": "Visto"}, content_type="application/json")
    assert editada.status_code == 200 and editada.json()["texto"] == "Visto"
    assert [
        n["id"]
        for n in cliente.get("/api/notas", {"ligada_tipo": "territorio", "ligada_clave": "32001"}).json()
    ] == [nota["id"]]
    assert cliente.delete(f"/api/notas/{nota['id']}").status_code == 204
    with _en(a.pk):
        assert not Nota.objects.exists()


def test_rt05_otra_campana_no_ve_ni_toca_hallazgos_ni_notas(bandeja: tuple[Client, Any, Any]) -> None:
    cliente, a, b = bandeja
    uno = next(iter(_vigentes_de_regla(a.pk).values()))
    nota = cliente.post("/api/notas", {"texto": "De A"}, content_type="application/json").json()
    _activar(cliente, b.pk)
    assert _lista(cliente)["hallazgos"] == []
    assert cliente.get(f"/api/hallazgos/{uno.hallazgo_id}").status_code == 404
    assert cliente.post(f"/api/hallazgos/{uno.hallazgo_id}/revisar").status_code == 404
    assert cliente.get("/api/notas").json() == []
    assert (
        cliente.put(f"/api/notas/{nota['id']}", {"texto": "x"}, content_type="application/json").status_code
        == 404
    )
    assert cliente.delete(f"/api/notas/{nota['id']}").status_code == 404
    with _en(a.pk):
        uno.refresh_from_db()
        assert uno.estado_id == "borrador" and Nota.objects.get(pk=nota["id"]).texto == "De A"


def test_sin_campana_activa_no_hay_bandeja(cliente_verificado: Client) -> None:
    assert cliente_verificado.get("/api/hallazgos").status_code == 403
    assert cliente_verificado.get("/api/notas").status_code == 403
