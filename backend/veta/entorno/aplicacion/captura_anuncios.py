"""Caso de uso: capturar a mano un anuncio de la Biblioteca de Anuncios de Meta (E9, sesión 2; ADR-028, M-06).

Cada alta o recaptura es una versión del conjunto «Captura de anuncios» (F-40) con su manifiesto (RT-02). Si
el anuncio ya estaba, la recaptura actualiza lo que muestra la Biblioteca ese día (fechas, gasto, plataformas)
con la versión nueva. Retirar no borra: deja el anuncio no vigente. Todo queda en la bitácora.
"""

import json
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Protocol

from veta.entorno.dominio.captura_anuncios import (
    AnuncioInvalido,
    CatalogosAnuncio,
    EntradaAnuncio,
    limpiar,
    validar,
)
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

__all__ = ["AnuncioInvalido", "NoEncontrado", "registrar", "retirar"]

FUENTE = "F-40"
CONJUNTO = "Captura de anuncios"
TABLA = "oro.anuncio_politico"


class NoEncontrado(LookupError):
    pass


class RepositorioAnuncios(Protocol):
    def catalogos(self) -> CatalogosAnuncio: ...

    def guardar(self, e: EntradaAnuncio, version_id: int, usuario_id: int | None) -> tuple[int, bool]:
        """Crea o actualiza por `anuncio_id`; devuelve (pk, creado)."""
        ...

    def retirar(self, anuncio_id: str) -> int | None:
        """Deja el anuncio no vigente; devuelve su pk o None si no existe."""
        ...


def registrar(
    repo: RepositorioAnuncios,
    entrada: EntradaAnuncio,
    *,
    usuario_id: int | None,
    obtenido_por: str,
    hoy: date,
) -> tuple[str, bool]:
    errores = validar(entrada, repo.catalogos(), hoy=hoy)
    if errores:
        raise AnuncioInvalido(errores)
    e = limpiar(entrada)
    datos = {**asdict(e), "registrado_en": datetime.now(UTC).isoformat()}
    contenido = json.dumps(datos, ensure_ascii=False, indent=1, default=str).encode()
    version = red.registrar_corrida(
        FUENTE, CONJUNTO, f"anuncio-{e.anuncio_id}.json", contenido, obtenido_por=obtenido_por,
        ficha={"anuncio_id": e.anuncio_id, "actor": e.actor},
    )  # fmt: skip
    pk, creado = repo.guardar(e, version, usuario_id)
    operacion.registrar_en_bitacora(
        "alta" if creado else "cambio",
        objeto_tipo=TABLA,
        objeto_id=pk,
        usuario_id=usuario_id,
        detalle={
            "paso": "anuncio_capturado",
            "anuncio_id": e.anuncio_id,
            "actor": e.actor,
            "version": version,
        },
    )
    return e.anuncio_id, creado


def retirar(repo: RepositorioAnuncios, anuncio_id: str, *, usuario_id: int | None) -> None:
    pk = repo.retirar(anuncio_id)
    if pk is None:
        raise NoEncontrado(f"No existe el anuncio «{anuncio_id}»")
    operacion.registrar_en_bitacora(
        "baja",
        objeto_tipo=TABLA,
        objeto_id=pk,
        usuario_id=usuario_id,
        detalle={"paso": "anuncio_retirado", "anuncio_id": anuncio_id},
    )
