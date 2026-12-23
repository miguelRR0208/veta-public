"""E8, sesión 5: trayectoria capturada a mano (IC-06), pistas y consistencia marcada desde el panel."""

from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.discurso import Afirmacion, Trayectoria, TrayectoriaAfirmacion
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo
from veta.ingesta.adaptadores.orm.bronce import Conjunto
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.aplicacion import seguridad

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def listo(
    catalogos: None, settings: Any, tmp_path: Path, operador: tuple[Any, Any], crear_campana: Any
) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    conjunto = Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")
    base._importar(conjunto, settings)
    return crear_campana("Campaña A", miembros=(operador[0],))


def _hallazgos(campana: Any) -> list[Hallazgo]:
    while despachar_outbox().entregados:  # el borrador nace con el evento de entorno
        pass
    with seguridad.con_contexto(None, [campana.pk]):
        return list(Hallazgo.objects.filter(campana=campana).prefetch_related("evidencia"))


def _registrar(cliente: Any, **datos: str) -> Any:
    return cliente.post(
        reverse("admin:entorno_trayectoria_registrar"),
        {
            "actor": "actor_a",
            "fecha": "2024-09-15",
            "tipo": "cargo",
            "descripcion": "Presidente municipal",
            **datos,
        },
    )


def test_registrar_con_fuente_entra_verificado_y_con_su_version(listo: Any, cliente_verificado: Any) -> None:
    r = _registrar(cliente_verificado, fuente_oficial_url="https://periodico.oficial/acta.pdf")
    assert r.status_code == 302, r.content[:400]
    t = Trayectoria.objects.select_related("primera_version__conjunto").get(registro_id="m-actor_a-0001")
    assert (t.estado_verificacion_id, t.primera_version.conjunto.nombre) == (
        "verificado",
        "Captura de trayectoria",
    )


def test_una_pista_entra_ligada_por_verificar_y_se_completa_con_su_fuente(
    listo: Any, cliente_verificado: Any
) -> None:
    sin_origen = _registrar(cliente_verificado)
    assert sin_origen.status_code == 200 and "pista" in sin_origen.content.decode()
    assert _registrar(cliente_verificado, pista_de="lote_001-001").status_code == 302
    t = Trayectoria.objects.get(registro_id="m-actor_a-0001")
    assert (t.estado_verificacion_id, t.fuente_oficial_url) == ("por_verificar_fuente", None)
    liga = TrayectoriaAfirmacion.objects.get(trayectoria=t)
    assert (liga.afirmacion.afirmacion_id, liga.relacion_id) == ("lote_001-001", "relacionada")
    ruta = reverse("admin:entorno_trayectoria_fuente", args=["m-actor_a-0001"])
    assert cliente_verificado.post(ruta, {"fuente_oficial_url": "https://cabildo.mx/acta"}).status_code == 302
    t.refresh_from_db()
    assert (t.estado_verificacion_id, t.fuente_oficial_url) == ("verificado", "https://cabildo.mx/acta")
    otra_vez = cliente_verificado.post(ruta, {"fuente_oficial_url": "https://cabildo.mx/otra"})
    assert "ya tiene su fuente" in otra_vez.content.decode()
    del_paquete = reverse("admin:entorno_trayectoria_fuente", args=[base.REGISTRO["registro_id"]])
    assert (
        "no se capturó en VETA"
        in cliente_verificado.post(del_paquete, {"fuente_oficial_url": "https://x.mx"}).content.decode()
    )


def test_posturas_que_se_contradicen_crean_un_borrador_que_el_motor_no_caduca(
    listo: Any, cliente_verificado: Any
) -> None:
    pks = list(
        Afirmacion.objects.filter(afirmacion_id__in=["lote_001-001", "lote_001-002"]).values_list(
            "pk", flat=True
        )
    )
    ruta = reverse("admin:entorno_afirmacion_changelist")
    datos = {"action": "posturas_que_se_contradicen", "_selected_action": [str(p) for p in pks]}
    assert cliente_verificado.post(ruta, datos).status_code == 302
    [h] = _hallazgos(listo)
    assert (h.hallazgo_id, h.estado_id, h.origen_id, h.tipo_id, h.clave_regla) == (
        "p-00001", "borrador", "persona", "inconsistencia", None,
    )  # fmt: skip
    assert {e.clave for e in h.evidencia.all()} == {"lote_001-001", "lote_001-002"}
    cliente_verificado.post(ruta, datos)  # marcar otra vez no duplica
    assert len(_hallazgos(listo)) == 1
    from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
    from veta.hallazgos.aplicacion.motor import DISCURSO, correr_reglas

    with seguridad.con_contexto(None, [listo.pk]):
        correr_reglas(listo.pk, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DISCURSO,))
    [despues] = [x for x in _hallazgos(listo) if x.hallazgo_id == "p-00001"]
    assert despues.caducado_en is None
    una = {"action": "posturas_que_se_contradicen", "_selected_action": [str(pks[0])]}
    cliente_verificado.post(ruta, una)
    assert len(_hallazgos(listo)) == 1  # con una sola no se marca nada


def test_contrastar_con_el_registro_liga_y_crea_el_borrador(listo: Any, cliente_verificado: Any) -> None:
    ruta = reverse("admin:entorno_afirmacion_contrastar", args=["lote_001-001"])
    pagina = cliente_verificado.get(ruta)
    assert pagina.status_code == 200 and base.REGISTRO["registro_id"] in pagina.content.decode()
    assert cliente_verificado.post(ruta, {}).status_code == 200  # sin registros elegidos: error, nada se crea
    assert _hallazgos(listo) == []
    assert cliente_verificado.post(ruta, {"registro": [base.REGISTRO["registro_id"]]}).status_code == 302
    liga = TrayectoriaAfirmacion.objects.get(
        trayectoria__registro_id=base.REGISTRO["registro_id"], afirmacion__afirmacion_id="lote_001-001"
    )
    assert liga.relacion_id == "contradice"
    [h] = _hallazgos(listo)
    assert sorted((e.tipo_evidencia_id, e.clave) for e in h.evidencia.all()) == [
        ("afirmacion", "lote_001-001"), ("trayectoria", base.REGISTRO["registro_id"]),
    ]  # fmt: skip
    assert "El operador lo marcó como contradicción con el registro." in h.oracion


def test_la_semilla_del_sitl_trae_a_los_rivales_que_fueron_diputados() -> None:
    """Plantilla ficticia del repositorio (cierre de E8): la real, con los ids del SITL, es privada."""
    registros = semillas.registros_legislativos()
    assert {(r.actor, r.legislatura, r.dipt) for r in registros.values()} >= {
        ("lalo", "LXII", 401), ("renteria", "LXIII", 402), ("villegas", "LXV", 403),
    }  # fmt: skip
    assert registros["renteria-lxiii"].ficha() == "https://sitllxiii.diputados.gob.mx/curricula.php?dipt=402"
