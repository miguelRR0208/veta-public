"""Casos de uso de la captura de encuestas (M-06, estudios en PDF M-05) y de la bandeja de posibles encuestas
(E8, sesión 4; RF-M3-07, HU-16).

- **Registrar** una encuesta publicada por otros (R10) con su ficha y sus resultados. Cada captura o
  corrección es una versión del conjunto «Captura de encuestas» con su manifiesto en bronce (RT-02) y publica
  `discurso.encuestas_actualizadas`: se refresca `lectura.serie_encuesta` y corren las reglas del discurso
  (candidato contra partido).
- **Corregir o retirar** solo lo capturado en VETA. Lo del paquete no se reescribe: de sus encuestas solo se
  anota lo que el paquete no trae (coincidencia con la fuente primaria, registro confirmado con su evidencia y
  el estudio en PDF); el registro anotado en VETA queda protegido de un paquete nuevo.
- **Estudio en PDF:** se guarda en bronce por su huella y su texto se lee por página para transcribir a mano
  (R7). Sin lectura automática de tablas (decisión del 10 nov; las propuestas automáticas van en la sesión 6).
- **Bandeja de posibles encuestas:** el detector marca las notas de plata que parecen difundir una encuesta;
  el operador la captura, la liga a una encuesta ya registrada o la descarta con motivo.

El llamador abre la transacción (el adaptador de la API): lo guardado y su evento quedan juntos.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.entorno.aplicacion.captura import EstadoNoPermitido, NoEncontrado
from veta.entorno.dominio import captura_encuestas as reglas
from veta.entorno.dominio.captura_encuestas import (
    CapturaInvalida,
    EncuestaConocida,
    EntradaFicha,
    EntradaResultado,
    ReglasDeteccion,
)
from veta.entorno.puertos.encuestas import (
    Estudio,
    PosibleLeida,
    PosibleNueva,
    RepositorioEncuestas,
)
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

FUENTE = "F-40"
CONJUNTO = "Captura de encuestas"
EVENTO = "discurso.encuestas_actualizadas"
ESTADOS_POSIBLE = ("pendiente", "capturada", "ya_registrada", "descartada")
PDF = b"%PDF-"

LeerPaginas = Callable[[bytes], list[str]]


@dataclass(frozen=True)
class Registro:
    encuesta_id: str
    version_id: int
    avisos: tuple[str, ...]


@dataclass(frozen=True)
class PosibleConSugerencias:
    posible: PosibleLeida
    misma_encuesta: tuple[str, ...]  # encuestas ya registradas que podrían ser la de la nota


def _json(x: Any) -> Any:
    if isinstance(x, date | datetime):
        return x.isoformat()
    return str(x)


def _manifiesto(
    clave: str, ficha: EntradaFicha, resultados: Sequence[EntradaResultado], **otros: Any
) -> bytes:
    datos = {
        "encuesta_id": clave,
        "registrado_en": datetime.now(UTC).isoformat(),  # dos capturas iguales son dos versiones
        "ficha": asdict(ficha),
        "resultados": [asdict(r) for r in resultados],
        **otros,
    }
    return json.dumps(datos, ensure_ascii=False, indent=1, default=_json).encode()


def _version(nombre: str, contenido: bytes, ficha: Mapping[str, object], obtenido_por: str) -> int:
    return red.registrar_corrida(FUENTE, CONJUNTO, nombre, contenido, obtenido_por=obtenido_por, ficha=ficha)


def _publicar(clave: str, que: str, marca: object) -> None:
    """Refresca la serie y corre las reglas del discurso. La clave de idempotencia lleva la versión (o el
    momento, en una anotación): dos capturas distintas nunca se confunden."""
    operacion.publicar(
        EventoDominio(EVENTO, {"encuesta_id": clave, "que": que}, f"{EVENTO}:{clave}:{que}:{marca}")
    )


def _bitacora(accion: str, paso: str, usuario_id: int | None, detalle: dict[str, object]) -> None:
    operacion.registrar_en_bitacora(
        accion, objeto_tipo="oro.encuesta", usuario_id=usuario_id, detalle={"paso": paso, **detalle}
    )


def _encuesta(repo: RepositorioEncuestas, clave: str) -> Any:
    for e in repo.encuestas():
        if e.clave == clave:
            return e
    raise NoEncontrado(f"La encuesta «{clave}» no existe")


def _validar(
    repo: RepositorioEncuestas,
    ficha: EntradaFicha,
    resultados: Sequence[EntradaResultado],
    escenarios_nuevos: Mapping[str, str],
    hoy: date,
) -> tuple[tuple[str, ...], date | None]:
    previos: list[str] = []
    fecha_nota = None
    if ficha.documento:
        fecha_nota = repo.fecha_documento(ficha.documento)
        if fecha_nota is None:
            previos.append(f"documento: la nota «{ficha.documento}» no está en VETA")
    catalogos = repo.catalogos()
    previos += reglas.errores_escenarios_nuevos(escenarios_nuevos, catalogos.escenarios)
    avisos = reglas.validar(
        ficha, resultados, catalogos, hoy=hoy, escenarios_nuevos=escenarios_nuevos, errores_previos=previos
    )
    return avisos, fecha_nota


def registrar(
    repo: RepositorioEncuestas,
    ficha: EntradaFicha,
    resultados: Sequence[EntradaResultado],
    *,
    escenarios_nuevos: Mapping[str, str] | None = None,
    posible_id: int | None = None,
    usuario_id: int | None,
    obtenido_por: str,
    hoy: date,
) -> Registro:
    escenarios_nuevos = escenarios_nuevos or {}
    posible = None
    if posible_id is not None:
        posible = repo.posible(posible_id)
        if posible is None:
            raise NoEncontrado(f"La posible encuesta {posible_id} no existe")
        if posible.estado != "pendiente":
            raise EstadoNoPermitido(f"La posible encuesta {posible_id} ya está «{posible.estado}»")
    avisos, fecha_nota = _validar(repo, ficha, resultados, escenarios_nuevos, hoy)
    fecha = reglas.fecha_de_referencia(ficha, fecha_nota, hoy)
    clave = reglas.clave_encuesta(ficha.casa, fecha, (e.clave for e in repo.encuestas()))
    ids = reglas.ids_resultados(clave, resultados, {})
    version = _version(
        f"encuesta-{clave}.json",
        _manifiesto(clave, ficha, resultados, escenarios_nuevos=escenarios_nuevos, avisos=list(avisos)),
        {"encuesta_id": clave, "resultados": len(resultados), "accion": "alta"},
        obtenido_por,
    )
    repo.guardar(clave, ficha, resultados, ids, escenarios_nuevos, version, usuario_id)
    ligada = (
        posible_id
        if posible_id is not None
        else (repo.posible_pendiente_de(ficha.documento) if ficha.documento else None)
    )
    if ligada is not None:
        repo.resolver_posible(ligada, "capturada", clave, "", usuario_id)
    _publicar(clave, "alta", version)
    _bitacora(
        "alta",
        "encuesta_capturada",
        usuario_id,
        {"encuesta_id": clave, "version": version, "avisos": list(avisos)},
    )
    return Registro(clave, version, avisos)


def corregir(
    repo: RepositorioEncuestas,
    clave: str,
    ficha: EntradaFicha,
    resultados: Sequence[EntradaResultado],
    *,
    escenarios_nuevos: Mapping[str, str] | None = None,
    usuario_id: int | None,
    obtenido_por: str,
    hoy: date,
) -> Registro:
    e = _encuesta(repo, clave)
    if e.origen != "veta":
        raise EstadoNoPermitido(
            f"«{clave}» llegó en el paquete: sus hechos no se corrigen en VETA (solo sus anotaciones)"
        )
    if not e.vigente:
        raise EstadoNoPermitido(f"«{clave}» está retirada")
    escenarios_nuevos = escenarios_nuevos or {}
    avisos, _ = _validar(repo, ficha, resultados, escenarios_nuevos, hoy)
    ids = reglas.ids_resultados(clave, resultados, repo.resultados_previos(clave))
    version = _version(
        f"encuesta-{clave}.json",
        _manifiesto(clave, ficha, resultados, escenarios_nuevos=escenarios_nuevos, avisos=list(avisos)),
        {"encuesta_id": clave, "resultados": len(resultados), "accion": "correccion"},
        obtenido_por,
    )
    repo.guardar(clave, ficha, resultados, ids, escenarios_nuevos, version, usuario_id)
    _publicar(clave, "correccion", version)
    _bitacora("cambio", "encuesta_corregida", usuario_id, {"encuesta_id": clave, "version": version})
    return Registro(clave, version, avisos)


def retirar(
    repo: RepositorioEncuestas, clave: str, motivo: str, *, usuario_id: int | None, obtenido_por: str
) -> int:
    e = _encuesta(repo, clave)
    if e.origen != "veta":
        raise EstadoNoPermitido(f"«{clave}» llegó en el paquete: la retira un paquete nuevo, no VETA")
    if not e.vigente:
        raise EstadoNoPermitido(f"«{clave}» ya está retirada")
    if not motivo.strip():
        raise CapturaInvalida(["motivo: di por qué se retira"])
    contenido = json.dumps(
        {"encuesta_id": clave, "retiro": motivo, "registrado_en": datetime.now(UTC).isoformat()},
        ensure_ascii=False,
    ).encode()
    version = _version(
        f"retiro-{clave}.json", contenido, {"encuesta_id": clave, "accion": "retiro"}, obtenido_por
    )
    repo.retirar(clave, version, usuario_id)
    _publicar(clave, "retiro", version)
    _bitacora(
        "baja", "encuesta_retirada", usuario_id, {"encuesta_id": clave, "version": version, "motivo": motivo}
    )
    return version


def anotar(
    repo: RepositorioEncuestas,
    clave: str,
    *,
    coincide_medio: str | None,
    registrada_ante: str | None,
    registro_evidencia: str | None,
    usuario_id: int | None,
) -> None:
    """Lo que VETA anota en cualquier encuesta (también las del paquete): el registro confirmado a mano (el
    sitio del IEEZ no se automatiza) con su evidencia y si el medio coincide con la fuente primaria."""
    _encuesta(repo, clave)
    cat = repo.catalogos()
    errores: list[str] = []
    if coincide_medio is not None and coincide_medio not in cat.coincidencias:
        errores.append(f"coincide_medio: «{coincide_medio}» no está en el catálogo")
    if registrada_ante is not None:
        if registrada_ante not in cat.registros:
            errores.append(f"registrada_ante: «{registrada_ante}» no está en el catálogo")
        elif registrada_ante in reglas.REGISTROS_CON_EVIDENCIA and not (registro_evidencia or "").strip():
            errores.append("registro_evidencia: para marcarla registrada hace falta la evidencia")
    if errores:
        raise CapturaInvalida(errores)
    repo.anotar(
        clave,
        coincide_medio=coincide_medio,
        registrada_ante=registrada_ante,
        registro_evidencia=registro_evidencia,
        usuario_id=usuario_id,
    )
    _publicar(clave, "anotacion", datetime.now().isoformat())
    _bitacora(
        "cambio",
        "encuesta_anotada",
        usuario_id,
        {"encuesta_id": clave, "coincide_medio": coincide_medio, "registrada_ante": registrada_ante},
    )


def adjuntar_estudio(
    repo: RepositorioEncuestas,
    clave: str,
    nombre: str,
    contenido: bytes,
    *,
    leer_paginas: LeerPaginas,
    max_mb: int,
    usuario_id: int | None,
) -> Estudio:
    _encuesta(repo, clave)
    if not contenido.startswith(PDF):
        raise CapturaInvalida(["estudio: el archivo no es un PDF"])
    if len(contenido) > max_mb * 1024 * 1024:
        raise CapturaInvalida([f"estudio: pasa de {max_mb} MB"])
    paginas = leer_paginas(contenido)
    guardado = red.guardar_original(nombre, contenido)
    estudio = Estudio(nombre, guardado.ruta, guardado.sha256, len(paginas))
    repo.adjuntar_estudio(clave, estudio, usuario_id)
    _bitacora(
        "alta",
        "estudio_adjunto",
        usuario_id,
        {"encuesta_id": clave, "sha256": guardado.sha256, "paginas": len(paginas)},
    )
    return estudio


def paginas_estudio(
    repo: RepositorioEncuestas, clave: str, *, leer_paginas: LeerPaginas, leer: Callable[[str], bytes]
) -> tuple[Estudio, list[str]]:
    _encuesta(repo, clave)
    estudio = repo.estudio(clave)
    if estudio is None:
        raise NoEncontrado(f"«{clave}» no tiene estudio en PDF")
    return estudio, leer_paginas(leer(estudio.ruta))


# ---------------------------------------------------------------------------------------------- bandeja


def detectar_posibles(repo: RepositorioEncuestas, reglas_deteccion: ReglasDeteccion) -> int:
    """Pasa por el detector los textos de plata que aún no se revisaron. Idempotente."""
    casas = repo.casas()
    nuevas: list[PosibleNueva] = []
    for t in repo.por_revisar():
        d = reglas.detectar(t.texto, casas, reglas_deteccion)
        if d is not None:
            nuevas.append(PosibleNueva(t.texto_id, d, t.encuesta))
    return repo.guardar_posibles(nuevas)


def _conocidas(repo: RepositorioEncuestas) -> list[EncuestaConocida]:
    casas = repo.casas()
    return [
        EncuestaConocida(e.clave, reglas.casa_de(e.casa, casas), e.fecha)
        for e in repo.encuestas()
        if e.vigente
    ]


def bandeja(
    repo: RepositorioEncuestas, reglas_deteccion: ReglasDeteccion, estado: str | None = "pendiente"
) -> list[PosibleConSugerencias]:
    if estado is not None and estado not in ESTADOS_POSIBLE:
        raise CapturaInvalida([f"estado: «{estado}» no existe"])
    conocidas = _conocidas(repo)
    return [
        PosibleConSugerencias(
            p, tuple(reglas.misma_encuesta(p.casas, p.fecha, conocidas, reglas_deteccion.ventana_dias))
        )
        for p in repo.posibles(estado)
    ]


def resolver(
    repo: RepositorioEncuestas,
    posible_id: int,
    accion: str,
    *,
    encuesta: str | None,
    motivo: str,
    usuario_id: int | None,
) -> None:
    p = repo.posible(posible_id)
    if p is None:
        raise NoEncontrado(f"La posible encuesta {posible_id} no existe")
    if accion == "reabrir":
        if p.estado != "descartada":
            raise EstadoNoPermitido("Solo se reabre una nota descartada")
        repo.resolver_posible(posible_id, "pendiente", None, "", usuario_id)
        return
    if p.estado != "pendiente":
        raise EstadoNoPermitido(f"La posible encuesta {posible_id} ya está «{p.estado}»")
    if accion == "descartar":
        if not motivo.strip():
            raise CapturaInvalida(["motivo: di por qué se descarta"])
        repo.resolver_posible(posible_id, "descartada", None, motivo.strip(), usuario_id)
    elif accion == "ya_registrada":
        if not encuesta:
            raise CapturaInvalida(["encuesta: elige la encuesta ya registrada"])
        _encuesta(repo, encuesta)
        repo.resolver_posible(posible_id, "ya_registrada", encuesta, "", usuario_id)
    else:
        raise CapturaInvalida([f"accion: «{accion}» no existe (descartar, ya_registrada o reabrir)"])
    _bitacora(
        "revision", f"posible_{accion}", usuario_id, {"posible_id": posible_id, "encuesta_id": encuesta}
    )
