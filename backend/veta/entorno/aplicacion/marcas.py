"""Marcas de revisión (E9, sesión 2; RF-M3-05): marcar algo como posible desinformación o posible actividad
coordinada, y revisarlo. Solo deja el caso para revisión humana; nunca responde ni interactúa (R6, R7). Cada
paso queda en la bitácora sin la nota (puede traer texto libre; R9).
"""

from veta.entorno.dominio.marcas import ESTADOS, EntradaMarca, MarcaInvalida, validar
from veta.entorno.puertos.marcas import MarcaLeida, MarcaRepetida, RepositorioMarcas
from veta.plataforma.aplicacion import operacion

__all__ = ["MarcaInvalida", "MarcaRepetida", "NoEncontrada", "cambiar_estado", "listar", "marcar"]

TABLA = "campana.marca_revision"


class NoEncontrada(LookupError):
    pass


def marcar(repo: RepositorioMarcas, campana_id: int, entrada: EntradaMarca, *, usuario_id: int | None) -> int:
    tipos, motivos = repo.catalogos()
    e = validar(entrada, tipos, motivos)
    if not repo.existe(e.objeto_tipo, e.objeto_clave):
        raise NoEncontrada(f"No existe {e.objeto_tipo} «{e.objeto_clave}»")
    marca_id = repo.marcar(campana_id, e, usuario_id)
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo=TABLA,
        objeto_id=marca_id,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={
            "paso": "marca_revision",
            "tipo": e.tipo,
            "motivo": e.motivo,
            "objeto_tipo": e.objeto_tipo,
            "objeto_clave": e.objeto_clave,
        },
    )
    return marca_id


def cambiar_estado(
    repo: RepositorioMarcas, campana_id: int, marca_id: int, estado: str, *, usuario_id: int | None
) -> None:
    if estado not in ESTADOS:
        raise MarcaInvalida([f"Estado desconocido: «{estado}»"])
    if not repo.cambiar_estado(campana_id, marca_id, estado, usuario_id):
        raise NoEncontrada(f"La marca {marca_id} no es de esta campaña")
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo=TABLA,
        objeto_id=marca_id,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={"paso": "marca_revisada", "estado": estado},
    )


def listar(repo: RepositorioMarcas, campana_id: int) -> list[MarcaLeida]:
    return repo.listar(campana_id)
