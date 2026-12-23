"""Servicios de operación que plataforma ofrece a los demás módulos: bitácora, eventos y avisos.

Los módulos no pueden importar los adaptadores de plataforma (reglas de la arquitectura, import-linter);
este punto de la capa de aplicación les da las mismas funciones con tipos simples. Las implementaciones
(repositorios del ORM) las conecta `PlataformaConfig.ready()`; las pruebas pueden conectar falsos.

Todo se escribe en la transacción en curso: quien llama decide la transacción, para que el cambio, su
entrada de bitácora y su evento queden juntos o no queden (ADR-015).
"""

from dataclasses import dataclass
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.plataforma.dominio.bitacora import EntradaBitacora
from veta.plataforma.puertos.operacion import Avisos, Bitacora, Outbox


@dataclass(frozen=True)
class Servicios:
    outbox: Outbox
    bitacora: Bitacora
    avisos: Avisos


_servicios: Servicios | None = None


def configurar(*, outbox: Outbox, bitacora: Bitacora, avisos: Avisos) -> None:
    global _servicios
    _servicios = Servicios(outbox, bitacora, avisos)


def servicios_actuales() -> Servicios | None:
    return _servicios


def restaurar(servicios: Servicios | None) -> None:
    global _servicios
    _servicios = servicios


def _actuales() -> Servicios:
    if _servicios is None:
        raise RuntimeError(
            "Servicios de operación sin configurar: PlataformaConfig.ready() debe llamar a configurar()"
        )
    return _servicios


def publicar(evento: EventoDominio) -> bool:
    """Guarda el evento en el outbox. Devuelve False si ya existía (misma clave de idempotencia)."""
    return _actuales().outbox.publicar(evento)


def registrar_en_bitacora(
    accion: str,
    *,
    objeto_tipo: str | None = None,
    objeto_id: int | None = None,
    campana_id: int | None = None,
    usuario_id: int | None = None,
    detalle: dict[str, Any] | None = None,
) -> None:
    """Agrega una entrada a la bitácora (RT-07); el detalle se limpia de datos personales (R9)."""
    _actuales().bitacora.registrar(
        EntradaBitacora(
            accion=accion,
            objeto_tipo=objeto_tipo,
            objeto_id=objeto_id,
            campana_id=campana_id,
            usuario_id=usuario_id,
            detalle=detalle,
        )
    )


def emitir_aviso(
    tipo: str,
    mensaje: str,
    *,
    campana_id: int | None = None,
    referencia_tipo: str | None = None,
    referencia_id: int | None = None,
) -> None:
    """Emite un aviso al operador (IC-18); el tipo viene del catálogo D-34."""
    _actuales().avisos.emitir(
        tipo, mensaje, campana_id=campana_id, referencia_tipo=referencia_tipo, referencia_id=referencia_id
    )
