"""Registro de usos de IA que plataforma ofrece a los demás módulos (RT-12, R7).

Cada vez que un modelo propone algo se guarda en `operacion.uso_ia` quién lo pidió, qué modelo, qué entró
y qué salió. La decisión de la persona (aceptado, corregido o rechazado) se anota después, al revisar. La
implementación la conecta `PlataformaConfig.ready()`; las pruebas pueden conectar un falso.
"""

from veta.plataforma.puertos.uso_ia import UsoIA, UsosIA

_repo: UsosIA | None = None


def configurar(repo: UsosIA | None) -> None:
    global _repo
    _repo = repo


def actual() -> UsosIA | None:
    return _repo


def registrar(
    proceso: str, modelo: str, *, entrada_ref: str, salida_ref: str, usuario_id: int | None = None
) -> int:
    if _repo is None:
        raise RuntimeError("Registro de usos de IA sin configurar: PlataformaConfig.ready() debe conectarlo")
    return _repo.registrar(UsoIA(proceso, modelo, entrada_ref, salida_ref, usuario_id))


DECISIONES = ("aceptado", "corregido", "rechazado")


def decidir(uso_id: int, decision: str, usuario_id: int | None) -> bool:
    """La decisión de la persona sobre lo que propuso el modelo (al revisar el formulario)."""
    if decision not in DECISIONES:
        raise ValueError(f"Decisión fuera del catálogo: {decision}")
    if _repo is None:
        raise RuntimeError("Registro de usos de IA sin configurar: PlataformaConfig.ready() debe conectarlo")
    return _repo.decidir(uso_id, decision, usuario_id)
