"""Cuarentena de plata desde el panel (UI-11, decisión del 6 nov): corregir a mano o descartar.

- **Descartar**: la fila no pasa; queda el motivo, quién y cuándo (bitácora `cambio`).
- **Corregir a mano**: el operador cambia uno o más campos del registro original. La fila se vuelve a validar
  con las mismas reglas del procesador; si pasa, entra a la carga **vigente** de su versión con la marca
  `corregido_a_mano` (autor y valor original en la cuarentena y en la bitácora). Si no pasa, nada cambia y se
  devuelven las incidencias. Solo para procesadores que validan registros sueltos (`ProcesadorCorregible`);
  los demás se reprocesan desde bronce o se descartan.
- Una fila puede tener varias cuarentenas (una por regla que la detuvo): se resuelven juntas.

Al corregir se publica `plata.conjunto_validado` con una clave propia, para que los suscriptores se enteren.
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.procesar_version import EVENTO_CONJUNTO_VALIDADO, RegistroProcesadores
from veta.ingesta.dominio.reglas import Incidencia, resumir
from veta.ingesta.puertos.plata import ProcesadorCorregible, RepositorioPlata
from veta.plataforma.aplicacion import operacion as servicios

Transaccion = Callable[[], AbstractContextManager[Any]]
OBJETO = "plata.cuarentena"
MARCA = "corregido_a_mano"


class CuarentenaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class FilaEnCuarentena:
    ids: tuple[int, ...]  # las cuarentenas pendientes de la misma fila (una por regla)
    carga_id: int
    carga_vigente: bool
    version_id: int
    fila_origen: int | None
    registro: Mapping[str, Any]


class RepositorioCuarentena(Protocol):
    def fila(self, cuarentena_id: int) -> FilaEnCuarentena | None:
        """La fila de esa cuarentena con todas sus cuarentenas **pendientes** (o `None` si no hay)."""
        ...

    def resolver(
        self,
        ids: Sequence[int],
        *,
        estado: str,
        correccion: Mapping[str, str] | None,
        motivo: str,
        usuario_id: int | None,
        momento: datetime,
    ) -> None: ...

    def sumar_corregida(self, carga_id: int) -> None:
        """Una fila más cargada y una menos detenida; sin detenidas, la carga queda `completa`."""
        ...


class Operacion:
    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        servicios.registrar_en_bitacora(accion, **datos)


def _pendiente(cuarentena_id: int, repo: RepositorioCuarentena) -> FilaEnCuarentena:
    fila = repo.fila(cuarentena_id)
    if fila is None:
        raise CuarentenaInvalida("Esa fila ya no está pendiente en la cuarentena")
    return fila


def descartar(
    cuarentena_id: int,
    motivo: str,
    *,
    usuario_id: int | None,
    ahora: datetime,
    repo: RepositorioCuarentena,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> int:
    """Devuelve cuántas cuarentenas se resolvieron."""
    operacion = operacion or Operacion()
    if not motivo.strip():
        raise CuarentenaInvalida("Escribe el motivo para descartar")
    fila = _pendiente(cuarentena_id, repo)
    with transaccion():
        repo.resolver(
            fila.ids,
            estado="descartado",
            correccion=None,
            motivo=motivo.strip(),
            usuario_id=usuario_id,
            momento=ahora,
        )
        for i in fila.ids:
            operacion.registrar_en_bitacora(
                "cambio",
                objeto_tipo=OBJETO,
                objeto_id=i,
                usuario_id=usuario_id,
                detalle={"estado": "descartado", "version_id": fila.version_id, "fila": fila.fila_origen},
            )
    return len(fila.ids)


def corregir(
    cuarentena_id: int,
    correccion: Mapping[str, str],
    *,
    usuario_id: int | None,
    ahora: datetime,
    repo: RepositorioCuarentena,
    plata: RepositorioPlata,
    procesadores: RegistroProcesadores,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> list[Incidencia]:
    """Vacío = la fila pasó a plata. Con incidencias, la fila sigue en la cuarentena sin cambios."""
    operacion = operacion or Operacion()
    fila = _pendiente(cuarentena_id, repo)
    if fila.fila_origen is None:
        raise CuarentenaInvalida("La regla detuvo todo el archivo: se corrige en el origen y se reprocesa")
    if not fila.carga_vigente:
        raise CuarentenaInvalida("La carga de esa fila ya no es la vigente de su versión: descártala")
    ajenos = sorted(set(correccion) - set(fila.registro))
    if ajenos:
        raise CuarentenaInvalida(f"El registro no tiene esas columnas: {', '.join(ajenos)}")
    cambios = {k: str(v) for k, v in correccion.items() if str(v) != str(fila.registro.get(k, ""))}
    if not cambios:
        raise CuarentenaInvalida("No cambiaste ningún valor")
    version = plata.leer_version(fila.version_id)
    procesador = procesadores.obtener(version.conjunto)
    if not isinstance(procesador, ProcesadorCorregible):
        raise CuarentenaInvalida(
            "Este conjunto no admite corregir a mano: reprocesa la versión desde bronce o descarta la fila"
        )
    registro = {str(k): "" if v is None else str(v) for k, v in fila.registro.items()} | cambios
    lote = procesador.leer_registros({fila.fila_origen: registro})
    veredicto = resumir(lote.incidencias)
    if veredicto.archivo_detenido or veredicto.filas_detenidas:
        return list(lote.incidencias)
    if not lote.filas:
        raise CuarentenaInvalida("Con esa corrección la fila no es de las entidades que carga VETA")

    originales = {k: fila.registro.get(k) for k in cambios}
    with transaccion():
        ids_fila = procesador.guardar(fila.version_id, fila.carga_id, lote.filas)
        tabla = lote.filas[0].tabla or procesador.tabla
        detalle_marca = f"Corregido a mano (cuarentena {fila.ids[0]}); valor original: {originales}"
        for fila_id in ids_fila.values():
            plata.marcar(fila.carga_id, tabla, fila_id, None, MARCA, detalle_marca)
        for (n, columna), tipos in veredicto.marcas.items():
            if n in ids_fila:
                for tipo in tipos:
                    plata.marcar(fila.carga_id, tabla, ids_fila[n], columna, tipo, tipo)
        repo.resolver(
            fila.ids, estado="corregido", correccion=cambios, motivo="", usuario_id=usuario_id, momento=ahora
        )
        repo.sumar_corregida(fila.carga_id)
        for i in fila.ids:
            operacion.registrar_en_bitacora(
                "cambio",
                objeto_tipo=OBJETO,
                objeto_id=i,
                usuario_id=usuario_id,
                detalle={"estado": "corregido", "antes": originales, "despues": cambios},
            )
        operacion.publicar(
            EventoDominio(
                EVENTO_CONJUNTO_VALIDADO,
                {
                    "version_id": fila.version_id,
                    "carga_id": fila.carga_id,
                    "conjunto_id": version.conjunto_id,
                    "estado": "corregida",
                },
                f"carga:{fila.carga_id}:cuarentena:{fila.ids[0]}",
            )
        )
    return []
