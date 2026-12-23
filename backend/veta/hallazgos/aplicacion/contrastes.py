"""Casos de uso de la bandeja de posibles contrastes (E9, sesión 3; decisiones del 11 nov).

Corren en el contexto de seguridad de la campaña activa (RT-05). Los pares salen del candidato y los rivales
de la campaña (`plataforma.aplicacion.configuracion`). Confirmar crea un hallazgo `contraste` en borrador con
origen `persona` y deja un aviso; descartar solo guarda la decisión. La bitácora lleva los ids, nunca la
oración (R9).
"""

from dataclasses import dataclass
from datetime import date

from veta.hallazgos.dominio import contrastes as reglas
from veta.hallazgos.dominio.contrastes import CONFIRMADO, DESCARTADO, ContrasteInvalido, PosibleContraste
from veta.hallazgos.puertos.contrastes import AsistenteContrastes, RepositorioContrastes
from veta.plataforma.aplicacion import configuracion, operacion, uso_ia

__all__ = ["ContrasteInvalido", "NoPendiente", "Pendiente", "confirmar", "descartar", "pendientes"]

OBJETO = "campana.contraste_revision"
AVISO = "hallazgos_generados"
PROCESO_IA = "hallazgos.contraste"

_repo: RepositorioContrastes | None = None
_asistente: AsistenteContrastes | None = None


def configurar(repo: RepositorioContrastes | None, asistente: AsistenteContrastes | None = None) -> None:
    """Lo conecta `HallazgosConfig.ready()`; el asistente de IA queda apagado (None) por omisión."""
    global _repo, _asistente
    _repo, _asistente = repo, asistente


def _repositorio(repo: RepositorioContrastes | None) -> RepositorioContrastes:
    elegido = repo or _repo
    if elegido is None:
        raise RuntimeError("Contrastes sin configurar: HallazgosConfig.ready() debe llamar a configurar()")
    return elegido


class NoPendiente(LookupError):
    """El par ya no está en la bandeja (cambió lo que propone algún lado o ya se decidió)."""


@dataclass(frozen=True)
class Pendiente:
    posible: PosibleContraste
    sugerencia: str | None = None  # de la IA, si está encendida (marcada en la pantalla)
    uso_ia: int | None = None


def _posibles(campana_id: int, repo: RepositorioContrastes) -> list[PosibleContraste]:
    cfg = configuracion.campana(campana_id)
    if cfg is None or cfg.candidato_actor_id is None:
        return []
    rivales = [r for r in cfg.rivales if r != cfg.candidato_actor_id]
    nombres = repo.nombres([cfg.candidato_actor_id, *rivales])
    return reglas.posibles(
        repo.lados([cfg.candidato_actor_id, *rivales]),
        candidato=(cfg.candidato_actor_id, nombres.get(cfg.candidato_actor_id, "")),
        rivales={r: nombres.get(r, "") for r in rivales},
        temas=repo.temas(),
        revisados=repo.revisados(campana_id),
    )


def pendientes(
    campana_id: int,
    *,
    usuario_id: int | None = None,
    repo: RepositorioContrastes | None = None,
    asistente: AsistenteContrastes | None = None,
) -> list[Pendiente]:
    elegido = _repositorio(repo)
    ia = asistente or _asistente
    salida = []
    for p in _posibles(campana_id, elegido):
        if ia is None:
            salida.append(Pendiente(p))
            continue
        sugerencia = ia.proponer(p)
        uso = uso_ia.registrar(
            PROCESO_IA, ia.modelo, entrada_ref=f"{p.tema_id}:{p.rival_id}:{p.huella}",
            salida_ref="sugerencia" if sugerencia else "sin_sugerencia", usuario_id=usuario_id,
        )  # fmt: skip
        salida.append(Pendiente(p, sugerencia, uso))
    return salida


def _buscar(
    campana_id: int, tema_id: int, rival_id: int, huella: str, repo: RepositorioContrastes
) -> PosibleContraste:
    for p in _posibles(campana_id, repo):
        if (p.tema_id, p.rival_id, p.huella) == (tema_id, rival_id, huella):
            return p
    raise NoPendiente("Ese posible contraste ya no está en la bandeja: recarga la página")


def confirmar(
    campana_id: int,
    tema_id: int,
    rival_id: int,
    huella: str,
    oracion: str,
    *,
    usuario_id: int | None,
    hoy: date,
    repo: RepositorioContrastes | None = None,
) -> str:
    elegido = _repositorio(repo)
    p = _buscar(campana_id, tema_id, rival_id, huella, elegido)
    dias = configuracion.vigentes(campana_id).parametros.dias_caducidad_discurso
    c = reglas.confirmar(p, oracion, hoy=hoy, dias=dias)
    pk, hallazgo_id = elegido.crear_hallazgo(campana_id, c, usuario_id)
    elegido.guardar_decision(campana_id, p, CONFIRMADO, pk, usuario_id)
    operacion.registrar_en_bitacora(
        "revision",
        objeto_tipo=OBJETO,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={
            "decision": CONFIRMADO,
            "tema_id": tema_id,
            "rival_id": rival_id,
            "hallazgo_id": hallazgo_id,
        },
    )
    operacion.emitir_aviso(
        AVISO, "Quedó un hallazgo de contraste en borrador para revisar.", campana_id=campana_id
    )
    return hallazgo_id


def descartar(
    campana_id: int,
    tema_id: int,
    rival_id: int,
    huella: str,
    *,
    usuario_id: int | None,
    repo: RepositorioContrastes | None = None,
) -> None:
    elegido = _repositorio(repo)
    p = _buscar(campana_id, tema_id, rival_id, huella, elegido)
    elegido.guardar_decision(campana_id, p, DESCARTADO, None, usuario_id)
    operacion.registrar_en_bitacora(
        "revision",
        objeto_tipo=OBJETO,
        campana_id=campana_id,
        usuario_id=usuario_id,
        detalle={"decision": DESCARTADO, "tema_id": tema_id, "rival_id": rival_id},
    )
