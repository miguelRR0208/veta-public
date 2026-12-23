"""Caso de uso: consolidar en VETA una propuesta de gobierno desde sus afirmaciones (E9, sesión 2; RF-M3-12).

Cada propuesta nueva es una versión del conjunto «Captura de propuestas» (F-40) con su manifiesto (RT-02); el
paquete no la cambia ni la retira (su primera versión es de otro conjunto). Publica
`discurso.propuesta_consolidada` para refrescar las lecturas y, en la sesión 3, correr las reglas. Retirar
solo vale para lo nacido en VETA.
"""

import json
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.entorno.dominio import consolidar as reglas
from veta.entorno.dominio.consolidar import AfirmacionPorConsolidar, ConsolidacionInvalida, EntradaPropuesta
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

__all__ = ["ConsolidacionInvalida", "NoPermitido", "consolidar", "retirar"]

FUENTE = "F-40"
CONJUNTO = "Captura de propuestas"
EVENTO = "discurso.propuesta_consolidada"
TABLA = "oro.propuesta"


class NoPermitido(LookupError):
    pass


class RepositorioConsolidar(Protocol):
    def afirmaciones(self, claves: tuple[str, ...]) -> list[AfirmacionPorConsolidar]: ...

    def temas(self) -> dict[str, str | None]:
        """Temas vigentes con su ámbito."""
        ...

    def concreciones(self) -> set[str]: ...

    def ids(self) -> set[str]: ...

    def crear(
        self, propuesta_id: str, p: reglas.PropuestaNueva, version_id: int, usuario_id: int | None
    ) -> int: ...

    def retirar(self, propuesta_id: str) -> int | None:
        """Deja no vigente una propuesta nacida en VETA; None si no existe o vino de un paquete."""
        ...


def consolidar(
    repo: RepositorioConsolidar,
    entrada: EntradaPropuesta,
    *,
    usuario_id: int | None,
    obtenido_por: str,
    hoy: date,
) -> str:
    temas = repo.temas()
    nueva = reglas.validar(
        entrada,
        repo.afirmaciones(tuple(entrada.afirmaciones)),
        temas=set(temas),
        concreciones=repo.concreciones(),
    )
    propuesta_id = reglas.siguiente_id(hoy.year, repo.ids())
    datos = {"propuesta_id": propuesta_id, **asdict(nueva), "registrado_en": datetime.now(UTC).isoformat()}
    version = red.registrar_corrida(
        FUENTE, CONJUNTO, f"{propuesta_id}.json", json.dumps(datos, ensure_ascii=False, indent=1).encode(),
        obtenido_por=obtenido_por, ficha={"propuesta_id": propuesta_id, "actor": nueva.actor},
    )  # fmt: skip
    pk = repo.crear(propuesta_id, nueva, version, usuario_id)
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo=TABLA,
        objeto_id=pk,
        usuario_id=usuario_id,
        detalle={
            "paso": "propuesta_consolidada",
            "propuesta_id": propuesta_id,
            "afirmaciones": list(nueva.afirmaciones),
        },
    )
    operacion.publicar(
        EventoDominio(
            EVENTO, {"propuesta_id": propuesta_id, "actor": nueva.actor}, f"{EVENTO}:{propuesta_id}"
        )
    )
    return propuesta_id


def retirar(repo: RepositorioConsolidar, propuesta_id: str, *, usuario_id: int | None) -> None:
    pk = repo.retirar(propuesta_id)
    if pk is None:
        raise NoPermitido(f"«{propuesta_id}» no existe o vino de un paquete: se corrige en su origen")
    operacion.registrar_en_bitacora(
        "baja", objeto_tipo=TABLA, objeto_id=pk, usuario_id=usuario_id,
        detalle={"paso": "propuesta_retirada", "propuesta_id": propuesta_id},
    )  # fmt: skip
    operacion.publicar(
        EventoDominio(
            EVENTO, {"propuesta_id": propuesta_id, "retirada": True}, f"{EVENTO}:{propuesta_id}:retiro"
        )
    )
