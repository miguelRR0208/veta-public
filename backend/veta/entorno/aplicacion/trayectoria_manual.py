"""Casos de uso de la trayectoria capturada a mano (IC-06), sus pistas y la consistencia con el registro
(E8, sesión 5; RF-M3-14 puntos 3 y 4, RF-M3-16).

- `registrar`: un registro con fuente oficial (verificado) o una pista ligada a su afirmación (por verificar
  fuente). Cada alta es una versión del conjunto «Captura de trayectoria» con su manifiesto (RT-02).
- `poner_fuente`: completa una pista capturada en VETA con su fuente oficial; pasa a verificado.
- `contrastar` y `posturas`: validan lo que el operador marcó (una afirmación contra registros del mismo
  actor, o dos afirmaciones del mismo actor) y publican `discurso.inconsistencia_marcada` con los hechos;
  `hallazgos` crea el borrador en las campañas activas de quien marcó (las dependencias entre módulos van en
  un solo sentido). Contrastar también liga la afirmación con los registros como «la contradice»
  (`oro.trayectoria_afirmacion`).
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.entorno.aplicacion.captura import EstadoNoPermitido, NoEncontrado
from veta.entorno.dominio import trayectoria_manual as reglas
from veta.entorno.dominio.trayectoria_manual import CapturaInvalida, CatalogosTrayectoria, EntradaTrayectoria
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

FUENTE = "F-40"
CONJUNTO = "Captura de trayectoria"
EVENTO_MARCA = "discurso.inconsistencia_marcada"


@dataclass(frozen=True)
class DichoLeido:
    afirmacion_id: str
    pk: int
    actor_id: int
    actor: str
    fecha: date
    texto: str
    verificado: bool


@dataclass(frozen=True)
class RegistroLeido:
    registro_id: str
    pk: int
    actor_id: int
    fecha: date
    tipo: str
    descripcion: str
    sentido_voto: str | None
    verificado: bool
    de_veta: bool  # capturado a mano en VETA (se le puede poner fuente)


class RepositorioTrayectoriaManual(Protocol):
    def catalogos(self) -> CatalogosTrayectoria: ...
    def afirmacion_existe(self, afirmacion_id: str) -> bool: ...
    def ids_de(self, actor: str) -> list[str]: ...
    def crear(
        self, registro_id: str, e: EntradaTrayectoria, estado: str, version_id: int, usuario_id: int | None
    ) -> None: ...
    def registro(self, registro_id: str) -> RegistroLeido | None: ...
    def fijar_fuente(self, registro_id: str, url: str, version_id: int, usuario_id: int | None) -> None: ...
    def dichos(self, afirmacion_ids: Sequence[str]) -> list[DichoLeido]: ...
    def registros(self, registro_ids: Sequence[str]) -> list[RegistroLeido]: ...
    def ligar_contradice(
        self, afirmacion_id: str, registro_ids: Sequence[str], usuario_id: int | None
    ) -> None: ...


def _bitacora(accion: str, paso: str, usuario_id: int | None, detalle: dict[str, object]) -> None:
    operacion.registrar_en_bitacora(
        accion, objeto_tipo="oro.trayectoria", usuario_id=usuario_id, detalle={"paso": paso, **detalle}
    )


def _version(nombre: str, datos: dict[str, object], ficha: dict[str, object], obtenido_por: str) -> int:
    datos = {**datos, "registrado_en": datetime.now(UTC).isoformat()}
    contenido = json.dumps(datos, ensure_ascii=False, indent=1, default=str).encode()
    return red.registrar_corrida(FUENTE, CONJUNTO, nombre, contenido, obtenido_por=obtenido_por, ficha=ficha)


def registrar(
    repo: RepositorioTrayectoriaManual,
    entrada: EntradaTrayectoria,
    *,
    usuario_id: int | None,
    obtenido_por: str,
    hoy: date,
) -> str:
    existe = bool(entrada.pista_de) and repo.afirmacion_existe(entrada.pista_de or "")
    errores = reglas.evaluar(entrada, repo.catalogos(), hoy=hoy, afirmacion_existe=existe)
    if errores:
        raise CapturaInvalida(errores)
    registro_id = reglas.siguiente_id(entrada.actor, repo.ids_de(entrada.actor))
    estado = reglas.estado(entrada)
    version = _version(
        f"trayectoria-{registro_id}.json",
        {"registro_id": registro_id, "estado": estado, **asdict(entrada)},
        {"registro_id": registro_id, "pista": entrada.es_pista},
        obtenido_por,
    )
    repo.crear(registro_id, entrada, estado, version, usuario_id)
    _bitacora("alta", "trayectoria_capturada", usuario_id, {"registro_id": registro_id, "estado": estado})
    return registro_id


def poner_fuente(
    repo: RepositorioTrayectoriaManual,
    registro_id: str,
    url: str,
    *,
    usuario_id: int | None,
    obtenido_por: str,
) -> None:
    r = repo.registro(registro_id)
    if r is None:
        raise NoEncontrado(f"El registro «{registro_id}» no existe")
    if not r.de_veta:
        raise EstadoNoPermitido(f"«{registro_id}» no se capturó en VETA: su fuente viene de su origen")
    if r.verificado:
        raise EstadoNoPermitido(f"«{registro_id}» ya tiene su fuente oficial")
    if errores := reglas.validar_fuente(url):
        raise CapturaInvalida(errores)
    version = _version(
        f"fuente-{registro_id}.json", {"registro_id": registro_id, "fuente_oficial_url": url.strip()},
        {"registro_id": registro_id, "accion": "fuente"}, obtenido_por,
    )  # fmt: skip
    repo.fijar_fuente(registro_id, url.strip(), version, usuario_id)
    _bitacora("cambio", "trayectoria_con_fuente", usuario_id, {"registro_id": registro_id})


def _carga(x: DichoLeido | RegistroLeido) -> dict[str, object]:
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in asdict(x).items()}


def _publicar(
    tipo: str, dichos: Sequence[DichoLeido], regs: Sequence[RegistroLeido], usuario_id: int | None
) -> None:
    claves = ":".join([*(d.afirmacion_id for d in dichos), *(r.registro_id for r in regs)])
    carga = {
        "tipo": tipo,
        "usuario_id": usuario_id,
        "dichos": [_carga(d) for d in dichos],
        "registros": [_carga(r) for r in regs],
    }
    operacion.publicar(EventoDominio(EVENTO_MARCA, carga, f"{EVENTO_MARCA}:{tipo}:{usuario_id}:{claves}"))


def posturas(
    repo: RepositorioTrayectoriaManual, afirmacion_ids: Sequence[str], *, usuario_id: int | None
) -> tuple[DichoLeido, DichoLeido]:
    ids = list(dict.fromkeys(afirmacion_ids))
    if len(ids) != 2:
        raise CapturaInvalida(["elige exactamente dos afirmaciones"])
    dichos = repo.dichos(ids)
    if len(dichos) != 2:
        raise NoEncontrado("Alguna afirmación no existe o no está vigente")
    a, b = dichos
    if a.actor_id != b.actor_id:
        raise CapturaInvalida(["las dos afirmaciones deben ser del mismo actor"])
    a, b = sorted((a, b), key=lambda d: d.afirmacion_id)
    _publicar("posturas", (a, b), (), usuario_id)
    _bitacora("cambio", "posturas_marcadas", usuario_id, {"afirmaciones": [a.afirmacion_id, b.afirmacion_id]})
    return a, b


def contrastar(
    repo: RepositorioTrayectoriaManual,
    afirmacion_id: str,
    registro_ids: Sequence[str],
    *,
    usuario_id: int | None,
) -> tuple[DichoLeido, list[RegistroLeido]]:
    dichos = repo.dichos([afirmacion_id])
    if not dichos:
        raise NoEncontrado(f"La afirmación «{afirmacion_id}» no existe o no está vigente")
    regs = repo.registros(list(dict.fromkeys(registro_ids)))
    if not regs:
        raise CapturaInvalida(["elige al menos un registro de la trayectoria"])
    d = dichos[0]
    if any(r.actor_id != d.actor_id for r in regs):
        raise CapturaInvalida(["los registros deben ser del mismo actor que la afirmación"])
    repo.ligar_contradice(afirmacion_id, [r.registro_id for r in regs], usuario_id)
    _publicar("registro", (d,), regs, usuario_id)
    _bitacora(
        "cambio", "trayectoria_contradice", usuario_id,
        {"afirmacion_id": afirmacion_id, "registros": [r.registro_id for r in regs]},
    )  # fmt: skip
    return d, regs
