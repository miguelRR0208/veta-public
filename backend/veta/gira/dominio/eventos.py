"""Reglas de la tabla 6 del contrato de datos 1.1: eventos y giras (RF-M2-01, RT-18). Puro, sin Django.

Cada evento necesita un actor del catálogo, una fecha, un tipo y un documento que lo respalde. Un
evento que no cumple se detiene y va a la cuarentena con su motivo; un municipio dudoso pasa con aviso.

- `fecha_es_publicacion = si` cuando la fecha es la de la nota o el video que informa del evento y no
  la del evento mismo: se guarda así y la ficha lo dice (R11).
- `con_quien` solo guarda a los actores del catálogo (partidos, contendientes, referentes). Lo demás es texto
  libre sobre personas y no se guarda (R4, R5); solo se cuenta cuántos fueron.
"""

import re
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import partial
from typing import Any

MIEMBRO = "tablas/eventos.csv"
TIPOS_EVENTO = frozenset(
    {"gira", "mitin", "entrevista", "reunion", "evento_partido", "acto_gobierno", "acto_legislativo"}
)
COLUMNAS_REQUERIDAS: dict[str, tuple[str, ...]] = {
    MIEMBRO: (
        "evento_id",
        "actor_id",
        "fecha",
        "fecha_es_publicacion",
        "municipio_clave",
        "localidad",
        "tipo",
        "con_quien",
        "doc_id",
    ),
    "tablas/documentos.csv": ("doc_id",),
}

CLAVE_INEXISTENTE = "clave_inexistente"
DUPLICADO = "territorio_faltante_o_duplicado"
FUERA_DE_CATALOGO = "valor_fuera_catalogo"
VALOR_ILEGIBLE = "valor_ilegible"

_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
_MUNICIPIO = re.compile(r"\d{5}")
_PARENTESIS = re.compile(r"\([^)]*\)")


@dataclass(frozen=True)
class ActorEvento:
    nombre: str
    activo: bool


@dataclass(frozen=True)
class Problema:
    fila: int | None
    regla: str
    detalle: str
    accion: str = "detener"
    alcance: str = "registro"
    columna: str | None = None
    valor: str | None = None
    registro: Mapping[str, str] | None = None
    miembro: str = MIEMBRO


@dataclass
class ResultadoEventos:
    eventos: list[dict[str, Any]] = field(default_factory=list)
    problemas: list[Problema] = field(default_factory=list)
    ids_en_paquete: set[str] = field(default_factory=set)
    filas_leidas: int = 0
    filas_cargadas: int = 0


def faltantes(tablas: Mapping[str, Sequence[Mapping[str, str]]]) -> list[tuple[str, str | None]]:
    """Tablas que faltan y columnas obligatorias que no trae la primera fila."""
    salida: list[tuple[str, str | None]] = []
    for miembro, columnas in COLUMNAS_REQUERIDAS.items():
        filas = tablas.get(miembro)
        if filas is None:
            salida.append((miembro, None))
        elif filas:
            salida.extend((miembro, c) for c in columnas if c not in filas[0])
    return salida


def _normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", t).strip()


def _detener(
    problemas: list[Problema], numero: int, fila: Mapping[str, str], regla: str, detalle: str, columna: str
) -> None:
    problemas.append(
        Problema(numero, regla, detalle, "detener", "registro", columna, fila.get(columna), fila)
    )


def validar(
    filas: Sequence[Mapping[str, str]],
    doc_ids: Collection[str],
    actores: Mapping[str, ActorEvento],
    *,
    entidades: Collection[str],
) -> ResultadoEventos:
    r = ResultadoEventos()
    r.filas_leidas = len(filas)
    indice = {_normalizar(c): c for c in actores} | {_normalizar(a.nombre): c for c, a in actores.items()}
    vistos: set[str] = set()
    sin_guardar = 0
    for numero, f in enumerate(filas, 2):
        evento_id = f.get("evento_id", "").strip()
        if evento_id:
            r.ids_en_paquete.add(evento_id)
        problemas: list[Problema] = []

        detener = partial(_detener, problemas, numero, f)

        if not evento_id:
            detener(VALOR_ILEGIBLE, "El evento no trae evento_id", "evento_id")
        elif evento_id in vistos:
            detener(DUPLICADO, f"evento_id repetido: {evento_id}", "evento_id")
        vistos.add(evento_id)
        if f.get("actor_id", "") not in actores:
            detener(
                CLAVE_INEXISTENTE,
                f"El actor «{f.get('actor_id', '')}» no está en el catálogo de actores",
                "actor_id",
            )
        texto_fecha = f.get("fecha", "").strip()
        fecha = None
        if _FECHA.fullmatch(texto_fecha):
            try:
                fecha = date.fromisoformat(texto_fecha)
            except ValueError:
                fecha = None
        if fecha is None:
            detener(VALOR_ILEGIBLE, "La fecha debe ser AAAA-MM-DD", "fecha")
        if f.get("fecha_es_publicacion", "").strip() not in ("si", "no"):
            detener(VALOR_ILEGIBLE, "fecha_es_publicacion debe ser si o no", "fecha_es_publicacion")
        if f.get("tipo", "") not in TIPOS_EVENTO:
            detener(FUERA_DE_CATALOGO, f"tipo «{f.get('tipo', '')}» fuera de catálogo", "tipo")
        if f.get("doc_id", "") not in doc_ids:
            detener(
                CLAVE_INEXISTENTE, f"El documento «{f.get('doc_id', '')}» no está en el paquete", "doc_id"
            )

        cvegeo = f.get("municipio_clave", "").strip() or None
        if cvegeo is not None and (not _MUNICIPIO.fullmatch(cvegeo) or not 1 <= int(cvegeo[:2]) <= 32):
            problemas.append(
                Problema(
                    numero,
                    CLAVE_INEXISTENTE,
                    f"La clave de municipio «{cvegeo}» no es válida; se ignora",
                    "avisar",
                    "registro",
                    "municipio_clave",
                    cvegeo,
                    f,
                )
            )
            cvegeo = None
        elif cvegeo is not None and cvegeo[:2] not in entidades:
            problemas.append(
                Problema(
                    numero,
                    CLAVE_INEXISTENTE,
                    f"El municipio «{cvegeo}» está fuera del universo del estado",
                    "avisar",
                    "registro",
                    "municipio_clave",
                    cvegeo,
                    f,
                )
            )

        con: list[str] = []
        for token in [x for x in f.get("con_quien", "").split(";") if x.strip()]:
            clave = indice.get(_normalizar(_PARENTESIS.sub("", token)))
            if clave is None:
                sin_guardar += 1
            elif clave not in con:
                con.append(clave)

        r.problemas.extend(problemas)
        if any(p.accion == "detener" for p in problemas):
            continue
        r.eventos.append(
            {
                "evento_id": evento_id,
                "actor": f["actor_id"],
                "fecha": fecha,
                "fecha_es_publicacion": f["fecha_es_publicacion"].strip() == "si",
                "cvegeo": cvegeo,
                "localidad": f.get("localidad", "").strip() or None,
                "tipo": f["tipo"],
                "doc_id": f["doc_id"],
                "notas": f.get("notas", "").strip(),
                "con": con,
            }
        )
    if sin_guardar:
        r.problemas.append(
            Problema(
                None,
                FUERA_DE_CATALOGO,
                f"{sin_guardar} descripciones de con_quien no se guardaron por no ser actores del catálogo",
                "avisar",
                "archivo",
            )
        )
    r.filas_cargadas = len(r.eventos)
    return r
