"""Integración (PostGIS real): outbox, bitácora, avisos y tarea programada del despachador.

Criterios de E0 que cubre:
- Un caso de uso que falla a la mitad no deja su evento en el outbox.
- veta_app no puede modificar ni borrar filas de operacion.bitacora.
"""

from datetime import timedelta
from io import StringIO
from typing import Any

import psycopg
import pytest
from django.core.management import call_command
from django.db import transaction
from django_q.models import Schedule

from veta.compartido.datos_personales import MARCA
from veta.compartido.eventos import EventoDominio
from veta.plataforma.adaptadores.orm.operacion import (
    AvisoOrm,
    BitacoraOrm,
    OutboxOrm,
    RegistroUsoIA,
    TareaProgramada,
)
from veta.plataforma.adaptadores.orm.operacion_repos import (
    AvisosRepo,
    BitacoraRepo,
    OutboxRepo,
    RelojSistema,
)
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.aplicacion.eventos import RegistroSuscriptores
from veta.plataforma.dominio.bitacora import EntradaBitacora


def _evento(clave: str = "k1") -> EventoDominio:
    return EventoDominio("fuente.version_cargada", {"version_id": 1}, clave)


# --- Outbox


@pytest.mark.django_db(transaction=True)
def test_publicar_fuera_de_transaccion_falla() -> None:
    with pytest.raises(RuntimeError, match="transacción"):
        OutboxRepo().publicar(_evento())


@pytest.mark.django_db(transaction=True)
def test_caso_de_uso_que_falla_a_la_mitad_no_deja_su_evento() -> None:
    with pytest.raises(ZeroDivisionError), transaction.atomic():
        OutboxRepo().publicar(_evento())
        _ = 1 / 0
    assert OutboxOrm.objects.count() == 0


@pytest.mark.django_db
def test_publicar_dos_veces_la_misma_clave_guarda_una_fila() -> None:
    repo = OutboxRepo()
    with transaction.atomic():
        assert repo.publicar(_evento("k1")) is True
        assert repo.publicar(_evento("k1")) is False
    assert OutboxOrm.objects.count() == 1


@pytest.mark.django_db
def test_pendientes_en_orden_sin_entregados_ni_agotados_y_con_limite() -> None:
    repo = OutboxRepo()
    with transaction.atomic():
        for i in range(4):
            repo.publicar(_evento(f"k{i}"))
    ids = list(OutboxOrm.objects.order_by("id").values_list("id", flat=True))
    ahora = RelojSistema().ahora()
    repo.marcar_entregado(ids[0], ahora)
    repo.marcar_fallo(ids[1], intentos=3, error="x", proximo_intento=None)
    repo.marcar_fallo(ids[2], intentos=1, error="x", proximo_intento=ahora + timedelta(minutes=5))

    pendientes = repo.pendientes(limite=10, max_intentos=3, ahora=ahora)
    assert [p.id for p in pendientes] == ids[3:]
    assert pendientes[0].evento == _evento("k3")
    despues = repo.pendientes(limite=10, max_intentos=3, ahora=ahora + timedelta(minutes=5))
    assert [p.id for p in despues] == ids[2:]
    assert [p.id for p in repo.pendientes(limite=1, max_intentos=3, ahora=ahora)] == ids[3:4]


@pytest.mark.django_db
def test_marcar_fallo_guarda_intentos_y_error() -> None:
    repo = OutboxRepo()
    with transaction.atomic():
        repo.publicar(_evento())
    fila = OutboxOrm.objects.get()
    proximo = RelojSistema().ahora() + timedelta(minutes=2)
    repo.marcar_fallo(fila.id, intentos=2, error="RuntimeError: x", proximo_intento=proximo)
    fila.refresh_from_db()
    assert (fila.intentos, fila.error, fila.entregado_en) == (2, "RuntimeError: x", None)
    assert fila.proximo_intento == proximo


@pytest.mark.django_db(transaction=True)
def test_tarea_del_despachador_entrega_con_la_base_real(catalogos: None) -> None:
    recibidos: list[str] = []
    registro = RegistroSuscriptores()
    registro.registrar("fuente.version_cargada", "prueba", lambda e: recibidos.append(e.clave_idempotencia))
    with transaction.atomic():
        OutboxRepo().publicar(_evento("k9"))

    resumen = despachar_outbox(registro=registro)

    assert resumen.entregados == 1
    assert recibidos == ["k9"]
    assert OutboxOrm.objects.get().entregado_en is not None


@pytest.mark.django_db(transaction=True)
def test_evento_agotado_deja_aviso_de_tarea_fallida(catalogos: None) -> None:
    def falla(e: EventoDominio) -> None:
        raise RuntimeError("caído")

    registro = RegistroSuscriptores()
    registro.registrar("fuente.version_cargada", "falla", falla)
    with transaction.atomic():
        OutboxRepo().publicar(_evento())

    despachar_outbox(registro=registro, max_intentos=1)

    with contexto_seguridad(None, []):
        aviso = AvisoOrm.objects.get()
    assert (aviso.tipo_id, aviso.estado_id, aviso.referencia_tipo) == ("tarea_fallida", "nuevo", "outbox")


@pytest.mark.django_db
def test_programar_tareas_es_idempotente() -> None:
    call_command("programar_tareas", stdout=StringIO())
    call_command("programar_tareas", stdout=StringIO())
    tarea = Schedule.objects.get(name="despachar_outbox")
    assert tarea.func == "veta.plataforma.adaptadores.tareas.outbox.despachar_outbox"
    assert (tarea.schedule_type, tarea.minutes) == (Schedule.MINUTES, 1)


# --- Bitácora


@pytest.mark.django_db(transaction=True)
def test_bitacora_guarda_la_entrada_limpia(catalogos: None, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    entrada = EntradaBitacora(
        accion="alta",
        objeto_tipo="campana",
        objeto_id=a.pk,
        campana_id=a.pk,
        usuario_id=None,
        detalle={"contacto": "a@b.mx"},
        ip="127.0.0.1",
    )
    with contexto_seguridad(None, [a.pk]):
        BitacoraRepo().registrar(entrada)
        fila = BitacoraOrm.objects.get()
    assert fila.accion_id == "alta"
    assert fila.detalle == {"contacto": MARCA}
    assert fila.momento is not None


@pytest.mark.django_db(transaction=True)
def test_bitacora_de_una_campana_no_se_ve_desde_otra(catalogos: None, crear_campana: Any) -> None:
    a, b = crear_campana("Campaña A"), crear_campana("Campaña B", anio=2030)
    with contexto_seguridad(None, [a.pk]):
        BitacoraRepo().registrar(EntradaBitacora(accion="cambio", campana_id=a.pk))
        BitacoraRepo().registrar(EntradaBitacora(accion="acceso"))  # del sistema, sin campaña
    with contexto_seguridad(None, [b.pk]):
        assert list(BitacoraOrm.objects.values_list("accion_id", flat=True)) == ["acceso"]
    with contexto_seguridad(None, [b.pk]), pytest.raises(Exception, match="row-level security"):
        BitacoraRepo().registrar(EntradaBitacora(accion="cambio", campana_id=a.pk))


@pytest.mark.parametrize(
    "sentencia",
    [
        "UPDATE operacion.bitacora SET accion = 'baja'",
        "DELETE FROM operacion.bitacora",
        "TRUNCATE operacion.bitacora",
    ],
)
def test_veta_app_no_modifica_ni_borra_la_bitacora(
    catalogos: None, conexion_app: psycopg.Connection[Any], sentencia: str
) -> None:
    conexion_app.execute(
        "INSERT INTO operacion.bitacora (momento, accion) VALUES (now(), 'acceso')"
    )  # insertar sí puede
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conexion_app.execute(sentencia)


# --- Avisos, tareas y usos de IA


@pytest.mark.django_db(transaction=True)
def test_avisos_de_campana_aislados_y_del_sistema_visibles(catalogos: None, crear_campana: Any) -> None:
    a, b = crear_campana("Campaña A"), crear_campana("Campaña B", anio=2030)
    with contexto_seguridad(None, [a.pk]):
        AvisosRepo().emitir("alerta_conversacion", "sube un tema", campana_id=a.pk)
        AvisosRepo().emitir("fuente_retrasada", "SESNSP no publicó")
    with contexto_seguridad(None, [b.pk]):
        assert list(AvisoOrm.objects.values_list("tipo_id", flat=True)) == ["fuente_retrasada"]


@pytest.mark.django_db(transaction=True)
def test_tablas_de_tarea_y_uso_de_ia_existen_y_usan_sus_catalogos(catalogos: None) -> None:
    TareaProgramada.objects.create(nombre="revisar_fuente:F-01", programacion="mensual", resultado_id="ok")
    RegistroUsoIA.objects.create(
        proceso="clasificacion_tema",
        modelo="ninguno",
        entrada_ref="f-1",
        salida_ref="s-1",
        decision_id="aceptado",
    )
    assert TareaProgramada.objects.count() == RegistroUsoIA.objects.count() == 1


def test_reloj_del_sistema_da_hora_con_zona_utc() -> None:
    desfase = RelojSistema().ahora().utcoffset()
    assert desfase is not None
    assert desfase.total_seconds() == 0


@pytest.mark.django_db
def test_programar_tareas_incluye_el_recalculo_nocturno(monkeypatch: pytest.MonkeyPatch) -> None:
    # Reloj fijo al mediodía: entre las 3:00 y las 3:30 el siguiente disparo de la cobertura sería mañana.
    from datetime import datetime

    from django.utils import timezone

    from veta.plataforma.management.commands import programar_tareas

    mediodia = timezone.make_aware(datetime(2026, 11, 9, 12, 0))
    monkeypatch.setattr(programar_tareas.timezone, "localtime", lambda *a: mediodia)
    call_command("programar_tareas", stdout=StringIO())
    cobertura = Schedule.objects.get(name="rehacer_coberturas")
    recalculo = Schedule.objects.get(name="recalcular_campanas")
    assert cobertura.func == "veta.gira.adaptadores.tareas.cobertura.rehacer_coberturas"
    assert recalculo.func == "veta.territorial.adaptadores.tareas.recalculo.recalcular_todas"
    assert cobertura.schedule_type == recalculo.schedule_type == Schedule.DAILY
    # La cobertura va antes: si cambia, su evento recalcula la campaña por su cuenta.
    assert cobertura.next_run is not None and recalculo.next_run is not None
    assert cobertura.next_run < recalculo.next_run
