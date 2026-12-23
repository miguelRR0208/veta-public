"""Caso de uso: registrar o retirar en VETA una visita respaldada por un documento público (E11; RF-M2-01).

Por ahora se captura en el panel de Django (decisión del 12 nov). Cada visita nueva es una versión del
conjunto «Captura de visitas» (F-40) con su manifiesto (RT-02) y queda con `origen_registro = persona`: la
importación del paquete no la cambia ni la retira. Exige un documento público vigente (G1 a G4); quien
encabeza y los acompañantes son actores del catálogo (R4, R5). Publica `gira.visita_registrada` para
refrescar `lectura.visita` y rehacer la cobertura de las campañas activas de quien la registró. Retirar
solo vale para lo nacido en VETA.
"""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.gira.dominio import visitas as reglas
from veta.gira.dominio.visitas import VisitaInvalida, VisitaNueva
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

__all__ = ["NoPermitido", "VisitaInvalida", "VisitaNueva", "registrar", "retirar"]

FUENTE = "F-40"
CONJUNTO = "Captura de visitas"
EVENTO = "gira.visita_registrada"
TABLA = "oro.evento"

Transaccion = Callable[[], AbstractContextManager[Any]]


class NoPermitido(LookupError):
    pass


class RepositorioVisitas(Protocol):
    def fecha_documento(self, doc_id: str) -> date | None:
        """Fecha de publicación del documento vigente; None si no existe o no está vigente."""
        ...

    def actores_vigentes(self) -> set[int]: ...

    def tipos_evento(self) -> set[str]: ...

    def ids(self) -> set[str]: ...

    def crear(self, evento_id: str, v: VisitaNueva, version_id: int, usuario_id: int | None) -> int: ...

    def retirar(self, evento_id: str) -> int | None:
        """Deja no vigente una visita nacida en VETA; None si no existe, ya se retiró o vino de un paquete."""
        ...


def registrar(
    repo: RepositorioVisitas,
    visita: VisitaNueva,
    *,
    usuario_id: int | None,
    obtenido_por: str,
    hoy: date,
    transaccion: Transaccion = nullcontext,
) -> str:
    fecha_doc = repo.fecha_documento(visita.doc_id)
    if fecha_doc is None:
        raise VisitaInvalida(f"El documento «{visita.doc_id}» no existe o no está vigente")
    actores = repo.actores_vigentes()
    if visita.actor_id not in actores or any(a not in actores for a in visita.acompanantes):
        raise VisitaInvalida("Quien encabeza y los acompañantes deben ser actores vigentes del catálogo")
    if visita.tipo not in repo.tipos_evento():
        raise VisitaInvalida(f"«{visita.tipo}» no es un tipo de evento del catálogo")
    reglas.validar_contra_documento(visita, fecha_doc, hoy)

    with transaccion():
        return _crear(repo, visita, usuario_id=usuario_id, obtenido_por=obtenido_por, hoy=hoy)


def _crear(
    repo: RepositorioVisitas, visita: VisitaNueva, *, usuario_id: int | None, obtenido_por: str, hoy: date
) -> str:
    evento_id = reglas.siguiente_id(hoy.year, repo.ids())
    datos = {
        "evento_id": evento_id,
        **asdict(visita),
        "fecha": visita.fecha.isoformat(),
        "registrado_en": datetime.now(UTC).isoformat(),
    }
    version = red.registrar_corrida(
        FUENTE, CONJUNTO, f"{evento_id}.json", json.dumps(datos, ensure_ascii=False, indent=1).encode(),
        obtenido_por=obtenido_por, ficha={"evento_id": evento_id, "cvegeo": visita.cvegeo},
    )  # fmt: skip
    pk = repo.crear(evento_id, visita, version, usuario_id)
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo=TABLA,
        objeto_id=pk,
        usuario_id=usuario_id,
        detalle={"paso": "visita_registrada", "evento_id": evento_id, "doc_id": visita.doc_id},
    )
    operacion.publicar(
        EventoDominio(EVENTO, {"evento_id": evento_id, "usuario_id": usuario_id}, f"{EVENTO}:{evento_id}")
    )
    return evento_id


def retirar(
    repo: RepositorioVisitas,
    evento_id: str,
    *,
    usuario_id: int | None,
    transaccion: Transaccion = nullcontext,
) -> None:
    with transaccion():
        _retirar(repo, evento_id, usuario_id)


def _retirar(repo: RepositorioVisitas, evento_id: str, usuario_id: int | None) -> None:
    pk = repo.retirar(evento_id)
    if pk is None:
        raise NoPermitido(f"«{evento_id}» no existe o vino de un paquete: se corrige en su origen")
    operacion.registrar_en_bitacora(
        "baja", objeto_tipo=TABLA, objeto_id=pk, usuario_id=usuario_id,
        detalle={"paso": "visita_retirada", "evento_id": evento_id},
    )  # fmt: skip
    operacion.publicar(
        EventoDominio(
            EVENTO,
            {"evento_id": evento_id, "usuario_id": usuario_id, "retirada": True},
            f"{EVENTO}:{evento_id}:retiro",
        )
    )
