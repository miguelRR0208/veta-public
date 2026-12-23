"""Caso de uso: el operador marca una inconsistencia y nace un hallazgo en borrador (E8, sesión 5).

Se crea en cada campaña activa del operador (R7: lo revisa una persona en la bandeja). Marcar dos veces lo
mismo no duplica: si la campaña ya tiene un hallazgo vigente de persona con la misma evidencia, se omite.
"""

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from veta.hallazgos.dominio import marcas as reglas
from veta.hallazgos.dominio.marcas import Dicho, HallazgoMarcado, MarcaInvalida, Registro
from veta.plataforma.aplicacion import configuracion, destinos, operacion, seguridad

__all__ = ["Dicho", "MarcaInvalida", "Registro", "marcar_contra_registro", "marcar_posturas"]

OBJETO = "campana.hallazgo"
AVISO = "hallazgos_generados"


_repo: "RepositorioMarcas | None" = None


def configurar(repo: "RepositorioMarcas | None") -> None:
    """Lo conecta `HallazgosConfig.ready()` (el suscriptor del evento no conoce el adaptador)."""
    global _repo
    _repo = repo


def _repositorio(repo: "RepositorioMarcas | None") -> "RepositorioMarcas":
    elegido = repo or _repo
    if elegido is None:
        raise RuntimeError("Marcas sin configurar: HallazgosConfig.ready() debe llamar a configurar()")
    return elegido


class RepositorioMarcas(Protocol):
    def existe(self, campana_id: int, marca: HallazgoMarcado) -> str | None:
        """El id del hallazgo vigente de persona con la misma evidencia, si lo hay."""
        ...

    def crear(self, campana_id: int, marca: HallazgoMarcado, usuario_id: int | None) -> str: ...


def _guardar(
    construir: "Construir", *, repo: RepositorioMarcas, usuario_id: int, hoy: date
) -> dict[int, tuple[str, bool]]:
    """{campaña: (hallazgo_id, nuevo)} en las campañas activas del operador."""
    salida: dict[int, tuple[str, bool]] = {}
    for campana_id in destinos.campanas_activas_de(usuario_id):
        with seguridad.con_contexto(usuario_id, [campana_id]):
            dias = configuracion.vigentes(campana_id).parametros.dias_caducidad_discurso
            marca = construir(hoy, dias)
            previo = repo.existe(campana_id, marca)
            if previo is not None:
                salida[campana_id] = (previo, False)
                continue
            hallazgo_id = repo.crear(campana_id, marca, usuario_id)
            operacion.registrar_en_bitacora(
                "alta",
                objeto_tipo=OBJETO,
                campana_id=campana_id,
                usuario_id=usuario_id,
                detalle={"origen": "persona", "hallazgo_id": hallazgo_id, "base": marca.base_calculo},
            )
            operacion.emitir_aviso(
                AVISO, "Quedó un hallazgo de inconsistencia en borrador para revisar.", campana_id=campana_id
            )
            salida[campana_id] = (hallazgo_id, True)
    return salida


class Construir(Protocol):
    def __call__(self, hoy: date, dias: int) -> HallazgoMarcado: ...


def marcar_posturas(
    a: Dicho, b: Dicho, *, usuario_id: int, hoy: date, repo: RepositorioMarcas | None = None
) -> dict[int, tuple[str, bool]]:
    reglas.posturas(a, b, hoy=hoy, dias=1)  # valida antes de abrir las campañas
    return _guardar(
        lambda h, d: reglas.posturas(a, b, hoy=h, dias=d),
        repo=_repositorio(repo),
        usuario_id=usuario_id,
        hoy=hoy,
    )


def marcar_contra_registro(
    dicho: Dicho,
    registros: Sequence[Registro],
    *,
    usuario_id: int,
    hoy: date,
    repo: RepositorioMarcas | None = None,
) -> dict[int, tuple[str, bool]]:
    regs = tuple(registros)
    reglas.contra_registro(dicho, regs, hoy=hoy, dias=1)
    return _guardar(
        lambda h, d: reglas.contra_registro(dicho, regs, hoy=h, dias=d),
        repo=_repositorio(repo),
        usuario_id=usuario_id,
        hoy=hoy,
    )
