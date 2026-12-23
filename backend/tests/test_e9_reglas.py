"""Integración (PostGIS real): reglas de hallazgos de la conversación y bandeja de posibles contrastes (E9,
sesión 3).

Datos sintéticos (actores y medios ficticios del paquete de `test_importacion_discurso`); lo esperado se
calcula con entorno o desde los datos de la prueba, nunca a mano. Con el paquete real (si está montado), las
etiquetas de la matriz de temas de entorno y los hallazgos de tema del motor coinciden.
"""

import hashlib
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import DatabaseError, transaction
from django.urls import reverse

from veta.entorno.aplicacion import conversacion
from veta.entorno.tests.integracion import test_conversacion_api as api
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.entorno.tests.integracion.test_conversacion_lector import conjunto as conjunto
from veta.hallazgos.adaptadores.orm.hallazgo import ContrasteRevision, Hallazgo, HallazgoEvidencia
from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.aplicacion import contrastes
from veta.hallazgos.aplicacion.motor import AVISO_ALERTAS, DISCURSO, correr_reglas
from veta.hallazgos.dominio.hallazgo import SIN_SUSTENTO, numeros_sin_sustento
from veta.plataforma.adaptadores.orm.campana import CampanaActor
from veta.plataforma.adaptadores.orm.operacion import AvisoOrm
from veta.plataforma.aplicacion import configuracion, seguridad

pytestmark = pytest.mark.django_db(transaction=True)

HOY = date(2026, 10, 27)  # martes: la última semana cerrada va del 19 al 25 de octubre
Actor = apps.get_model("plataforma", "Actor")
PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")

FECHAS = {1: "2026-10-06", 2: "2026-10-20", 3: "2026-10-21", 4: "2026-10-22"}
AFIRMACIONES = [
    base._af(1, "d-1", actor="actor_b", tipo="ataque", blanco="gobierno_estatal"),
    base._af(2, "d-2", actor="actor_b", tipo="ataque", blanco="gobierno_estatal"),
    base._af(3, "d-3", actor="actor_b", tipo="diagnostico"),
    base._af(4, "d-4", actor="actor_b", tipo="propuesta", tema="campo", concrecion="idea_general"),
    base._af(5, "d-4", tipo="propuesta", tema="campo", concrecion="compromiso_cifra_fecha"),
]


def _importar(conjunto: Any, settings: Any) -> None:
    miembros = base._miembros(
        documentos=[base._doc(i, fecha=f) for i, f in FECHAS.items()],
        afirmaciones=AFIRMACIONES,
        propuestas=[],
        cifras_citadas=[],
        textos={f"d-{i}": f"[titular] Titular {i}\n[§1] Texto del documento {i}.\n" for i in FECHAS},
    )
    v = base._version(conjunto, settings, miembros)
    assert base.importar_ok(v).estado == "completa"


def _campana(crear_campana: Any, usuario: Any, nombre: str = "Campaña E9", anio: int = 2027) -> Any:
    a, b = (Actor.objects.get(clave=k) for k in ("actor_a", "actor_b"))
    campana = crear_campana(nombre, anio=anio, miembros=(usuario,), candidato_actor_id=a.pk)
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        CampanaActor.objects.create(campana=campana, actor=b, rol_id="rival")
    return campana


@pytest.fixture
def e9(conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any) -> tuple[Any, Any]:
    _importar(conjunto, settings)
    usuario = crear_usuario("operador-e9")
    return _campana(crear_campana, usuario), usuario


def _correr(campana: Any, usuario: Any, hoy: date = HOY) -> Any:
    with seguridad.con_contexto(usuario.pk, [campana.pk]), transaction.atomic():
        return correr_reglas(campana.pk, repo=RepositorioMotorOrm(), hoy=hoy, familias=(DISCURSO,))


def _vigentes(campana: Any, usuario: Any) -> dict[str, Hallazgo]:
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        return {
            h.clave_regla: h
            for h in Hallazgo.objects.filter(campana_id=campana.pk, caducado_en__isnull=True)
            if h.clave_regla
        }


def test_las_reglas_de_la_conversacion_con_su_evidencia_y_su_aviso(e9: tuple[Any, Any]) -> None:
    campana, usuario = e9
    _correr(campana, usuario)
    hallazgos = _vigentes(campana, usuario)
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        ctx = conversacion.contexto(campana.pk)
        leidas = conversacion.alertas(ctx, hoy=HOY)
        avisos = list(AvisoOrm.objects.filter(campana_id=campana.pk, tipo_id=AVISO_ALERTAS))
        evidencia = {
            h.clave_regla: set(HallazgoEvidencia.objects.filter(hallazgo=h).values_list("clave", flat=True))
            for h in hallazgos.values()
        }
    # Alertas: las de entorno para la semana cerrada, de los contendientes y de los temas.
    esperadas = {
        f"alerta:{leidas.semana.isoformat()}:{x.alcance}:{x.dimension}:{x.sujeto}"
        + (f":{x.cvegeo}" if x.cvegeo else "")
        for x in leidas.alertas
        if x.dimension == "tema" or x.sujeto in ctx.contendientes
    }
    assert esperadas and {k for k in hallazgos if k.startswith("alerta:")} == esperadas
    for x in leidas.alertas:
        clave = f"alerta:{leidas.semana.isoformat()}:{x.alcance}:{x.dimension}:{x.sujeto}" + (
            f":{x.cvegeo}" if x.cvegeo else ""
        )
        if clave in hallazgos:
            assert evidencia[clave] == set(x.claves) and str(x.conteo) in hallazgos[clave].oracion
    assert len(avisos) == 1 and leidas.semana.isoformat() in avisos[0].mensaje
    # Ataque nuevo: el primero del par; los datos de quien ataca empiezan ese mismo día (confianza baja).
    b = Actor.objects.get(clave="actor_b")
    ataques = sorted(
        (FECHAS[int(f["doc_id"][2:])], f["afirmacion_id"]) for f in AFIRMACIONES if f["tipo"] == "ataque"
    )
    [ataque] = [k for k in hallazgos if k.startswith("ataque_nuevo:")]
    assert ataque == f"ataque_nuevo:{b.pk}:gobierno_estatal:{ataques[0][0]}"
    assert hallazgos[ataque].tipo_id == "ataque_nuevo" and hallazgos[ataque].confianza_id == "baja"
    assert evidencia[ataque] == {ataques[0][1]}
    # Contraste de concreción y tema disputado con afirmaciones por consolidar.
    campo = {f["afirmacion_id"] for f in AFIRMACIONES if f["tema"] == "campo"}
    contraste = hallazgos[f"contraste_concrecion:campo:{b.pk}"]
    assert contraste.tipo_id == "contraste" and evidencia[contraste.clave_regla] == campo
    assert "por consolidar" in (hallazgos["tema_disputado:campo"].base_calculo or "")
    for h in hallazgos.values():
        assert h.estado_id == "borrador" and h.origen_id == "regla"
        assert numeros_sin_sustento(h.oracion, h.valores or {}) == []
    # Repetir no duplica ni vuelve a avisar.
    r = _correr(campana, usuario)
    assert r is not None and r.creados == 0
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        assert AvisoOrm.objects.filter(campana_id=campana.pk, tipo_id=AVISO_ALERTAS).count() == 1


def test_un_tema_excluido_deja_de_ser_vacio_y_las_alertas_viejas_siguen(e9: tuple[Any, Any]) -> None:
    campana, usuario = e9
    _correr(campana, usuario)
    antes = _vigentes(campana, usuario)
    assert "tema_vacio:agua" in antes
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        configuracion.cambiar_parametros(
            campana.pk, {"temas_excluidos_vacio": ["agua"]}, usuario_id=usuario.pk
        )
    _correr(campana, usuario, hoy=HOY + timedelta(weeks=1))  # otra semana cerrada, sin alertas
    despues = _vigentes(campana, usuario)
    assert "tema_vacio:agua" not in despues
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        assert Hallazgo.objects.get(pk=antes["tema_vacio:agua"].pk).motivo_caducidad == SIN_SUSTENTO
    viejas = {k for k in antes if k.startswith("alerta:")}
    assert viejas and viejas <= set(despues)  # las de la semana anterior no caducan «sin sustento»


def test_la_bandeja_de_contrastes_confirma_y_no_repite(e9: tuple[Any, Any]) -> None:
    campana, usuario = e9
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        [p] = contrastes.pendientes(campana.pk)
        campo = {f["afirmacion_id"] for f in AFIRMACIONES if f["tema"] == "campo"}
        assert {x.clave for x in p.posible.lados} == campo and p.sugerencia is None
        args = (campana.pk, p.posible.tema_id, p.posible.rival_id, p.posible.huella)
        with pytest.raises(contrastes.ContrasteInvalido):
            contrastes.confirmar(*args, "Uno promete 40 presas.", usuario_id=usuario.pk, hoy=HOY)
        hallazgo_id = contrastes.confirmar(
            *args, "Uno se compromete con cifra y fecha; el otro no.", usuario_id=usuario.pk, hoy=HOY
        )
        h = Hallazgo.objects.get(campana_id=campana.pk, hallazgo_id=hallazgo_id)
        assert (h.tipo_id, h.estado_id, h.origen_id, h.clave_regla) == (
            "contraste",
            "borrador",
            "persona",
            None,
        )
        assert set(HallazgoEvidencia.objects.filter(hallazgo=h).values_list("clave", flat=True)) == campo
        assert contrastes.pendientes(campana.pk) == []
        with pytest.raises(contrastes.NoPendiente):
            contrastes.descartar(*args, usuario_id=usuario.pk)


def test_las_decisiones_son_privadas_de_cada_campana(
    e9: tuple[Any, Any], crear_campana: Any, crear_usuario: Any
) -> None:
    campana, usuario = e9
    otro = crear_usuario("operador-otro")
    ajena = _campana(crear_campana, otro, "Campaña ajena", anio=2030)
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        [p] = contrastes.pendientes(campana.pk)
        contrastes.descartar(
            campana.pk, p.posible.tema_id, p.posible.rival_id, p.posible.huella, usuario_id=usuario.pk
        )
        assert contrastes.pendientes(campana.pk) == []
    with seguridad.con_contexto(otro.pk, [ajena.pk]):
        assert ContrasteRevision.objects.count() == 0  # RT-05: no ve la decisión de la otra campaña
        assert len(contrastes.pendientes(ajena.pk)) == 1
        with pytest.raises(DatabaseError), transaction.atomic():
            ContrasteRevision.objects.create(
                campana_id=campana.pk, tema_id=p.posible.tema_id, candidato_id=p.posible.candidato_id,
                rival_id=p.posible.rival_id, huella="x", decision="descartado",
            )  # fmt: skip


def test_la_pagina_del_panel_muestra_y_descarta(
    conjunto: Any, settings: Any, cliente_verificado: Any, operador: tuple[Any, Any], crear_campana: Any
) -> None:
    _importar(conjunto, settings)
    campana = _campana(crear_campana, operador[0], "Campaña del panel")
    sesion = cliente_verificado.session
    sesion[api.CLAVE_SESION_CAMPANA] = campana.pk
    sesion.save()
    url = reverse("admin:hallazgos_contrasterevision_changelist")
    r = cliente_verificado.get(url)
    assert r.status_code == 200 and "Confirmar contraste" in r.content.decode()
    [p] = r.context["pendientes"]
    r = cliente_verificado.post(
        reverse("admin:hallazgos_contrasterevision_decidir"),
        {
            "tema": p.posible.tema_id,
            "rival": p.posible.rival_id,
            "huella": p.posible.huella,
            "accion": "descartar",
        },
    )
    assert r.status_code == 302
    with seguridad.con_contexto(operador[0].pk, [campana.pk]):
        assert ContrasteRevision.objects.filter(decision="descartado").count() == 1
    assert cliente_verificado.get(url).context["pendientes"] == []


@pytest.mark.skipif(not PAQUETE or not Path(PAQUETE).is_file(), reason="sin VETA_PAQUETE_DISCURSO")
def test_con_el_paquete_real_los_temas_del_motor_coinciden_con_la_matriz(
    conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any
) -> None:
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
    # Sin nombres en la prueba: el candidato es el contendiente con más afirmaciones; los demás, rivales.
    Afirmacion = apps.get_model("entorno", "Afirmacion")
    cuentas: dict[int, int] = {}
    for actor_id in Afirmacion.objects.filter(vigente=True, actor__tipo_id="contendiente").values_list(
        "actor_id", flat=True
    ):
        cuentas[actor_id] = cuentas.get(actor_id, 0) + 1
    candidato = max(cuentas, key=lambda a: cuentas[a])
    usuario = crear_usuario("operador-real")
    campana = crear_campana("Campaña real", miembros=(usuario,), candidato_actor_id=candidato)
    hoy = max(Afirmacion.objects.values_list("documento__fecha", flat=True)) + timedelta(days=1)
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        for a in cuentas:
            if a != candidato:
                CampanaActor.objects.create(campana=campana, actor_id=a, rol_id="rival")
        configuracion.cambiar_parametros(campana.pk, {"ventana_discurso_dias": 36500}, usuario_id=usuario.pk)
    _correr(campana, usuario, hoy=hoy)
    hallazgos = _vigentes(campana, usuario)
    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        ctx = conversacion.contexto(campana.pk)
        temas = conversacion.temas(ctx, conversacion.Periodo(hoy - timedelta(days=36500), hoy))
    esperadas = {f"tema_{e}:{f.tema}" for f in temas.filas for e in f.etiquetas}
    obtenidas = {
        k for k in hallazgos if k.split(":")[0] in ("tema_vacio", "tema_exclusivo", "tema_disputado")
    }
    assert esperadas and obtenidas == esperadas
