"""Comparación de una corrida de VETA con las salidas del prototipo (ADR-026; E10 sesión 5).

Criterio de aceptación de E10: «sobre el mismo rango de fechas, la corrida de VETA encuentra los mismos
documentos que el prototipo, o la diferencia queda explicada documento por documento». Google News cambia con
el tiempo, así que una corrida nueva no repite la del prototipo: cada diferencia se clasifica con una causa
que se puede comprobar con los datos (mismo titular con otro medio, origen WordPress de un sitio que VETA no
consulta, publicado fuera del corte del prototipo, o el agregador ya no lo devuelve). Las reglas del texto
(relevancia, boletines, lotes) se compararon con los mismos textos en la sesión 1; aquí cuenta qué se
encontró.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from veta.entorno.dominio.fragmentos import normalizar

# Estado del texto del prototipo → estados equivalentes en VETA. «manual» en el prototipo es una nota que se
# pegó a mano después de no poder leerse: en una corrida nueva de VETA está en la cola de lectura manual.
EQUIVALENTES = {
    "ok": {"ok"},
    "manual": {"manual", "bloqueado", "sin_url", "texto_corto", "error"},
    "no_permitido": {"bloqueado"},
    "texto_corto": {"texto_corto", "manual"},
    "error": {"error", "bloqueado", "sin_url", "manual"},
}


@dataclass(frozen=True)
class Pieza:
    doc_id: str
    fecha: str  # AAAA-MM-DD (publicación)
    medio: str
    dominio: str
    titulo: str
    estado: str
    origen: str  # google_news | wordpress (wp_api en el prototipo) | lectura_manual
    busquedas: tuple[str, ...] = ()


@dataclass
class Diferencia:
    doc_id: str
    lado: str  # prototipo | veta | ambos
    causa: str
    detalle: str = ""


@dataclass
class Comparacion:
    desde: str
    hasta: str
    prototipo: int = 0
    veta: int = 0
    en_ambos: int = 0
    estados_distintos: int = 0
    diferencias: list[Diferencia] = field(default_factory=list)

    def causas(self) -> Counter[tuple[str, str]]:
        return Counter((d.lado, d.causa) for d in self.diferencias)


def _clave_titulo(t: str) -> str:
    return " ".join(normalizar(t).split())


def comparar(
    prototipo: Sequence[Pieza],
    veta: Sequence[Pieza],
    desde: str,
    hasta: str,
    *,
    sitios_wp_veta: set[str],
    corte_prototipo: str,
) -> Comparacion:
    """`corte_prototipo` = última fecha de publicación que trae el prototipo (AAAA-MM-DD)."""
    p = {x.doc_id: x for x in prototipo if desde <= x.fecha < hasta}
    v = {x.doc_id: x for x in veta if desde <= x.fecha < hasta}
    c = Comparacion(desde, hasta, len(p), len(v))
    por_titulo_v = {_clave_titulo(x.titulo): x for x in v.values()}
    por_titulo_p = {_clave_titulo(x.titulo): x for x in p.values()}
    for doc_id in sorted(p.keys() & v.keys()):
        c.en_ambos += 1
        a, b = p[doc_id], v[doc_id]
        if b.estado not in EQUIVALENTES.get(a.estado, {a.estado}):
            c.estados_distintos += 1
            c.diferencias.append(
                Diferencia(
                    doc_id, "ambos", "estado del texto distinto", f"prototipo {a.estado}, VETA {b.estado}"
                )
            )
    for doc_id in sorted(p.keys() - v.keys()):
        a = p[doc_id]
        gemela = por_titulo_v.get(_clave_titulo(a.titulo))
        if gemela is not None:
            c.diferencias.append(
                Diferencia(
                    doc_id,
                    "prototipo",
                    "mismo titular con otro doc_id (el medio se nombra distinto)",
                    f"VETA {gemela.doc_id}: «{gemela.medio}» frente a «{a.medio}»",
                )
            )
        elif a.origen == "wordpress" and a.dominio not in sitios_wp_veta:
            c.diferencias.append(
                Diferencia(doc_id, "prototipo", "WordPress de un sitio que VETA no consulta", a.dominio)
            )
        else:
            c.diferencias.append(
                Diferencia(
                    doc_id,
                    "prototipo",
                    "el agregador ya no lo devuelve con las mismas consultas"
                    if a.origen != "wordpress"
                    else "WordPress ya no lo devuelve",
                    f"{a.fecha} · {a.medio}",
                )
            )
    for doc_id in sorted(v.keys() - p.keys()):
        b = v[doc_id]
        if _clave_titulo(b.titulo) in por_titulo_p:
            continue  # ya explicada desde el lado del prototipo
        if b.fecha > corte_prototipo:
            causa = "publicado después del corte del prototipo"
        elif b.origen == "lectura_manual":
            causa = "entró por la cola de lectura manual"
        else:
            causa = "el agregador lo devuelve hoy y no cuando corrió el prototipo"
        c.diferencias.append(
            Diferencia(doc_id, "veta", causa, f"{b.fecha} · {b.medio} · {'; '.join(b.busquedas)[:120]}")
        )
    return c


def informe(c: Comparacion) -> str:
    """Markdown con el resumen y la diferencia documento por documento."""
    lineas = [
        f"# Comparación VETA contra el prototipo ({c.desde} a {c.hasta}, sin incluir el último día)",
        "",
        f"- Prototipo: {c.prototipo} documentos · VETA: {c.veta} · en ambos: {c.en_ambos}"
        f" · estado del texto distinto: {c.estados_distintos}",
        "",
        "## Causas",
        "",
        "| Lado | Causa | Documentos |",
        "| --- | --- | ---: |",
    ]
    lineas += [f"| {lado} | {causa} | {n} |" for (lado, causa), n in sorted(c.causas().items())]
    lineas += [
        "",
        "## Documento por documento",
        "",
        "| doc_id | Lado | Causa | Detalle |",
        "| --- | --- | --- | --- |",
    ]
    lineas += [
        f"| {d.doc_id} | {d.lado} | {d.causa} | {d.detalle.replace('|', '/')} |" for d in c.diferencias
    ]
    return "\n".join(lineas) + "\n"
