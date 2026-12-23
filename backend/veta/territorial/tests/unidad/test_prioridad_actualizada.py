"""E11, sesión 3: `territorial.prioridad_actualizada` se publica solo cuando hubo recálculo (decisión 7)."""

from veta.plataforma.aplicacion import operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso
from veta.territorial.aplicacion.recalcular_campana import EVENTO_PRIORIDAD, recalcular
from veta.territorial.tests.unidad.test_recalculo import HOY, ParametrosFalso, RepoFalso, entorno

__all__ = ["entorno"]


def test_publica_la_prioridad_al_recalcular_y_no_si_la_clave_es_la_misma(
    entorno: tuple[ParametrosFalso, BitacoraFalsa],
) -> None:
    outbox = OutboxFalso()
    operacion.configurar(outbox=outbox, bitacora=entorno[1], avisos=AvisosFalsos())
    repo = RepoFalso()
    primera = recalcular(1, repo=repo, hoy=HOY)
    assert primera is not None and primera.recalculado
    [evento] = outbox.eventos
    assert evento.nombre == EVENTO_PRIORIDAD == "territorial.prioridad_actualizada"
    assert evento.carga == {"campana_id": 1, "parametros_id": primera.parametros_id, "prioridades": 2}

    otra = recalcular(1, repo=repo, hoy=HOY)
    assert otra is not None and not otra.recalculado
    assert len(outbox.eventos) == 1  # sin recálculo no hay aviso

    forzada = recalcular(1, repo=repo, hoy=HOY, forzar=True)
    assert forzada is not None and forzada.recalculado
    assert len(outbox.eventos) == 2  # cada recálculo es un evento nuevo, aunque la clave se repita
