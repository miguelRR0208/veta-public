"""Retirar una fuente removible con su linaje (E6, sesión 3; RT-16, L-16; caso Ookla).

1. `listar_dependencias`: lo que depende de la fuente, sin tocar nada: sus versiones, lo que ingesta guarda en
   plata y lo que cada módulo dice tener de esas versiones (contadores registrados al arrancar) más lo
   calculado según `operacion.linaje`.
2. `retirar_fuente`: solo una fuente marcada `removible`, y solo si el operador confirma escribiendo su clave.
   En una transacción: ingesta borra su plata de esas versiones, deja las versiones como `retirada` (el
   registro queda: RT-02), escribe la bitácora y publica `fuente.retirada`; cada módulo borra lo suyo al
   recibirlo. Después de confirmar la transacción se borran los archivos de bronce. Lo demás no se toca.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import linaje
from veta.plataforma.aplicacion import operacion as servicios

EVENTO_FUENTE_RETIRADA = "fuente.retirada"
Transaccion = Callable[[], AbstractContextManager[Any]]
ContadorDependientes = Callable[[Sequence[int]], dict[str, int]]


class RetiroInvalido(ValueError):
    pass


@dataclass(frozen=True)
class FuenteRetirable:
    id: int
    clave: str
    removible: bool


@dataclass(frozen=True)
class Dependencias:
    fuente: str
    versiones: list[int]
    plata: dict[str, int]
    modulos: dict[str, int] = field(default_factory=dict)
    calculado: dict[str, int] = field(default_factory=dict)


class RepositorioRetiro(Protocol):
    def fuente(self, clave: str) -> FuenteRetirable | None: ...

    def versiones(self, fuente_id: int) -> list[tuple[int, str]]:
        """(id, ruta en bronce) de las versiones de la fuente que no están retiradas."""
        ...

    def contar_plata(self, version_ids: Sequence[int]) -> dict[str, int]: ...

    def borrar_plata(self, version_ids: Sequence[int]) -> dict[str, int]: ...

    def marcar_retiradas(self, version_ids: Sequence[int]) -> None: ...


class RegistroContadores:
    """Cada módulo que guarda datos por versión registra cómo contarlos (sin importar a ingesta)."""

    def __init__(self) -> None:
        self._contadores: dict[str, ContadorDependientes] = {}

    def registrar(self, modulo: str, contador: ContadorDependientes) -> None:
        self._contadores[modulo] = contador

    def contar(self, version_ids: Sequence[int]) -> dict[str, int]:
        salida: dict[str, int] = {}
        for contador in self._contadores.values():
            for tabla, n in contador(version_ids).items():
                if n:
                    salida[tabla] = salida.get(tabla, 0) + n
        return salida


contadores = RegistroContadores()


class Operacion:
    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        servicios.registrar_en_bitacora(accion, **datos)


def _fuente(clave: str, repo: RepositorioRetiro) -> FuenteRetirable:
    fuente = repo.fuente(clave)
    if fuente is None:
        raise RetiroInvalido(f"No existe la fuente {clave}")
    return fuente


def listar_dependencias(
    clave: str, *, repo: RepositorioRetiro, registro: RegistroContadores | None = None
) -> Dependencias:
    fuente = _fuente(clave, repo)
    versiones = [v for v, _ in repo.versiones(fuente.id)]
    calculado = (
        {t: len(ids) for t, ids in linaje.destinos_de_versiones(versiones).items()} if versiones else {}
    )
    return Dependencias(
        fuente.clave,
        versiones,
        repo.contar_plata(versiones) if versiones else {},
        (registro or contadores).contar(versiones) if versiones else {},
        calculado,
    )


def retirar_fuente(
    clave: str,
    *,
    confirmacion: str,
    usuario_id: int | None,
    repo: RepositorioRetiro,
    borrar_archivo: Callable[[str], None],
    registro: RegistroContadores | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
    al_confirmar: Callable[[Callable[[], None]], None] | None = None,
) -> Dependencias:
    """Retira la fuente. `al_confirmar` difiere el borrado de archivos hasta confirmar la transacción."""
    operacion = operacion or Operacion()
    fuente = _fuente(clave, repo)
    if not fuente.removible:
        raise RetiroInvalido(f"{clave} no está marcada como removible (RT-16): no se retira")
    if confirmacion.strip() != fuente.clave:
        raise RetiroInvalido(f"Para retirar {clave} escribe su clave como confirmación")
    dependencias = listar_dependencias(clave, repo=repo, registro=registro)
    versiones = repo.versiones(fuente.id)
    ids = [v for v, _ in versiones]
    with transaccion():
        borrado = repo.borrar_plata(ids) if ids else {}
        repo.marcar_retiradas(ids)
        operacion.registrar_en_bitacora(
            "baja",
            objeto_tipo="bronce.fuente",
            objeto_id=fuente.id,
            usuario_id=usuario_id,
            detalle={
                "retiro": "fuente removible (RT-16)",
                "versiones": ids,
                "plata": borrado,
                "modulos": dependencias.modulos,
                "calculado": dependencias.calculado,
            },
        )
        operacion.publicar(
            EventoDominio(
                EVENTO_FUENTE_RETIRADA,
                {"fuente": fuente.clave, "version_ids": ids},
                f"retiro:{fuente.clave}:{','.join(map(str, ids))}",
            )
        )

        def borrar_archivos() -> None:
            for _, ruta in versiones:
                borrar_archivo(ruta)

        (al_confirmar or (lambda f: f()))(borrar_archivos)
    return dependencias
