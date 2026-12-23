"""Integración (PostGIS real): visitas registradas en VETA (E11, sesión 2).

Sobre el paquete sintético de `test_e11_cobertura` (actores y medios ficticios): una visita registrada en el
panel queda con origen `persona`, en el conjunto «Captura de visitas» de F-40, en la bitácora y en
`lectura.visita`; cuenta en la cobertura; un paquete nuevo no la retira, y solo ella se puede retirar.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction
from django.urls import reverse

from tests.test_e11_cobertura import HOY, RepoConMunicipios
from tests.test_e11_cobertura import conjunto as conjunto
from tests.test_e11_cobertura import e11 as e11
from veta.gira.adaptadores.orm.cobertura import CoberturaMunicipio
from veta.gira.adaptadores.orm.eventos import Evento, EventoActor
from veta.gira.adaptadores.orm.lectura import refrescar_lectura
from veta.gira.adaptadores.orm.repositorio_visitas import RepositorioVisitasOrm
from veta.gira.adaptadores.tareas.cobertura import al_actuar_un_usuario
from veta.gira.adaptadores.tareas.lectura import al_registrar_visita
from veta.gira.aplicacion import registrar_visita as casos
from veta.gira.aplicacion.cobertura import actualizar_cobertura
from veta.gira.aplicacion.registrar_visita import VisitaInvalida, VisitaNueva
from veta.plataforma.aplicacion import seguridad
from veta.plataforma.aplicacion.eventos import suscriptores

pytestmark = pytest.mark.django_db(transaction=True)

Actor = apps.get_model("plataforma", "Actor")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
Bitacora = apps.get_model("plataforma", "BitacoraOrm")


def _visita(**cambios: Any) -> VisitaNueva:
    a, b = (Actor.objects.get(clave=k).pk for k in ("actor_a", "actor_b"))
    datos: dict[str, Any] = {
        "actor_id": a,
        "doc_id": "d-4",
        "cvegeo": "32056",
        "fecha": date(2026, 10, 4),
        "fecha_es_publicacion": False,
        "tipo": "gira",
        "localidad": "Centro",
        "acompanantes": (b,),
    }
    return VisitaNueva(**{**datos, **cambios})


def _registrar(v: VisitaNueva, usuario: int | None = None) -> str:
    return casos.registrar(RepositorioVisitasOrm(), v, usuario_id=usuario, obtenido_por="prueba", hoy=HOY,
        transaccion=transaction.atomic,
    )  # fmt: skip


def test_las_suscripciones_de_e11_estan_registradas() -> None:
    for evento in ("gira.visita_registrada", "discurso.afirmacion_aprobada", "discurso.lote_terminado"):
        assert "gira.cobertura" in [n for n, _ in suscriptores.suscriptores(evento)], evento
    nombres = [n for n, _ in suscriptores.suscriptores("gira.visita_registrada")]
    assert nombres.index("gira.refrescar_lectura") < nombres.index("gira.cobertura")


def test_una_visita_registrada_queda_con_su_linaje_y_cuenta_en_la_cobertura(e11: tuple[Any, Any]) -> None:
    campana, usuario = e11
    evento_id = _registrar(_visita(), usuario.pk)
    assert evento_id == f"v-{HOY.year}-0001"
    e = Evento.objects.select_related("primera_version__conjunto").get(evento_id=evento_id)
    assert (e.origen_registro_id, e.capturado_por, e.vigente, e.localidad) == (
        "persona",
        usuario.pk,
        True,
        "Centro",
    )
    assert e.primera_version.conjunto.nombre == "Captura de visitas"  # type: ignore[attr-defined]
    assert list(EventoActor.objects.filter(evento=e).values_list("actor__clave", flat=True)) == ["actor_b"]
    carga = OutboxOrm.objects.get(evento="gira.visita_registrada").carga
    assert carga == {"evento_id": evento_id, "usuario_id": usuario.pk}
    assert Bitacora.objects.filter(objeto_tipo="oro.evento", objeto_id=e.pk, accion_id="alta").exists()

    al_registrar_visita(None)  # type: ignore[arg-type]
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT cvegeo, con_quien FROM lectura.visita WHERE evento_id = %s", [evento_id])
        assert cursor.fetchone() == ("32056", ["Actor B"])

    with seguridad.con_contexto(usuario.pk, [campana.pk]):
        actualizar_cobertura(campana.pk, repo=RepoConMunicipios(), hoy=HOY)
        a = Actor.objects.get(clave="actor_a").pk
        f = CoberturaMunicipio.objects.get(campana=campana, actor_id=a, cvegeo="32056")
    esperadas = Evento.objects.filter(vigente=True, cvegeo="32056", actor_id=a).count()
    assert f.visitas == esperadas == 1 and f.ultima_visita == date(2026, 10, 4)


def test_el_suscriptor_de_cobertura_no_hace_nada_sin_usuario(e11: tuple[Any, Any]) -> None:
    from veta.compartido.eventos import EventoDominio

    al_actuar_un_usuario(EventoDominio("discurso.lote_terminado", {"lote_id": "l"}, "x"))


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"doc_id": "d-99"}, "no existe"),
        ({"fecha": HOY + timedelta(days=1)}, "futura"),
        ({"fecha_es_publicacion": True, "fecha": date(2026, 10, 3)}, "fecha de publicación del documento"),
        ({"tipo": "fiesta"}, "tipo de evento"),
    ],
)
def test_lo_que_no_se_puede_registrar_se_dice(
    e11: tuple[Any, Any], cambios: dict[str, Any], mensaje: str
) -> None:
    with pytest.raises(VisitaInvalida, match=mensaje):
        _registrar(_visita(**cambios))
    assert not Evento.objects.filter(origen_registro_id="persona").exists()


def test_con_fecha_de_la_nota_vale_la_del_documento(e11: tuple[Any, Any]) -> None:
    evento_id = _registrar(_visita(fecha_es_publicacion=True))
    assert Evento.objects.get(evento_id=evento_id).fecha_es_publicacion is True


def test_un_acompanante_retirado_del_catalogo_no_se_acepta(e11: tuple[Any, Any]) -> None:
    Actor.objects.filter(clave="actor_b").update(activo=False)
    with pytest.raises(VisitaInvalida, match="catálogo"):
        _registrar(_visita())


def test_solo_se_retiran_las_visitas_de_veta(e11: tuple[Any, Any]) -> None:
    evento_id = _registrar(_visita())
    casos.retirar(RepositorioVisitasOrm(), evento_id, usuario_id=None, transaccion=transaction.atomic)
    assert Evento.objects.get(evento_id=evento_id).vigente is False
    with pytest.raises(casos.NoPermitido):
        casos.retirar(
            RepositorioVisitasOrm(), evento_id, usuario_id=None, transaccion=transaction.atomic
        )  # ya retirada
    del_paquete = Evento.objects.filter(origen_registro_id="importado").first()
    assert del_paquete is not None
    with pytest.raises(casos.NoPermitido):
        casos.retirar(
            RepositorioVisitasOrm(), del_paquete.evento_id, usuario_id=None, transaccion=transaction.atomic
        )
    del_paquete.refresh_from_db()
    assert del_paquete.vigente
    assert _registrar(_visita()) == f"v-{HOY.year}-0002"


def test_registrar_y_retirar_desde_el_panel(e11: tuple[Any, Any], cliente_verificado: Any) -> None:
    refrescar_lectura()
    url = reverse("admin:gira_evento_registrar")
    assert cliente_verificado.get(url).status_code == 200
    lista = cliente_verificado.get(reverse("admin:gira_evento_changelist")).content.decode()
    assert "Registrar visita" in lista
    v = _visita()
    formulario = {
        "actor": v.actor_id, "acompanantes": list(v.acompanantes), "localidad": "", "fecha": "2026-10-04",
        "tipo": "gira", "doc_id": "d-4",
    }  # fmt: skip
    # El municipio sale de oro.territorio; la prueba no carga el Marco Geoestadístico.
    r = cliente_verificado.post(url, {**formulario, "cvegeo": "32056"})
    assert r.status_code == 200 and not Evento.objects.filter(origen_registro_id="persona").exists()

    class ConMunicipio(RepositorioVisitasOrm):
        def municipios(self, entidades: list[str]) -> list[tuple[str, str]]:
            return [("32056", "Municipio de prueba")]

    import veta.gira.adaptadores.admin.panel as panel

    original = panel.RepositorioVisitasOrm
    panel.RepositorioVisitasOrm = ConMunicipio  # type: ignore[misc]
    try:
        r = cliente_verificado.post(url, {**formulario, "cvegeo": "32056"})
    finally:
        panel.RepositorioVisitasOrm = original  # type: ignore[misc]
    assert r.status_code == 302, r.content.decode()[-1500:]
    nueva = Evento.objects.get(origen_registro_id="persona")
    del_paquete = Evento.objects.filter(origen_registro_id="importado").first()
    assert del_paquete is not None
    cliente_verificado.post(
        reverse("admin:gira_evento_changelist"),
        {"action": "retirar", "_selected_action": [nueva.pk, del_paquete.pk]},
    )
    nueva.refresh_from_db()
    del_paquete.refresh_from_db()
    assert (nueva.vigente, del_paquete.vigente) == (False, True)
