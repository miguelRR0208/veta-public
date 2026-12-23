"""Casos de uso de la extracción de un lote por archivo (C-61, 10 dic 2026; ADR-052).

Sustituye al paquete del prototipo como vía de entrada del discurso (el prototipo queda como evidencia):

1. **Exportar el lote** (`exportar_lote`): un ZIP con el texto numerado del lote (los nombres por revisar,
   tapados), las instrucciones de extracción, referencias de apoyo (municipios, asuntos usados, indicadores)
   y,
   en `paquete/`, la plantilla del contrato 1.4 con los documentos, textos y catálogos de VETA. Solo lee; deja
   bitácora.
2. **Importar la extracción** (`importar_extraccion`): del ZIP subido toma solo las cuatro tablas del lote y,
   del
   manifiesto, el modelo y los documentos leídos sin nada que registrar. Revisa que sean de ese lote,
   **rearma el
   paquete desde la base** (manifiesto, documentos, textos y catálogos de VETA, sin `retirar`), lo registra
   como
   versión nueva del conjunto del discurso y lo importa en la misma petición con el importador de siempre
   (citas,
   catálogos, anonimización, versiones, evento `discurso.documentos_importados`). Después liga las filas al
   lote y,
   si la carga quedó **completa**, marca los documentos (capturado o, si se declaró, sin afirmaciones) y
   termina el
   lote cuando ya no queda ninguno pendiente. Una carga parcial no marca nada.

Lo que propone un asistente de IA no se distingue en pantalla (decisión del usuario, 10 dic 2026); si el
manifiesto nombra un modelo, la importación queda en `operacion.uso_ia` (R7, RT-12). Todo queda en la
bitácora.
"""

import csv
import io
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from veta.entorno.dominio import extraccion_lote as reglas
from veta.entorno.puertos.extraccion import LoteExportable, RepositorioExtraccion
from veta.plataforma.aplicacion import operacion

INSTRUCCIONES = "instrucciones_extraccion.md"
PROCESO_IA = "extraccion_lote"
ESTADOS_ABIERTOS = ("pendiente", "en_captura")


class ResultadoCarga(Protocol):
    @property
    def estado(self) -> str: ...
    @property
    def filas_leidas(self) -> int: ...
    @property
    def filas_cargadas(self) -> int: ...
    @property
    def filas_detenidas(self) -> int: ...


@dataclass(frozen=True)
class ResultadoExtraccion:
    lote_id: str
    version_id: int
    estado_carga: str  # completa, parcial o detenida
    filas_leidas: int
    filas_cargadas: int
    filas_detenidas: int
    capturados: int
    sin_afirmaciones: int
    pendientes: int
    terminado: bool
    avisos: list[str] = field(default_factory=list)


class LoteInexistente(LookupError):
    pass


# ------------------------------------------------------------------------------------------------ plantilla


def _csv(columnas: Sequence[str], filas: Sequence[Mapping[str, Any]]) -> bytes:
    salida = io.StringIO()
    w = csv.DictWriter(salida, fieldnames=list(columnas), lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(filas)
    return ("﻿" + salida.getvalue()).encode("utf-8")


def _paquete(
    repo: RepositorioExtraccion,
    lote: LoteExportable,
    ahora: datetime,
    *,
    modelo: str = "",
    sin_registros: Sequence[str] = (),
    tablas_llenas: Mapping[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Los miembros del paquete del lote armados desde la base; `tablas_llenas` sustituye las tablas del
    lote."""
    docs = [d.doc_id for d in lote.documentos]
    miembros: dict[str, bytes] = {
        "manifiesto.json": reglas.manifiesto(
            lote.lote_id,
            docs,
            ahora.isoformat(timespec="microseconds"),  # cada paquete rearmado es único (bronce no repite)
            modelo=modelo,
            sin_registros=sin_registros,
        ).encode("utf-8")
    }
    documentos = [
        {
            "doc_id": d.doc_id,
            "tipo": d.tipo,
            "medio": d.medio,
            "medio_propio": "si" if d.medio_propio else "no",
            "formato": d.formato,
            "fecha": d.fecha.isoformat(),
            "titulo": d.titulo,
            "url": d.url,
            "actor_principal": d.actor_principal,
            "notas": f"lote {lote.lote_id} (VETA)",
        }
        for d in lote.documentos
    ]
    for miembro, encabezado in reglas.COLUMNAS_PLANTILLA.items():
        filas = documentos if miembro == "tablas/documentos.csv" else []
        miembros[miembro] = _csv(encabezado, filas)
    miembros.update(tablas_llenas or {})
    for d in lote.documentos:
        miembros[f"textos/{d.doc_id}.txt"] = (
            "\n".join(f"[{loc}] {texto}" for loc, texto in d.fragmentos) + "\n"
        ).encode("utf-8")
    for miembro, filas in repo.catalogos().items():
        miembros[miembro] = _csv(list(filas[0].keys()) if filas else [], filas)
    return miembros


def _zip(miembros: Mapping[str, bytes]) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    return memoria.getvalue()


# ------------------------------------------------------------------------------------------------ exportar


def _texto_lote(lote: LoteExportable) -> str:
    bloques = []
    palabras = 0
    for d in lote.documentos:
        lineas = [
            f"=== DOC {d.doc_id} | {d.formato} | medio: {d.medio} | "
            f"propio: {'si' if d.medio_propio else 'no'} | fecha: {d.fecha.isoformat()} | url: {d.url} ==="
        ]
        for loc, texto in d.fragmentos:
            lineas.append(f"TITULAR: {texto}" if loc == "titular" else f"[{loc}] {texto}")
            palabras += len(texto.split())
        bloques.append("\n".join(lineas))
    encabezado = (
        f"# LOTE {lote.lote_id} | exportado de VETA (base maestra) | documentos: {len(lote.documentos)} | "
        f"palabras: {palabras:,}\n# Instrucciones: {INSTRUCCIONES} · ids con prefijo "
        f"«{reglas.prefijo(lote.lote_id)}»\n"
    )
    return encabezado + "\n\n".join(bloques) + "\n"


def _leeme(lote: LoteExportable) -> str:
    p = reglas.prefijo(lote.lote_id)
    return (
        f"Lote {lote.lote_id} exportado de VETA para extraer el discurso por archivo (C-61).\n\n"
        f"1. Lee {lote.lote_id}.txt con {INSTRUCCIONES} (y referencia/ para municipios, asuntos e "
        f"indicadores).\n"
        f"   Los tramos {reglas.TAPADO} son posibles nombres de personas del público: no los reconstruyas "
        f"(R5).\n"
        "2. Llena en paquete/tablas/ las tablas afirmaciones.csv, cifras_citadas.csv, demanda.csv y "
        "percepcion.csv.\n"
        f"3. Todos los ids empiezan con «{p}» (por ejemplo {p}a001, {p}c001, {p}d001, {p}p001) y lote_id es "
        f"«{lote.lote_id}».\n"
        f"4. En paquete/manifiesto.json anota en «{reglas.CLAVE_SIN_REGISTROS}» los doc_id que leíste y no "
        "tenían nada que registrar (sin eso el documento sigue pendiente) y, si lo extrajo un modelo, su "
        "nombre "
        "en «modelo».\n"
        "5. Comprime el contenido de paquete/ (manifiesto.json en la raíz del ZIP) y súbelo en Captura con "
        "«Subir extracción» en este mismo lote. VETA solo toma las cuatro tablas y esos dos datos del "
        "manifiesto; "
        "lo demás lo rearma desde la base.\n"
    )


def exportar_lote(
    repo: RepositorioExtraccion, lote_id: str, *, instrucciones: str, ahora: datetime, usuario_id: int | None
) -> tuple[str, bytes]:
    """(nombre del archivo, bytes del ZIP) del lote. Solo lee la base; deja bitácora (sale texto del
    equipo)."""
    lote = repo.lote(lote_id)
    if lote is None:
        raise LoteInexistente(f"No existe el lote {lote_id}")
    miembros: dict[str, bytes] = {
        "LEEME.txt": _leeme(lote).encode("utf-8"),
        INSTRUCCIONES: instrucciones.encode("utf-8"),
        f"{lote_id}.txt": _texto_lote(lote).encode("utf-8"),
    }
    for miembro, filas in repo.referencias().items():
        miembros[miembro] = _csv(list(filas[0].keys()) if filas else ["sin_datos"], filas)
    miembros.update({f"paquete/{m}": c for m, c in _paquete(repo, lote, ahora).items()})
    operacion.registrar_en_bitacora(
        "exportacion",
        objeto_tipo="lote_captura",
        objeto_id=None,
        usuario_id=usuario_id,
        detalle={"paso": "lote_exportado", "lote_id": lote_id, "documentos": len(lote.documentos)},
    )
    return f"{lote_id}_extraccion.zip", _zip(miembros)


# ------------------------------------------------------------------------------------------------ importar


@dataclass(frozen=True)
class _ZipLeido:
    manifiesto: str | None
    tablas: dict[str, list[dict[str, str]]]
    crudas: dict[str, bytes]  # las tablas del lote tal como vienen (las que se importan)


def _leer_zip(contenido: bytes) -> _ZipLeido:
    try:
        z = zipfile.ZipFile(io.BytesIO(contenido))
        info = z.infolist()
        if len(info) > reglas.MAX_MIEMBROS:
            raise reglas.ExtraccionInvalida(
                [f"el ZIP trae {len(info)} archivos (máximo {reglas.MAX_MIEMBROS})"]
            )
        grandes = [i.filename for i in info if i.file_size > reglas.MAX_BYTES_MIEMBRO]
        if grandes or sum(i.file_size for i in info) > reglas.MAX_BYTES_TOTAL:
            raise reglas.ExtraccionInvalida(["el ZIP descomprimido pasa del tamaño permitido"])
        nombres = {i.filename for i in info}
        if "manifiesto.json" not in nombres and any(n.endswith("/manifiesto.json") for n in nombres):
            raise reglas.ExtraccionInvalida(
                ["manifiesto.json debe estar en la raíz del ZIP: comprime el contenido de «paquete/»"]
            )
        manifiesto = z.read("manifiesto.json").decode("utf-8-sig") if "manifiesto.json" in nombres else None
        tablas: dict[str, list[dict[str, str]]] = {}
        crudas: dict[str, bytes] = {}
        for miembro in (*reglas.TABLAS_DEL_LOTE, *reglas.TABLAS_AJENAS):
            if miembro in nombres:
                crudo = z.read(miembro)
                tablas[miembro] = [dict(f) for f in csv.DictReader(io.StringIO(crudo.decode("utf-8-sig")))]
                if miembro in reglas.TABLAS_DEL_LOTE:
                    crudas[miembro] = crudo
    except (zipfile.BadZipFile, RuntimeError, UnicodeError, csv.Error, KeyError, OSError) as error:
        raise reglas.ExtraccionInvalida(
            [f"el archivo no se pudo leer como ZIP de la extracción ({error})"]
        ) from error
    return _ZipLeido(manifiesto, tablas, crudas)


def importar_extraccion(
    repo: RepositorioExtraccion,
    lote_id: str,
    contenido: bytes,
    *,
    usuario_id: int | None,
    ahora: datetime,
    registrar_version: Callable[[str, bytes, Mapping[str, object]], int],
    importar: Callable[[int], ResultadoCarga | None],
    terminar: Callable[[str], None],
    registrar_uso_ia: Callable[..., int],
    decidir_uso_ia: Callable[[int, str, int | None], object],
) -> ResultadoExtraccion:
    repo.bloquear(lote_id)
    lote = repo.lote(lote_id)
    if lote is None:
        raise LoteInexistente(f"No existe el lote {lote_id}")
    leido = _leer_zip(contenido)
    lectura = reglas.leer_manifiesto(leido.manifiesto)
    documentos = tuple(d.doc_id for d in lote.documentos)
    choques = repo.ids_en_otros_documentos(reglas.ids_del_archivo(leido.tablas), documentos)
    reglas.validar(lote_id, lectura, leido.tablas, documentos, choques)

    # El paquete que se importa sale de la base; del archivo solo las cuatro tablas (revisión del 10 dic).
    sin_registros = sorted(lectura.sin_registros)
    paquete = _zip(
        _paquete(
            repo, lote, ahora, modelo=lectura.modelo, sin_registros=sin_registros, tablas_llenas=leido.crudas
        )
    )
    ficha = {"lote_id": lote_id, "origen": reglas.ORIGEN, "modelo": lectura.modelo or "no indicado"}
    nombre = f"{lote_id}_extraccion_{ahora.strftime('%Y%m%dT%H%M%S')}.zip"
    version_id = registrar_version(nombre, paquete, ficha)
    carga = importar(version_id)
    if carga is None:  # no debería pasar: la versión es del conjunto del discurso
        raise reglas.ExtraccionInvalida(["la versión no se pudo importar (no es del conjunto del discurso)"])

    avisos: list[str] = []
    capturados = sin = pendientes = 0
    terminado = False
    if carga.estado == "completa":
        con_filas = repo.ligar_al_lote(lote_id, reglas.prefijo(lote_id))
        con_texto = [d.doc_id for d in lote.documentos if not d.solo_titular]
        estados = reglas.estados_de_documentos(con_texto, con_filas, lectura.sin_registros)
        repo.marcar(lote_id, estados.marcas)
        capturados = sum(1 for e in estados.marcas.values() if e == reglas.ESTADO_CAPTURADO)
        sin = len(estados.marcas) - capturados
        pendientes = len(estados.sin_declarar)
        if pendientes:
            avisos.append(
                f"{pendientes} documentos no tienen filas ni están en «{reglas.CLAVE_SIN_REGISTROS}»: siguen "
                f"pendientes y el lote no se terminó ({', '.join(estados.sin_declarar[:5])}"
                f"{'…' if pendientes > 5 else ''})."
            )
        elif lote.estado in ESTADOS_ABIERTOS:
            terminar(lote_id)
            terminado = True
    elif carga.estado == "parcial":
        repo.ligar_al_lote(lote_id, reglas.prefijo(lote_id))
        avisos.append(
            f"La carga quedó parcial ({carga.filas_detenidas} filas detenidas): no se marcó ningún "
            f"documento y el "
            "lote sigue abierto. Revisa las incidencias en la ficha de la versión, corrige y vuelve a subir."
        )
    else:
        avisos.append(
            "La importación se detuvo: no se cargó nada. Revisa las incidencias en la ficha de la versión."
        )

    uso: int | None = None
    if lectura.modelo:
        uso = registrar_uso_ia(
            PROCESO_IA,
            lectura.modelo,
            entrada_ref=f"lote:{lote_id}",
            salida_ref=f"version:{version_id}",
            usuario_id=usuario_id,
        )
        if carga.estado == "completa":
            # Subir la extracción es aceptarla: quien la sube la revisó (R7). Una carga parcial queda sin
            # decisión.
            decidir_uso_ia(uso, "aceptado", usuario_id)
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo="lote_captura",
        objeto_id=None,
        usuario_id=usuario_id,
        detalle={
            "paso": "extraccion_importada",
            "lote_id": lote_id,
            "version_id": version_id,
            "estado_carga": carga.estado,
            "uso_ia": uso,
            "terminado": terminado,
        },
    )
    return ResultadoExtraccion(
        lote_id=lote_id,
        version_id=version_id,
        estado_carga=carga.estado,
        filas_leidas=carga.filas_leidas,
        filas_cargadas=carga.filas_cargadas,
        filas_detenidas=carga.filas_detenidas,
        capturados=capturados,
        sin_afirmaciones=sin,
        pendientes=pendientes,
        terminado=terminado,
        avisos=avisos,
    )
