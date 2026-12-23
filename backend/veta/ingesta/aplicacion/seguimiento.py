"""Casos de uso de los mecanismos asistidos M-03 y M-07 (E6, sesión 3; IC-03, IC-07, IC-18).

- `al_registrar_version`: cada versión nueva de bronce cierra lo que la esperaba. Si su conjunto tenía una
  descarga asistida pendiente (M-03), queda `recibida` con la versión; si el conjunto es de M-07 y tiene una
  solicitud abierta, la más antigua queda `respondida` con la versión de su respuesta. Cada cierre va a la
  bitácora.
- `revisar_solicitudes`: cada día. Avisa (`transparencia_por_vencer`) una sola vez por fecha límite cuando
  faltan los días hábiles del plazo `aviso` o menos, o si ya venció.
- `fecha_limite`: la del plazo `respuesta` (o `respuesta` + `prorroga`) en días hábiles, si el operador ya los
  configuró; `None` si no (entonces la fecha límite se escribe a mano: no se supone la ley).
"""

from datetime import date
from typing import Any

from veta.ingesta.dominio import transparencia as tr
from veta.ingesta.puertos.seguimiento import RepositorioSeguimiento
from veta.plataforma.aplicacion import operacion as servicios


class Operacion:
    """Bitácora y avisos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        servicios.registrar_en_bitacora(accion, **datos)

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        servicios.emitir_aviso(tipo, mensaje, **datos)


def al_registrar_version(
    version_id: int, conjunto_id: int, *, repo: RepositorioSeguimiento, operacion: Operacion | None = None
) -> list[str]:
    """Cierra lo que esperaba la versión; devuelve qué se cerró (`descarga_asistida`, `solicitud`)."""
    operacion = operacion or Operacion()
    cerrado: list[str] = []
    descarga = repo.cerrar_descarga_asistida(conjunto_id, version_id)
    if descarga is not None:
        cerrado.append("descarga_asistida")
        operacion.registrar_en_bitacora(
            "cambio",
            objeto_tipo="bronce.descarga_asistida",
            objeto_id=descarga,
            detalle={"estado": "recibida", "version_id": version_id},
        )
    if repo.mecanismo_del_conjunto(conjunto_id) == "M-07":
        solicitud = repo.cerrar_solicitud(conjunto_id, version_id)
        if solicitud is not None:
            cerrado.append("solicitud")
            operacion.registrar_en_bitacora(
                "cambio",
                objeto_tipo="bronce.solicitud_transparencia",
                objeto_id=solicitud,
                detalle={"estado": "respondida", "version_id": version_id},
            )
    return cerrado


def fecha_limite(fecha_envio: date, *, repo: RepositorioSeguimiento, prorroga: bool = False) -> date | None:
    plazos = repo.plazos()
    if tr.PLAZO_RESPUESTA not in plazos or (prorroga and tr.PLAZO_PRORROGA not in plazos):
        return None
    dias = plazos[tr.PLAZO_RESPUESTA] + (plazos[tr.PLAZO_PRORROGA] if prorroga else 0)
    return tr.sumar_dias_habiles(fecha_envio, dias, repo.dias_inhabiles())


def revisar_solicitudes(
    hoy: date, *, repo: RepositorioSeguimiento, operacion: Operacion | None = None
) -> int:
    """Avisos de solicitudes por vencer; devuelve cuántos se emitieron."""
    operacion = operacion or Operacion()
    aviso = repo.plazos().get(tr.PLAZO_AVISO)
    if aviso is None:
        return 0
    inhabiles = repo.dias_inhabiles()
    emitidos = 0
    for s in repo.solicitudes_abiertas():
        if s.avisada_en is not None or not tr.por_vencer(hoy, s.fecha_limite, aviso, inhabiles):
            continue
        restantes = tr.dias_habiles_entre(hoy, s.fecha_limite, inhabiles)
        cuando = "venció" if hoy > s.fecha_limite else f"vence en {restantes} días hábiles"
        operacion.emitir_aviso(
            "transparencia_por_vencer",
            f"La solicitud {s.folio} ({s.dependencia}) {cuando}: {s.fecha_limite.isoformat()}",
            referencia_tipo="bronce.solicitud_transparencia",
            referencia_id=s.id,
        )
        repo.marcar_avisada(s.id, hoy)
        emitidos += 1
    return emitidos
