"""Adaptadores ORM de los puertos de operación (Outbox, Bitacora, Avisos, Reloj)."""

from datetime import UTC, datetime

from django.db import connection, transaction
from django.db.models import Q

from veta.compartido.datos_personales import retirar_datos_personales
from veta.compartido.eventos import EventoDominio
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.dominio.outbox import EventoPendiente
from veta.plataforma.puertos.tareas import EstadoTarea

from .operacion import AvisoOrm, BitacoraOrm, OutboxOrm, TareaProgramada


class OutboxRepo:
    def publicar(self, evento: EventoDominio) -> bool:
        if not connection.in_atomic_block:
            raise RuntimeError("Un evento se publica dentro de la transacción del cambio que lo origina")
        _, creado = OutboxOrm.objects.get_or_create(
            evento=evento.nombre,
            clave_idempotencia=evento.clave_idempotencia,
            defaults={"carga": dict(evento.carga)},
        )
        return creado

    def pendientes(self, limite: int, max_intentos: int, ahora: datetime) -> list[EventoPendiente]:
        filas = (
            OutboxOrm.objects.filter(entregado_en__isnull=True, intentos__lt=max_intentos)
            .filter(Q(proximo_intento__isnull=True) | Q(proximo_intento__lte=ahora))
            .order_by("id")
        )
        return [
            EventoPendiente(f.id, EventoDominio(f.evento, f.carga, f.clave_idempotencia), f.intentos)
            for f in filas[:limite]
        ]

    def marcar_entregado(self, id_evento: int, momento: datetime) -> None:
        OutboxOrm.objects.filter(pk=id_evento).update(entregado_en=momento)

    def marcar_fallo(
        self, id_evento: int, intentos: int, error: str, proximo_intento: datetime | None
    ) -> None:
        OutboxOrm.objects.filter(pk=id_evento).update(
            intentos=intentos, error=error, proximo_intento=proximo_intento
        )


class BitacoraRepo:
    def registrar(self, entrada: EntradaBitacora) -> None:
        BitacoraOrm.objects.create(
            usuario_id=entrada.usuario_id,
            accion_id=entrada.accion,
            objeto_tipo=entrada.objeto_tipo,
            objeto_id=entrada.objeto_id,
            campana_id=entrada.campana_id,
            detalle=entrada.detalle,
            ip=entrada.ip,
        )


class AvisosRepo:
    def emitir(
        self,
        tipo: str,
        mensaje: str,
        *,
        campana_id: int | None = None,
        referencia_tipo: str | None = None,
        referencia_id: int | None = None,
    ) -> None:
        with transaction.atomic():
            AvisoOrm.objects.create(
                tipo_id=tipo,
                mensaje=retirar_datos_personales(mensaje),
                campana_id=campana_id,
                referencia_tipo=referencia_tipo,
                referencia_id=referencia_id,
            )


class RelojSistema:
    def ahora(self) -> datetime:
        return datetime.now(UTC)


_CAMPOS_TAREA = (
    "programacion",
    "activa",
    "ultima_ejecucion",
    "proxima_ejecucion",
    "intentos",
    "proximo_intento",
    "referencia_tipo",
    "referencia_id",
)


def _estado_tarea(t: TareaProgramada) -> EstadoTarea:
    return EstadoTarea(
        nombre=t.nombre,
        resultado=t.resultado_id,
        error=t.error,
        **{campo: getattr(t, campo) for campo in _CAMPOS_TAREA},
    )


class TareasRepo:
    """`operacion.tarea` (E6): estado de cada tarea programada y su cola de errores."""

    def leer(self, nombre: str) -> EstadoTarea | None:
        tarea = TareaProgramada.objects.filter(nombre=nombre).first()
        return _estado_tarea(tarea) if tarea else None

    def guardar(self, tarea: EstadoTarea) -> None:
        valores = {campo: getattr(tarea, campo) for campo in _CAMPOS_TAREA}
        valores["resultado_id"] = tarea.resultado
        valores["error"] = retirar_datos_personales(tarea.error)[:2000] if tarea.error else None
        TareaProgramada.objects.update_or_create(nombre=tarea.nombre, defaults=valores)

    def con_prefijo(self, prefijo: str) -> list[EstadoTarea]:
        return [
            _estado_tarea(t)
            for t in TareaProgramada.objects.filter(nombre__startswith=prefijo).order_by("nombre")
        ]
