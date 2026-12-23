"""Casos de uso de la revisión humana de hallazgos (E5, sesión 2; R7, RF-G-10, ADR-031).

- **Revisar** y **descartar:** cambian el estado y dejan quién y cuándo. Nada pasa a `revisado` sin evidencia
  (la base lo vuelve a comprobar con un disparador).
- **Corregir:** otra oración, tipo o confianza con la misma evidencia. Nace un hallazgo con origen `persona`,
  ya revisado, que reemplaza al anterior (caduca `reemplazado`). Conserva la regla que lo produjo (R7: la
  pantalla la muestra) y la huella de la regla, así una corrida que dice lo mismo no lo pisa.
- **Reemplazar:** otro hallazgo de la campaña toma el lugar del anterior (resuelve a mano los repetidos entre
  el paquete y las reglas, sin fusión automática).

Lo que caduca por una corrección o un reemplazo publica `hallazgo.caducado`, como todo lo que caduca; no deja
aviso, porque lo hizo la persona. La bitácora (`revision`) lleva la acción y los ids, nunca el texto.
Corre en el contexto de seguridad de la campaña activa (RT-05).
"""

from datetime import UTC, date, datetime
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.hallazgos.dominio.hallazgo import (
    REEMPLAZADO,
    Correccion,
    EnRevision,
    Reemplazo,
    corregir,
    descartar,
    devolver,
    reemplazar,
    revisar,
)
from veta.plataforma.aplicacion import operacion

from .motor import EVENTO_CADUCADO, OBJETO


class NoEncontrado(LookupError):
    pass


class RepositorioRevision(Protocol):
    def leer(self, campana_id: int, hallazgo_id: str) -> EnRevision | None: ...

    def cambiar_estado(
        self, campana_id: int, id_: int, estado: str, usuario_id: int | None, ahora: datetime
    ) -> None:
        """Cambia el estado y deja quién y cuándo decidió."""
        ...

    def guardar_correccion(
        self,
        campana_id: int,
        original: EnRevision,
        correccion: Correccion,
        *,
        hoy: date,
        usuario_id: int | None,
        ahora: datetime,
    ) -> str:
        """Caduca el original (`reemplazado`) y crea la corrección, revisada; devuelve su id de negocio."""
        ...

    def guardar_reemplazo(
        self,
        campana_id: int,
        viejo: EnRevision,
        nuevo: EnRevision,
        reemplazo: Reemplazo,
        *,
        usuario_id: int | None,
        ahora: datetime,
    ) -> None:
        """Caduca `viejo` (`reemplazado`) y liga a `nuevo` como su reemplazo, con lo que hereda."""
        ...


def _leer(repo: RepositorioRevision, campana_id: int, hallazgo_id: str) -> EnRevision:
    h = repo.leer(campana_id, hallazgo_id)
    if h is None:
        raise NoEncontrado(f"No existe el hallazgo {hallazgo_id} en la campaña")
    return h


def _bitacora(campana_id: int, h: EnRevision, usuario_id: int | None, **detalle: Any) -> None:
    operacion.registrar_en_bitacora(
        "revision",
        objeto_tipo=OBJETO,
        objeto_id=h.id,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={"accion": detalle.pop("accion"), "hallazgo": h.hallazgo_id, **detalle},
    )


def _caducado(campana_id: int, h: EnRevision) -> None:
    operacion.publicar(
        EventoDominio(
            EVENTO_CADUCADO,
            {"campana_id": campana_id, "hallazgo_id": h.id, "motivo": REEMPLAZADO},
            f"{EVENTO_CADUCADO}:{h.id}",
        )
    )


def revisar_hallazgo(
    campana_id: int,
    hallazgo_id: str,
    *,
    repo: RepositorioRevision,
    usuario_id: int | None,
    ahora: datetime | None = None,
) -> str:
    h = _leer(repo, campana_id, hallazgo_id)
    estado = revisar(h.estado, evidencias=h.evidencias, caducado=h.caducado)
    repo.cambiar_estado(campana_id, h.id, estado, usuario_id, ahora or datetime.now(UTC))
    _bitacora(campana_id, h, usuario_id, accion="revisar")
    return estado


def descartar_hallazgo(
    campana_id: int,
    hallazgo_id: str,
    *,
    repo: RepositorioRevision,
    usuario_id: int | None,
    ahora: datetime | None = None,
) -> str:
    h = _leer(repo, campana_id, hallazgo_id)
    estado = descartar(h.estado, caducado=h.caducado)
    repo.cambiar_estado(campana_id, h.id, estado, usuario_id, ahora or datetime.now(UTC))
    _bitacora(campana_id, h, usuario_id, accion="descartar")
    return estado


def devolver_hallazgo(
    campana_id: int,
    hallazgo_id: str,
    *,
    repo: RepositorioRevision,
    usuario_id: int | None,
    ahora: datetime | None = None,
) -> str:
    """C-40: lo revisado o descartado vuelve a borradores (deja quién y cuándo, como revisar)."""
    h = _leer(repo, campana_id, hallazgo_id)
    estado = devolver(h.estado, caducado=h.caducado)
    repo.cambiar_estado(campana_id, h.id, estado, usuario_id, ahora or datetime.now(UTC))
    _bitacora(campana_id, h, usuario_id, accion="devolver")
    return estado


def corregir_hallazgo(
    campana_id: int,
    hallazgo_id: str,
    *,
    oracion: str,
    tipo: str | None = None,
    confianza: str | None = None,
    repo: RepositorioRevision,
    usuario_id: int | None,
    hoy: date,
    ahora: datetime | None = None,
) -> str:
    h = _leer(repo, campana_id, hallazgo_id)
    correccion = corregir(h, oracion=oracion, tipo=tipo, confianza=confianza, hoy=hoy)
    nuevo = repo.guardar_correccion(
        campana_id, h, correccion, hoy=hoy, usuario_id=usuario_id, ahora=ahora or datetime.now(UTC)
    )
    _caducado(campana_id, h)
    _bitacora(campana_id, h, usuario_id, accion="corregir", correccion=nuevo)
    return nuevo


def reemplazar_hallazgo(
    campana_id: int,
    hallazgo_id: str,
    *,
    por: str,
    repo: RepositorioRevision,
    usuario_id: int | None,
    ahora: datetime | None = None,
) -> None:
    viejo = _leer(repo, campana_id, hallazgo_id)
    nuevo = _leer(repo, campana_id, por)
    reemplazo = reemplazar(viejo, nuevo)
    repo.guardar_reemplazo(
        campana_id, viejo, nuevo, reemplazo, usuario_id=usuario_id, ahora=ahora or datetime.now(UTC)
    )
    _caducado(campana_id, viejo)
    _bitacora(campana_id, viejo, usuario_id, accion="reemplazar", por=nuevo.hallazgo_id)
