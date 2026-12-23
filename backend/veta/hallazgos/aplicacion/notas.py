"""Casos de uso de las notas privadas de la campaña (`campana.nota`; E5, sesión 2).

Corren en el contexto de seguridad de la campaña activa (RT-05). La bitácora registra el alta, el cambio y la
baja con la liga, nunca el texto (R9).
"""

from typing import Protocol

from veta.hallazgos.dominio.nota import validar_nota
from veta.plataforma.aplicacion import operacion

OBJETO = "campana.nota"


class NoEncontrado(LookupError):
    pass


class RepositorioNotas(Protocol):
    def resolver(self, campana_id: int, ligada_tipo: str, ligada_clave: str) -> int | None:
        """El id de lo que se liga (territorio por cvegeo, actor por clave, hallazgo por su id de negocio)."""
        ...

    def crear(
        self,
        campana_id: int,
        texto: str,
        ligada_tipo: str | None,
        ligada_id: int | None,
        usuario_id: int | None,
    ) -> int: ...

    def editar(self, campana_id: int, nota_id: int, texto: str, usuario_id: int | None) -> bool: ...

    def borrar(self, campana_id: int, nota_id: int) -> bool: ...


def crear_nota(
    campana_id: int,
    *,
    texto: str,
    ligada_tipo: str | None = None,
    ligada_clave: str | None = None,
    repo: RepositorioNotas,
    usuario_id: int | None,
) -> int:
    limpio, tipo, clave = validar_nota(texto, ligada_tipo, ligada_clave)
    ligada_id = None
    if tipo is not None and clave is not None:
        ligada_id = repo.resolver(campana_id, tipo, clave)
        if ligada_id is None:
            raise NoEncontrado(f"No existe {tipo} «{clave}»")
    nota_id = repo.crear(campana_id, limpio, tipo, ligada_id, usuario_id)
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo=OBJETO,
        objeto_id=nota_id,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={"ligada_tipo": tipo},
    )
    return nota_id


def editar_nota(
    campana_id: int, nota_id: int, *, texto: str, repo: RepositorioNotas, usuario_id: int | None
) -> None:
    limpio, _, _ = validar_nota(texto, None, None)
    if not repo.editar(campana_id, nota_id, limpio, usuario_id):
        raise NoEncontrado(f"No existe la nota {nota_id} en la campaña")
    operacion.registrar_en_bitacora(
        "cambio", objeto_tipo=OBJETO, objeto_id=nota_id, campana_id=campana_id, usuario_id=usuario_id
    )


def borrar_nota(campana_id: int, nota_id: int, *, repo: RepositorioNotas, usuario_id: int | None) -> None:
    if not repo.borrar(campana_id, nota_id):
        raise NoEncontrado(f"No existe la nota {nota_id} en la campaña")
    operacion.registrar_en_bitacora(
        "baja", objeto_tipo=OBJETO, objeto_id=nota_id, campana_id=campana_id, usuario_id=usuario_id
    )
