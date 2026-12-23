"""Liga los partidos de los cómputos con su actor por clave (7 dic 2026).

Sin esa liga el recálculo no sabe qué partidos son de la campaña: no hay segmentos ni índice de prioridad
(guía 01, paso 16). Antes la liga solo se hacía a mano en el panel → Partidos y se perdía al montar la base en
otro equipo. Ahora el recálculo la completa antes de calcular y el comando `ligar_partidos` la hace cuando se
pida.

- Solo liga partidos sin actor: lo que el operador ligó en el panel no se toca.
- La sigla de los cómputos debe coincidir con la clave de un actor de tipo `partido_coalicion`. Los que no
  coinciden (partidos locales, siglas que cambiaron) se ligan en el panel.
- Es idempotente: con todo ligado no escribe ni deja entrada en la bitácora.
"""

from veta.plataforma.aplicacion import operacion
from veta.territorial.dominio.bloques import ligas_por_clave
from veta.territorial.puertos.recalculo import RepositorioLigas


def ligas_pendientes(repo: RepositorioLigas) -> dict[str, int]:
    """Lo que `ligar_partidos` ligaría ahora (sigla → actor), sin escribir nada."""
    return ligas_por_clave(repo.partidos_sin_liga(), repo.actores_partido())


def ligar_partidos(repo: RepositorioLigas, *, usuario_id: int | None = None) -> dict[str, int]:
    """Liga los partidos pendientes y lo registra en la bitácora. Devuelve lo que ligó."""
    ligas = ligas_pendientes(repo)
    if ligas:
        repo.ligar(ligas)
        operacion.registrar_en_bitacora(
            "cambio", objeto_tipo="oro.partido", usuario_id=usuario_id, detalle={"ligados": sorted(ligas)}
        )
    return ligas
