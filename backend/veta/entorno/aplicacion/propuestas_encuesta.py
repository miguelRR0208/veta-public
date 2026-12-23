"""Casos de uso de las propuestas automáticas de números para la captura de encuestas (E8, sesión 6).

Tres entradas, una salida: la lista de filas propuestas con su origen y el lugar exacto de donde salen.

- **De la nota** que difunde la encuesta: reglas sobre el texto (y, si hay un asistente de IA conectado, sus
  propuestas, marcadas y registradas en `operacion.uso_ia`; solo pasan las que tienen el número escrito en el
  fragmento que citan).
- **Del estudio en PDF** (IC-05): las tablas, el texto de cada página y, en las páginas sin texto
  (escaneadas), lo que lee el OCR. Si el OCR no está disponible se avisa qué páginas faltan.
- **De una imagen** (una infografía de la encuesta): OCR y reglas sobre el texto. La imagen no se guarda.

Nada se guarda en las tablas de encuestas (R7): el operador revisa cada propuesta en el formulario. La
medición contra los resultados ya registrados dice cuánto ayudan las reglas y no deja que empeoren sin aviso.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from veta.entorno.aplicacion.captura import NoEncontrado
from veta.entorno.dominio import propuestas_encuesta as reglas
from veta.entorno.dominio.captura_encuestas import CapturaInvalida
from veta.entorno.dominio.propuestas_encuesta import Medicion, Piso, Propuesta, Reglas
from veta.entorno.puertos.encuestas import RepositorioEncuestas
from veta.entorno.puertos.propuestas import AsistenteIA, FuentesPropuestas, LectorPdf, Ocr
from veta.plataforma.aplicacion import uso_ia

PROCESO = "entorno.propuestas_encuesta"
IMAGENES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


@dataclass(frozen=True)
class Servicios:
    fuentes: FuentesPropuestas
    lector: LectorPdf
    ocr: Ocr
    ia: AsistenteIA
    leer: Callable[[str], bytes]  # el original en bronce por su ruta
    semilla: Sequence[Mapping[str, str]]  # filas de propuestas_encuesta.csv


@dataclass(frozen=True)
class Respuesta:
    propuestas: list[Propuesta]
    avisos: list[str]
    uso_ia: int | None = None


def armar_reglas(s: Servicios) -> Reglas:
    return reglas.leer_reglas(s.semilla, s.fuentes.actores())


def _con_ia(
    s: Servicios, r: Reglas, fragmentos: Sequence[reglas.FragmentoTexto], doc_id: str, usuario_id: int | None
) -> tuple[list[Propuesta], list[str], int | None]:
    modelo = s.ia.modelo
    if not modelo:
        return [], [], None
    actores = sorted(r.tipos)
    metricas = sorted({f.metrica for f in r.metricas} | set(r.defectos.values()))
    crudas = s.ia.proponer(fragmentos, actores, metricas)
    por_ref = {f.referencia: f.texto for f in fragmentos}
    aceptadas: list[Propuesta] = []
    for c in crudas:
        p = Propuesta(
            origen="ia",
            referencia=c.referencia,
            valor=c.valor,
            actor=c.actor if c.actor in r.tipos else None,
            etiqueta=c.etiqueta or (c.actor or ""),
            metrica=c.metrica,
            contexto=por_ref.get(c.referencia, ""),
            bloque=c.referencia,
            modelo=modelo,
        )
        if p.contexto and reglas.valor_en_fuente(p):  # el número tiene que estar escrito donde dice
            aceptadas.append(p)
    avisos = []
    if len(aceptadas) < len(crudas):
        avisos.append(
            f"El asistente ({modelo}) propuso {len(crudas)} filas; {len(crudas) - len(aceptadas)} se "
            "descartaron porque su número no está escrito en el fragmento que citan."
        )
    uso = uso_ia.registrar(
        PROCESO,
        modelo,
        entrada_ref=f"documento:{doc_id} ({len(fragmentos)} fragmentos)",
        salida_ref=f"{len(crudas)} propuestas, {len(aceptadas)} con su número en el texto",
        usuario_id=usuario_id,
    )
    return aceptadas, avisos, uso


def de_nota(s: Servicios, doc_id: str, *, usuario_id: int | None = None) -> Respuesta:
    fragmentos = s.fuentes.fragmentos(doc_id)
    if fragmentos is None:
        raise NoEncontrado(f"No existe el documento «{doc_id}»")
    if not fragmentos:
        return Respuesta([], [f"«{doc_id}» no tiene texto leído"])
    r = armar_reglas(s)
    propuestas = reglas.del_texto(fragmentos, r)
    de_ia, avisos, uso = _con_ia(s, r, fragmentos, doc_id, usuario_id)
    return Respuesta(propuestas + de_ia, avisos, uso)


def _sin_repetir(base: list[Propuesta], otras: list[Propuesta]) -> list[Propuesta]:
    """Las del texto que repiten una de las tablas (mismo actor, valor y página) no se proponen dos veces."""
    vistas = {(p.actor, p.valor.normalize(), p.pagina) for p in base if p.actor}
    return [p for p in otras if (p.actor, p.valor.normalize(), p.pagina) not in vistas or not p.actor]


def _del_pdf(s: Servicios, r: Reglas, contenido: bytes) -> Respuesta:
    tablas = reglas.de_tablas(s.lector.tablas(contenido), r)
    paginas = s.lector.paginas(contenido)
    de_texto: list[Propuesta] = []
    sin_texto: list[int] = []
    for n, texto in enumerate(paginas, start=1):
        if len(texto.strip()) < r.min_caracteres_pagina:
            sin_texto.append(n)
            continue
        de_texto += reglas.del_texto(reglas.lineas(texto, f"p. {n}"), r, pagina=n)
    avisos: list[str] = []
    de_ocr: list[Propuesta] = []
    if sin_texto and s.ocr.disponible():
        for n, texto in sorted(s.ocr.paginas(contenido, sin_texto).items()):
            de_ocr += reglas.del_texto(reglas.lineas(texto, f"p. {n} (OCR)"), r, origen="ocr", pagina=n)
    elif sin_texto:
        avisos.append(
            "Sin OCR disponible: las páginas "
            + ", ".join(map(str, sin_texto))
            + " no tienen texto y no se leyeron."
        )
    return Respuesta(tablas + _sin_repetir(tablas, de_texto) + de_ocr, avisos)


def de_estudio(s: Servicios, repo: RepositorioEncuestas, clave: str) -> Respuesta:
    if not any(e.clave == clave for e in repo.encuestas()):
        raise NoEncontrado(f"No existe la encuesta «{clave}»")
    estudio = repo.estudio(clave)
    if estudio is None:
        raise NoEncontrado(f"«{clave}» no tiene estudio en PDF")
    return _del_pdf(s, armar_reglas(s), s.leer(estudio.ruta))


def de_imagen(s: Servicios, contenido: bytes, *, max_bytes: int) -> Respuesta:
    if not contenido.startswith(IMAGENES):
        raise CapturaInvalida(["La imagen debe ser PNG o JPEG"])
    if len(contenido) > max_bytes:
        raise CapturaInvalida([f"La imagen pasa de {max_bytes // (1024 * 1024)} MB"])
    if not s.ocr.disponible():
        return Respuesta([], ["Sin OCR disponible: la imagen no se puede leer."])
    texto = s.ocr.imagen(contenido)
    return Respuesta(reglas.del_texto(reglas.lineas(texto, "imagen"), armar_reglas(s), origen="ocr"), [])


# ---------------------------------------------------------------------------------------------- medición


@dataclass(frozen=True)
class Informe:
    por_encuesta: list[tuple[str, Medicion]]
    total: Medicion
    bajo_el_piso: list[str]


def medir(s: Servicios, piso: Piso) -> Informe:
    """Propone, sin ver los resultados, para cada encuesta registrada con nota (y estudio, si lo tiene) y
    compara con lo registrado (R11: ningún esperado se escribe a mano)."""
    r = armar_reglas(s)
    filas: list[tuple[str, Medicion]] = []
    for e in s.fuentes.para_medir():
        propuestas = reglas.del_texto(e.fragmentos, r)
        fuente = "\n".join(f.texto for f in e.fragmentos)
        if e.estudio_ruta:
            contenido = s.leer(e.estudio_ruta)
            propuestas += _del_pdf(s, r, contenido).propuestas
            fuente += "\n" + "\n".join(s.lector.paginas(contenido))
        filas.append((e.clave, reglas.medir(propuestas, e.resultados, fuente)))
    total = sum((m for _, m in filas), Medicion())
    return Informe(filas, total, reglas.bajo_el_piso(total, piso))
