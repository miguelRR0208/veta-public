"""Casos de uso de los respaldos (RT-09, ADR-032, IC-18).

- `respaldar`: copia cifrada de la base y, si se pide, de la carpeta privada (datos reales de actores, cierre
  de E8) y del volumen `bronce`; registra cada una en
  `operacion.respaldo` y en la bitácora, y borra del disco lo que sobra (7 diarios, 4 semanales, 2 manuales).
  Los automáticos no se repiten dentro de su ventana (el equipo pudo estar apagado y el planificador corre
  las vencidas al encender).
- `probar_restauracion`: restaura el último respaldo de la base en un clúster temporal y recorre el último
  del volumen `bronce`; compara con los conteos del respaldo y deja el resultado. Si algo no cuadra, avisa.
- `vigilar`: avisa una sola vez si el último respaldo de la base es viejo o si falta una prueba reciente.

Las fallas dejan un aviso y se vuelven a lanzar, para que la tarea quede como fallida.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from veta.plataforma.aplicacion import operacion as servicios
from veta.plataforma.dominio import respaldos as dominio
from veta.plataforma.dominio.respaldos import TIPO_BASE, TIPO_BRONCE, TIPO_PRIVADO
from veta.plataforma.puertos.respaldos import (
    ErrorRespaldo,
    RepositorioRespaldos,
    Respaldador,
    RespaldoNuevo,
)

OBJETO = "operacion.respaldo"


class Operacion:
    """Bitácora y avisos de plataforma; las pruebas la sustituyen por un falso."""

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        servicios.registrar_en_bitacora(accion, **datos)

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        servicios.emitir_aviso(tipo, mensaje, **datos)


@dataclass(frozen=True)
class ResultadoPrueba:
    correcta: bool
    diferencias: list[str]


def _avisar_falla(error: ErrorRespaldo, por_omision: str, prefijo: str, operacion: Operacion) -> None:
    operacion.emitir_aviso(error.tipo_aviso or por_omision, f"{prefijo}: {error}")


def respaldar(
    clase: str,
    *,
    ahora: datetime,
    carpeta: Path,
    respaldador: Respaldador,
    repo: RepositorioRespaldos,
    incluir_bronce: bool = False,
    incluir_privado: bool = False,
    usuario_id: int | None = None,
    operacion: Operacion | None = None,
) -> list[int]:
    """Devuelve los ids de los respaldos creados (vacío si ya había uno dentro de la ventana)."""
    operacion = operacion or Operacion()
    existentes = repo.todos()
    ultimo = max((r.momento for r in existentes if r.clase == clase and r.tipo == TIPO_BASE), default=None)
    if dominio.dentro_de_ventana(clase, ultimo, ahora):
        return []
    carpeta.mkdir(parents=True, exist_ok=True)
    tipos = (
        [TIPO_BASE] + ([TIPO_PRIVADO] if incluir_privado else []) + ([TIPO_BRONCE] if incluir_bronce else [])
    )
    hacer = {
        TIPO_BASE: respaldador.respaldar_base,
        TIPO_BRONCE: respaldador.respaldar_bronce,
        TIPO_PRIVADO: respaldador.respaldar_privado,
    }
    creados: list[int] = []
    for tipo in tipos:
        momento = ahora
        destino = carpeta / dominio.nombre_archivo(tipo, clase, momento)
        try:
            archivo = hacer[tipo](destino)
        except ErrorRespaldo as error:
            _avisar_falla(error, "tarea_fallida", f"El respaldo {clase} ({tipo}) falló", operacion)
            raise
        respaldo_id = repo.guardar(
            RespaldoNuevo(
                momento=momento,
                tipo=tipo,
                clase=clase,
                ruta=archivo.ruta.name,
                sha256=archivo.sha256,
                bytes=archivo.bytes,
                conteos=dict(archivo.conteos),
                creado_por=usuario_id,
            )
        )
        operacion.registrar_en_bitacora(
            "respaldo",
            objeto_tipo=OBJETO,
            objeto_id=respaldo_id,
            usuario_id=usuario_id,
            detalle={"tipo": tipo, "clase": clase, "bytes": archivo.bytes},
        )
        creados.append(respaldo_id)
    _rotar(carpeta, ahora, respaldador, repo)
    return creados


def _rotar(carpeta: Path, ahora: datetime, respaldador: Respaldador, repo: RepositorioRespaldos) -> None:
    todos = {r.id: r for r in repo.todos()}
    for respaldo_id in dominio.por_eliminar(todos.values()):
        respaldador.eliminar(carpeta / todos[respaldo_id].ruta)
        repo.marcar_eliminado(respaldo_id, ahora)


def _probar(
    tipo: str,
    carpeta: Path,
    ahora: datetime,
    respaldador: Respaldador,
    repo: RepositorioRespaldos,
    operacion: Operacion,
) -> list[str] | None:
    """Prueba el último respaldo del tipo; `None` si no hay ninguno en disco."""
    ultimo = dominio.ultimo_de(repo.todos(), tipo)
    if ultimo is None:
        return None
    try:
        leer = {
            TIPO_BASE: respaldador.restaurar_base,
            TIPO_BRONCE: respaldador.leer_bronce,
            TIPO_PRIVADO: respaldador.leer_privado,
        }
        obtenidos: Mapping[str, int] = leer[tipo](carpeta / ultimo.ruta)
    except ErrorRespaldo as error:
        repo.registrar_prueba(ultimo.id, ahora, False, {"error": str(error)})
        _avisar_falla(error, "respaldo_sin_prueba", f"La prueba del respaldo {ultimo.id} falló", operacion)
        raise
    faltas = dominio.diferencias(ultimo.conteos, obtenidos)
    detalle: dict[str, Any] = {
        "por_esquema": dominio.por_esquema(obtenidos) if tipo == TIPO_BASE else dict(obtenidos),
        "diferencias": faltas,
    }
    repo.registrar_prueba(ultimo.id, ahora, not faltas, detalle)
    operacion.registrar_en_bitacora(
        "restauracion",
        objeto_tipo=OBJETO,
        objeto_id=ultimo.id,
        detalle={"tipo": tipo, "correcta": not faltas, "diferencias": len(faltas)},
    )
    if faltas:
        operacion.emitir_aviso(
            "respaldo_sin_prueba",
            f"La restauración de prueba del respaldo {ultimo.id} ({tipo}) no cuadra: "
            + "; ".join(faltas[:5]),
            referencia_tipo=OBJETO,
            referencia_id=ultimo.id,
        )
    return faltas


def probar_restauracion(
    *,
    ahora: datetime,
    carpeta: Path,
    respaldador: Respaldador,
    repo: RepositorioRespaldos,
    operacion: Operacion | None = None,
    forzar: bool = False,
) -> ResultadoPrueba | None:
    """`None` si no hay respaldo de la base o si ya hubo una prueba correcta dentro de su ventana."""
    operacion = operacion or Operacion()
    if not forzar and dominio.dentro_de_ventana("prueba", repo.ultima_prueba_correcta(), ahora):
        return None
    base = _probar(TIPO_BASE, carpeta, ahora, respaldador, repo, operacion)
    if base is None:
        return None
    bronce = _probar(TIPO_BRONCE, carpeta, ahora, respaldador, repo, operacion) or []
    privado = _probar(TIPO_PRIVADO, carpeta, ahora, respaldador, repo, operacion) or []
    faltas = base + bronce + privado
    return ResultadoPrueba(not faltas, faltas)


def vigilar(*, ahora: datetime, repo: RepositorioRespaldos, operacion: Operacion | None = None) -> list[str]:
    """Avisos emitidos (cada tipo, una sola vez mientras siga abierto)."""
    operacion = operacion or Operacion()
    todos = repo.todos()
    bases = [r.momento for r in todos if r.tipo == TIPO_BASE]
    emitidos: list[str] = []
    ultimo = max(bases, default=None)
    if dominio.atrasado(ultimo, ahora) and not repo.hay_aviso_abierto("respaldo_atrasado"):
        cuando = f"el último es del {ultimo:%Y-%m-%d %H:%M}" if ultimo else "no hay ninguno"
        operacion.emitir_aviso(
            "respaldo_atrasado",
            f"El respaldo de la base tiene más de {dominio.HORAS_ATRASO} horas: {cuando}",
        )
        emitidos.append("respaldo_atrasado")
    vencida = dominio.prueba_vencida(repo.ultima_prueba_correcta(), min(bases, default=None), ahora)
    if vencida and not repo.hay_aviso_abierto("respaldo_sin_prueba"):
        operacion.emitir_aviso(
            "respaldo_sin_prueba",
            f"No hay una prueba de restauración correcta en los últimos {dominio.DIAS_PRUEBA} días",
        )
        emitidos.append("respaldo_sin_prueba")
    return emitidos
