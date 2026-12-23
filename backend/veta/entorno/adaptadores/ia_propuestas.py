"""Asistente de IA para las propuestas de números (E8, sesión 6; R7, RT-12).

En la fase 1 no hay ninguno conectado: `IaApagada` no propone nada y el caso de uso no lo llama. Para conectar
uno (modelo local, API gratuita con texto público o un puente MCP) se escribe una clase con el atributo
`modelo` y el método `proponer` del puerto `AsistenteIA`, y se pone su ruta en `VETA_IA_PROPUESTAS` (por
ejemplo `veta.entorno.adaptadores.ia_mcp.AsistenteMcp`). Lo que proponga sale marcado «ia», solo pasa si su
número está escrito en el fragmento que cita y cada uso queda en `operacion.uso_ia`. Sus llamadas a la red van
por el cliente HTTP común (`veta.ingesta.aplicacion.red`).
"""

from collections.abc import Sequence

from django.conf import settings
from django.utils.module_loading import import_string

from veta.entorno.dominio.propuestas_encuesta import FragmentoTexto
from veta.entorno.puertos.propuestas import AsistenteIA, PropuestaIA


class IaApagada:
    modelo: str | None = None

    def proponer(
        self, fragmentos: Sequence[FragmentoTexto], actores: Sequence[str], metricas: Sequence[str]
    ) -> list[PropuestaIA]:
        return []


def asistente() -> AsistenteIA:
    ruta = getattr(settings, "VETA_IA_PROPUESTAS", "") or ""
    if not ruta:
        return IaApagada()
    clase = import_string(ruta)
    return clase()  # type: ignore[no-any-return]
