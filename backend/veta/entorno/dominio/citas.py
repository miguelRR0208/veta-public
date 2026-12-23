"""Validación de lo capturado en un lote (portado de `recoleccion/5_extraccion/x1_validar_integrar.py`).

`validar_como_prototipo` reproduce el validador del prototipo, fila por fila, para comparar resultados:

- Errores: actor fuera de catálogo (u omitido en un lote de rivales), tema o valor de catálogo cerrado
  fuera de catálogo, documento que no está en el lote, localizador inexistente y minuto fuera del video
  (más de 60 s después del último bloque).
- Avisos: cita directa que no coincide al menos `umbral_cita` con su párrafo o bloque y sus vecinos,
  municipio fuera del catálogo y hablante de confianza baja.

En VETA la captura compara la cita con el fragmento exacto (`fragmentos.cobertura_de_cita`, como el
importador de E2) y el localizador se elige de una lista, así que no puede ser inexistente (RT-18: la cita
por debajo del umbral pasa «por verificar»). `cobertura_con_vecinos` queda para comparar con el prototipo.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from veta.entorno.dominio.fragmentos import cobertura_de_cita, normalizar
from veta.entorno.dominio.video import segundos

ERROR, AVISO = "error", "aviso"

ACTOR_OBLIGATORIO = "actor_obligatorio"
ACTOR_DESCONOCIDO = "actor_desconocido"
TEMA_FUERA = "tema_fuera_de_catalogo"
VALOR_FUERA = "valor_fuera_de_catalogo"
DOCUMENTO_FUERA = "documento_fuera_del_lote"
LOCALIZADOR_INEXISTENTE = "localizador_inexistente"
MINUTO_FUERA = "minuto_fuera_del_video"
CITA_NO_COINCIDE = "cita_no_coincide"
MUNICIPIO_DESCONOCIDO = "municipio_desconocido"
HABLANTE_DUDOSO = "hablante_dudoso"

_MINUTO = re.compile(r"\d{2}:\d{2}:\d{2}")
_TOLERANCIA_FIN_SEG = 60


@dataclass(frozen=True)
class Incidencia:
    fila: int
    tipo: str
    regla: str
    columna: str | None = None


def vecinos(localizador: str, partes: Mapping[str, str]) -> str:
    claves = list(partes)
    if localizador not in partes:
        return ""
    i = claves.index(localizador)
    return " ".join(partes[k] for k in claves[max(0, i - 1) : i + 2])


def cobertura_con_vecinos(cita: str, localizador: str, partes: Mapping[str, str]) -> float:
    return cobertura_de_cita(cita, vecinos(localizador, partes))


def validar_como_prototipo(
    filas: Sequence[Mapping[str, str]],
    documentos: Mapping[str, Mapping[str, str]],
    *,
    actores: Collection[str],
    actor_por_omision: str,
    lote_de_rivales: bool,
    temas: Collection[str],
    catalogos: Mapping[str, Collection[str]],
    municipios: Collection[str],
    umbral_cita: float,
) -> list[Incidencia]:
    """`documentos`: por doc_id, sus partes en orden (`titular`, `§n`, `hh:mm:ss`) con su texto.
    `municipios`: nombres normalizados."""
    salida: list[Incidencia] = []
    for n, r in enumerate(filas, 1):

        def marcar(tipo: str, regla: str, columna: str | None = None, n: int = n) -> None:
            salida.append(Incidencia(n, tipo, regla, columna))

        actor = r.get("actor") or ""
        if not actor:
            if lote_de_rivales:
                marcar(ERROR, ACTOR_OBLIGATORIO, "actor")
            actor = actor_por_omision
        elif actor not in actores:
            marcar(ERROR, ACTOR_DESCONOCIDO, "actor")
        if r.get("tema", "") not in temas:
            marcar(ERROR, TEMA_FUERA, "tema")
        for campo, valores in catalogos.items():
            if r.get(campo, "") not in valores:
                marcar(ERROR, VALOR_FUERA, campo)
        partes = documentos.get(r.get("doc_id", ""))
        if partes is None:
            marcar(ERROR, DOCUMENTO_FUERA, "doc_id")
            continue
        loc = r.get("localizador", "")
        if _MINUTO.fullmatch(loc):
            tiempos = [k for k in partes if ":" in k]
            if tiempos and segundos(loc) > segundos(tiempos[-1]) + _TOLERANCIA_FIN_SEG:
                marcar(ERROR, MINUTO_FUERA, "localizador")
            elif loc not in partes:
                previos = [k for k in tiempos if segundos(k) <= segundos(loc)]
                if previos:
                    loc = previos[-1]  # se valida contra el bloque que contiene ese minuto
        elif loc not in partes:
            marcar(ERROR, LOCALIZADOR_INEXISTENTE, "localizador")
            continue
        if r.get("forma") == "cita_directa":
            cita = r.get("afirmacion", "")
            if normalizar(cita).split() and cobertura_con_vecinos(cita, loc, partes) < umbral_cita:
                marcar(AVISO, CITA_NO_COINCIDE, "afirmacion")
        for mun in [m.strip() for m in r.get("municipios", "").split(";") if m.strip()]:
            if normalizar(mun) not in municipios:
                marcar(AVISO, MUNICIPIO_DESCONOCIDO, "municipios")
        if r.get("hablante_confianza") == "baja":
            marcar(AVISO, HABLANTE_DUDOSO, "hablante_confianza")
    return salida
