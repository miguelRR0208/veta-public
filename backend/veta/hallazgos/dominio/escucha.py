"""Reglas de escucha social del motor (9 dic 2026; RF-G-10, RF-M2-04, RF-M3-01). Puro, sin Django.

Cruzan lo que pide la gente (señales de demanda), lo que se dice de los actores (percepción) y el discurso de
los contendientes. Salen de los hallazgos escritos a mano y por agentes (propuesta *Reglas nuevas del motor de
hallazgos*, dic 2026, R-01, R-02, R-04, R-05 y R-07, aprobadas por el usuario el 9 dic):

- `dolor_sin_voz` (R-01): un asunto de la demanda (la misma unidad que «Dolor y demanda»: el asunto
  normalizado) con al menos `MIN_FUENTES` fuentes distintas en al menos `MIN_MUNICIPIOS` municipios del
  periodo, del que los contendientes casi no hablan: como mucho `MAX_MENCIONES` afirmaciones del mismo tema
  que contienen las palabras del asunto en el mismo periodo. Si habla de ello alguien que no es contendiente
  (el gobernador, por ejemplo), la oración lo dice (decisión del usuario, P-2).
- `dolor_persistente` (R-04): un asunto con señales en al menos `MESES_PERSISTENTE` de los últimos 12 meses,
  en al menos `MIN_MUNICIPIOS_PERSISTENTE` municipios.
- `dolor_que_crece` (R-05): la parte del asunto en las señales del último mes cerrado es al menos
  `UMBRAL_CRECE` veces su parte en los meses anteriores del periodo, con un mínimo absoluto. En proporción y
  no en absolutos, porque el volumen depende de cuánto se recolectó.
- `discurso_contra_demanda` (R-07): en un municipio que un contendiente nombra al menos
  `MIN_AFIRMACIONES_MUNICIPIO` veces y con al menos `MIN_SENALES_MUNICIPIO` señales, si el tema que más pide
  la gente está fuera de los tres de los que más habla el actor («no coinciden») o es justo el primero
  («coinciden»).
- `percepcion_por_emisor` (R-02): de cada contendiente con al menos `MIN_PERCEPCIONES` registros, cuántos son
  favorables, desfavorables y mixtos, y quién los dice.

Todo describe a quien publica, nunca a la población (R10). Los conteos de la oración están en `valores` (R11).
El medio propio no recibe trato aparte (decisión del usuario del 9 dic: en la práctica no es relevante aquí).
Los umbrales son constantes por ahora; se ajustan con la base real (P-5) y después pasan a los parámetros de
la campaña (ADR-024).
"""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from .hallazgo import Evidencia, HallazgoPropuesto
from .motor import TEMA_SIN_CLASIFICAR, TEMAS_SIN_PROPUESTA, AfirmacionDiscurso, Discurso

REGLAS_ESCUCHA = (
    "dolor_sin_voz",
    "dolor_persistente",
    "dolor_que_crece",
    "discurso_contra_demanda",
    "percepcion_por_emisor",
)
NOTA_R10 = "Señal de quien publica, no encuesta ni medición de opinión (R10)."
CONFIANZA = "media"

MIN_SENALES = 5
MIN_FUENTES = 3
MIN_MUNICIPIOS = 3
MAX_MENCIONES = 1
MESES_PERSISTENTE = 6
MIN_MUNICIPIOS_PERSISTENTE = 2
UMBRAL_CRECE = 2
MIN_SENALES_CRECE = 5
MIN_BASE_CRECE = 30  # señales totales de los meses anteriores: con menos, la proporción no dice nada
MIN_AFIRMACIONES_MUNICIPIO = 5
MIN_SENALES_MUNICIPIO = 10
MIN_PERCEPCIONES = 8
SIN_PROPUESTA = TEMAS_SIN_PROPUESTA | {TEMA_SIN_CLASIFICAR}  # temas que no se comparan con la demanda
MAX_EVIDENCIA = 60  # señales o percepciones citadas por hallazgo (la base de cálculo dice el total)

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip
QUIEN_PERCEPCION = {
    "ciudadania": "ciudadanía",
    "organizacion": "organizaciones",
    "columnista": "columnistas",
    "medio": "medios",
    "politico": "políticos de otros partidos",
    "partido_propio": "su propio partido",
}
TONOS = ("favorable", "desfavorable", "mixto")
_VACIAS = frozenset(
    [
        "para",
        "por",
        "con",
        "sin",
        "los",
        "las",
        "del",
        "una",
        "uno",
        "unos",
        "unas",
        "que",
        "como",
        "mas",
        "muy",
        "sus",
        "ante",
        "desde",
        "hasta",
        "entre",
        "sobre",
        "tras",
        "falta",
        "faltan",
        "pide",
        "piden",
        "queja",
        "quejas",
        "problema",
        "problemas",
    ]
)


# ------------------------------------------------------------------------------------------- hechos


@dataclass(frozen=True)
class SenalEscucha:
    id: int
    cvegeo: str
    municipio: str
    tema: str  # clave de oro.tema_discurso
    asunto: str
    asunto_clave: str  # la misma normalización de «Dolor y demanda»
    formulada_por: str
    fecha: date
    fuente: str  # medio, grupo o página: las notas del mismo medio cuentan una vez


@dataclass(frozen=True)
class PercepcionEscucha:
    id: int
    actor_id: int
    tono: str
    quien: str
    fecha: date


@dataclass(frozen=True)
class AfirmacionOtro:
    """Afirmación de un actor que no es contendiente de la campaña (gobernador, presidenta, dirigentes)."""

    id: int
    clave: str
    actor: str  # nombre
    tema: str  # clave
    texto: str
    fecha: date
    subtema: str = ""


@dataclass(frozen=True)
class Escucha:
    meses: int  # 0 = todo lo registrado
    desde: date | None
    hasta: date
    senales: tuple[SenalEscucha, ...]
    percepciones: tuple[PercepcionEscucha, ...] = ()
    otros: tuple[AfirmacionOtro, ...] = ()


# ------------------------------------------------------------------------------------------ apoyo


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _periodo(e: Escucha) -> str:
    return "en todo lo registrado" if e.meses == 0 else f"en los últimos {e.meses} meses"


def _lista(partes: Sequence[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def _plano(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return re.sub(r"[^a-z0-9ñ ]+", " ", "".join(c for c in t if not unicodedata.combining(c)))


def raices(asunto: str) -> tuple[str, ...]:
    """Las palabras con contenido del asunto, recortadas a 6 letras (cubre plurales y derivados)."""
    return tuple(dict.fromkeys(p[:6] for p in _plano(asunto).split() if len(p) >= 4 and p not in _VACIAS))


def habla_del_asunto(texto: str, raices_asunto: Sequence[str]) -> bool:
    """Una afirmación habla del asunto si contiene sus palabras (por su raíz): todas si son una o dos, dos
    tercios si son más. Una sola palabra común («personas») no basta para «personas desaparecidas»."""
    if not raices_asunto:
        return False
    palabras = _plano(texto).split()
    halladas = sum(any(p.startswith(r) for p in palabras) for r in raices_asunto)
    necesarias = len(raices_asunto) if len(raices_asunto) <= 2 else math.ceil(2 * len(raices_asunto) / 3)
    return halladas >= necesarias


def _en(fecha: date, desde: date | None, hasta: date) -> bool:
    return (desde is None or fecha >= desde) and fecha <= hasta


def _mas_frecuente(valores: Iterable[str]) -> str:
    c = Counter(valores)
    return min(c, key=lambda v: (-c[v], v))


@dataclass(frozen=True)
class _Asunto:
    clave: str
    nombre: str
    tema: str
    senales: tuple[SenalEscucha, ...]

    @property
    def municipios(self) -> tuple[str, ...]:
        return tuple(sorted({s.cvegeo for s in self.senales}))

    @property
    def fuentes(self) -> int:
        return len({s.fuente for s in self.senales})


def _asuntos(senales: Iterable[SenalEscucha]) -> list[_Asunto]:
    grupos: dict[str, list[SenalEscucha]] = defaultdict(list)
    for s in senales:
        if s.asunto_clave:
            grupos[s.asunto_clave].append(s)
    return [
        _Asunto(
            clave=k,
            nombre=_mas_frecuente(" ".join(s.asunto.split()) for s in g),
            tema=_mas_frecuente(s.tema for s in g),
            senales=tuple(sorted(g, key=lambda s: (s.fecha, s.id))),
        )
        for k, g in sorted(grupos.items())
    ]


def _ev_senales(senales: Sequence[SenalEscucha]) -> tuple[Evidencia, ...]:
    recientes = sorted(senales, key=lambda s: (s.fecha, s.id), reverse=True)[:MAX_EVIDENCIA]
    return tuple(
        Evidencia("demanda_ciudadana", s.id, str(s.id)) for s in sorted(recientes, key=lambda s: s.id)
    )


def _ev_afirmaciones(afirmaciones: Iterable[AfirmacionDiscurso]) -> tuple[Evidencia, ...]:
    return tuple(Evidencia("afirmacion", a.id, a.clave) for a in sorted(afirmaciones, key=lambda a: a.clave))


def _nombre_municipio(senales: Sequence[SenalEscucha], cvegeo: str) -> str:
    return next((s.municipio for s in senales if s.cvegeo == cvegeo and s.municipio), cvegeo)


# ----------------------------------------------------------------------------------- R-01 dolor sin voz


def dolores_sin_voz(e: Escucha, d: Discurso, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    temas = {t.clave: t for t in d.temas}
    nombres = {c.actor_id: c.nombre for c in d.contendientes}
    del_periodo = [s for s in e.senales if _en(s.fecha, e.desde, e.hasta)]
    hallazgos = []
    for a in _asuntos(del_periodo):
        if len(a.senales) < MIN_SENALES or a.fuentes < MIN_FUENTES or len(a.municipios) < MIN_MUNICIPIOS:
            continue
        tema = temas.get(a.tema)
        r = raices(a.nombre)
        menciones = [
            x
            for x in d.afirmaciones
            if x.actor_id in nombres
            and _en(x.fecha, e.desde, e.hasta)
            and (
                habla_del_asunto(f"{x.texto} {x.subtema}", r)
                if r
                else tema is not None and x.tema_id == tema.id
            )
        ]
        if len(menciones) > MAX_MENCIONES:
            continue
        otros = sorted(
            {
                o.actor
                for o in e.otros
                if _en(o.fecha, e.desde, e.hasta)
                and (habla_del_asunto(f"{o.texto} {o.subtema}", r) if r else o.tema == a.tema)
            }
        )
        valores = {
            "asunto": a.nombre,
            "senales": str(len(a.senales)),
            "fuentes": str(a.fuentes),
            "municipios": str(len(a.municipios)),
            "meses": str(e.meses),
        }
        if menciones:
            quien = nombres[menciones[0].actor_id]
            valores["quien"] = quien
            contendientes = f"de los contendientes, solo una afirmación de {quien} lo menciona"
        else:
            contendientes = "ninguna afirmación de los contendientes lo menciona en ese periodo"
        # Contexto honesto: se busca por las palabras del asunto; si del tema general sí hablan, se dice.
        del_tema = Counter(
            nombres[x.actor_id]
            for x in d.afirmaciones
            if tema is not None
            and x.tema_id == tema.id
            and x.actor_id in nombres
            and _en(x.fecha, e.desde, e.hasta)
        )
        if del_tema and tema is not None:
            orden_tema = sorted(del_tema, key=lambda k: (-del_tema[k], k))
            valores["tema"] = tema.nombre
            valores.update({f"tema_{i}": str(del_tema[k]) for i, k in enumerate(orden_tema)})
            valores["hablan_tema"] = ", ".join(orden_tema)
            contendientes += f", aunque del tema «{tema.nombre}» hablan " + _lista(
                [f"{k} ({del_tema[k]})" for k in orden_tema]
            )
        cola = f"; fuera de los contendientes, habla de ello {_lista(otros)}" if otros else ""
        if otros:
            valores["otros"] = ", ".join(otros)
        oracion = (
            f"«{a.nombre}»: {_plural(len(a.senales), 'señal', 'señales')} de demanda de "
            f"{_plural(a.fuentes, 'fuente distinta', 'fuentes distintas')} en "
            f"{_plural(len(a.municipios), 'municipio', 'municipios')} {_periodo(e)}; {contendientes}{cola}."
        )
        base = (
            f"Unidad: el asunto normalizado de «Dolor y demanda». Hacen falta {MIN_SENALES} señales, "
            f"{MIN_FUENTES} fuentes distintas y {MIN_MUNICIPIOS} municipios. Un contendiente «habla de "
            "ello» si una "
            "afirmación suya, "
            "de cualquier tema, contiene las palabras del asunto (todas si son una o dos, dos tercios si son "
            f"más: {', '.join(r) or 'sin palabras, cuenta el tema'}); se permiten hasta {MAX_MENCIONES}. "
            f"{NOTA_R10}"
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="dolor_sin_voz",
                clave_regla=f"dolor_sin_voz:{a.clave}",
                tipo="dolor_sin_voz",
                oracion=oracion,
                valores=valores,
                evidencia=(*_ev_senales(a.senales), *_ev_afirmaciones(menciones)),
                confianza=CONFIANZA,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=f"Un contendiente empieza a hablar de «{a.nombre}» o cambian sus señales",
                base_calculo=base,
                actores=tuple(sorted({m.actor_id for m in menciones})),
                temas=(tema.id,) if tema else (),
                municipios=a.municipios,
                datos={
                    "asunto": a.nombre,
                    "tema": tema.nombre if tema else a.tema,
                    "senales": len(a.senales),
                    "fuentes": a.fuentes,
                    "municipios": [
                        {
                            "cvegeo": c,
                            "nombre": _nombre_municipio(a.senales, c),
                            "senales": sum(s.cvegeo == c for s in a.senales),
                        }
                        for c in a.municipios
                    ],
                    "menciones": [{"actor": nombres[m.actor_id], "clave": m.clave} for m in menciones],
                    "otros": otros,
                    "del_tema": [
                        {"actor": k, "n": v}
                        for k, v in sorted(del_tema.items(), key=lambda kv: (-kv[1], kv[0]))
                    ],
                    "meses": e.meses,
                },
            )
        )
    return hallazgos


# ------------------------------------------------------------------------------ R-04 dolor persistente


def _mes(f: date) -> tuple[int, int]:
    return (f.year, f.month)


def _nombre_mes(m: tuple[int, int]) -> str:
    return f"{MESES[m[1] - 1]} de {m[0]}"


def dolores_persistentes(e: Escucha, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    desde = hoy - timedelta(days=365)
    del_anio = [s for s in e.senales if _en(s.fecha, desde, hoy)]
    por_mes_total = Counter(_mes(s.fecha) for s in del_anio)
    hallazgos = []
    for a in _asuntos(del_anio):
        meses = sorted({_mes(s.fecha) for s in a.senales})
        if len(meses) < MESES_PERSISTENTE or len(a.municipios) < MIN_MUNICIPIOS_PERSISTENTE:
            continue
        valores = {
            "asunto": a.nombre,
            "meses": str(len(meses)),
            "senales": str(len(a.senales)),
            "municipios": str(len(a.municipios)),
            "ventana": "12",
        }
        oracion = (
            f"«{a.nombre}» aparece en la demanda en {len(meses)} de los últimos 12 meses "
            f"({_plural(len(a.senales), 'señal', 'señales')} en "
            f"{_plural(len(a.municipios), 'municipio', 'municipios')})."
        )
        base = (
            f"Meses con al menos una señal del asunto entre el {desde.isoformat()} y el {hoy.isoformat()}; "
            f"hacen falta {MESES_PERSISTENTE} meses y {MIN_MUNICIPIOS_PERSISTENTE} municipios. "
            "La recolección no es pareja: "
            "señales registradas por mes, "
            + ", ".join(f"{_nombre_mes(m)} {por_mes_total[m]}" for m in sorted(por_mes_total))
            + f". {NOTA_R10}"
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="dolor_persistente",
                clave_regla=f"dolor_persistente:{a.clave}",
                tipo="dolor_persistente",
                oracion=oracion,
                valores=valores,
                evidencia=_ev_senales(a.senales),
                confianza=CONFIANZA,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=f"«{a.nombre}» deja de aparecer en la demanda de varios meses",
                base_calculo=base,
                municipios=a.municipios,
                datos={
                    "asunto": a.nombre,
                    "meses": [
                        {
                            "mes": f"{m[0]}-{m[1]:02d}",
                            "senales": sum(_mes(s.fecha) == m for s in a.senales),
                            "total": por_mes_total[m],
                        }
                        for m in meses
                    ],
                    "senales": len(a.senales),
                    "municipios": len(a.municipios),
                },
            )
        )
    return hallazgos


# -------------------------------------------------------------------------------- R-05 dolor que crece


def _pct(n: int, total: int) -> str:
    return f"{100 * n / total:.1f}"


def dolores_que_crecen(e: Escucha, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    primero = hoy.replace(day=1)
    ultimo = primero - timedelta(days=1)  # último mes cerrado
    mes = _mes(ultimo)
    del_periodo = [s for s in e.senales if _en(s.fecha, e.desde, ultimo)]
    del_mes = [s for s in del_periodo if _mes(s.fecha) == mes]
    previas = [s for s in del_periodo if _mes(s.fecha) < mes]
    if not del_mes or len(previas) < MIN_BASE_CRECE:
        return []
    inicio_prev = min(s.fecha for s in previas)
    hallazgos = []
    for a in _asuntos(del_mes):
        n = len(a.senales)
        antes = sum(s.asunto_clave == a.clave for s in previas)
        p1 = n / len(del_mes)
        p0 = antes / len(previas)
        if n < MIN_SENALES_CRECE or p1 < UMBRAL_CRECE * p0:
            continue
        valores = {
            "asunto": a.nombre,
            "p0": _pct(antes, len(previas)),
            "p1": _pct(n, len(del_mes)),
            "senales": str(n),
            "mes": _nombre_mes(mes),
            "inicio": _nombre_mes(_mes(inicio_prev)),
        }
        if antes == 0:
            oracion = (
                f"«{a.nombre}» no aparecía en las señales desde {valores['inicio']} y en "
                f"{valores['mes']} suma "
                f"{_plural(n, 'señal', 'señales')} ({valores['p1']} % del mes)."
            )
        else:
            oracion = (
                f"«{a.nombre}» pasó de {valores['p0']} % de las señales (de {valores['inicio']} al mes "
                f"anterior) a {valores['p1']} % en {valores['mes']} ({_plural(n, 'señal', 'señales')})."
            )
        base = (
            f"{antes} de {len(previas)} señales antes de {_nombre_mes(mes)} y {n} de {len(del_mes)} en "
            "el mes. Hace "
            f"falta {UMBRAL_CRECE} veces la proporción anterior, {MIN_SENALES_CRECE} señales en el mes y "
            f"{MIN_BASE_CRECE} señales en los meses anteriores. En proporción, porque el volumen "
            "depende de cuánto "
            f"se recolectó. {NOTA_R10}"
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="dolor_que_crece",
                clave_regla=f"dolor_que_crece:{a.clave}:{mes[0]}-{mes[1]:02d}",
                tipo="dolor_que_crece",
                oracion=oracion,
                valores=valores,
                evidencia=_ev_senales(a.senales),
                confianza=CONFIANZA,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad="Cierra otro mes o cambian las señales del asunto",
                base_calculo=base,
                municipios=a.municipios,
                datos={
                    "asunto": a.nombre,
                    "mes": f"{mes[0]}-{mes[1]:02d}",
                    "antes": antes,
                    "total_antes": len(previas),
                    "en_mes": n,
                    "total_mes": len(del_mes),
                    "p0": round(100 * p0, 1),
                    "p1": round(100 * p1, 1),
                },
            )
        )
    return hallazgos


# ------------------------------------------------------------------------- R-07 discurso contra demanda


def _top(conteo: Counter[str], n: int = 3) -> list[str]:
    return sorted(conteo, key=lambda k: (-conteo[k], k))[:n]


def discurso_contra_demanda(e: Escucha, d: Discurso, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    nombres = {c.actor_id: c.nombre for c in d.contendientes}
    temas = {t.id: t for t in d.temas}
    por_clave = {t.clave: t for t in d.temas}
    senales = [s for s in e.senales if _en(s.fecha, e.desde, e.hasta)]
    hallazgos = []
    for actor_id, nombre in sorted(nombres.items()):
        propias = [a for a in d.afirmaciones if a.actor_id == actor_id and _en(a.fecha, e.desde, e.hasta)]
        for cvegeo in sorted({c for a in propias for c in a.municipios}):
            del_mun = [
                a
                for a in propias
                if cvegeo in a.municipios
                and a.tema_id in temas
                and temas[a.tema_id].clave not in SIN_PROPUESTA
            ]
            demanda = [
                s
                for s in senales
                if s.cvegeo == cvegeo and s.tema in por_clave and s.tema != TEMA_SIN_CLASIFICAR
            ]
            if len(del_mun) < MIN_AFIRMACIONES_MUNICIPIO or len(demanda) < MIN_SENALES_MUNICIPIO:
                continue
            t_actor = Counter(temas[a.tema_id].clave for a in del_mun)
            t_demanda = Counter(s.tema for s in demanda)
            top_a, top_d = _top(t_actor), _top(t_demanda)
            principal = top_d[0]
            if principal not in top_a:
                sentido = "no_coinciden"
            elif principal == top_a[0]:
                sentido = "coinciden"
            else:
                continue
            municipio = _nombre_municipio(demanda, cvegeo)
            ta = [por_clave[t].nombre for t in top_a]
            td = [por_clave[t].nombre for t in top_d]
            valores = {
                "municipio": municipio,
                "actor": nombre,
                "afirmaciones": str(len(del_mun)),
                "senales": str(len(demanda)),
            }
            if sentido == "coinciden":
                cierre = f"; el tema que más pide la gente, «{td[0]}», es también del que más habla"
            else:
                cierre = (
                    f"; el tema que más pide la gente, «{td[0]}», no está entre los tres de los que más habla"
                )
            oracion = (
                f"En {municipio}, {nombre} habla sobre todo de {_lista([f'«{t}»' for t in ta])} "
                f"({_plural(len(del_mun), 'afirmación', 'afirmaciones')}); las señales de demanda del "
                "municipio, de "
                f"{_lista([f'«{t}»' for t in td])} ({_plural(len(demanda), 'señal', 'señales')}){cierre}."
            )
            base = (
                "Afirmaciones del actor que nombran el municipio (sin los temas donde nadie propone "
                "gobierno: "
                "biografía, estilo, alianzas, proceso electoral, crítica y visión general) y señales "
                "de demanda "
                "del municipio "
                f"{_periodo(e)}; "
                f"hacen falta {MIN_AFIRMACIONES_MUNICIPIO} afirmaciones y {MIN_SENALES_MUNICIPIO} "
                "señales. Temas por "
                f"conteo: actor {dict(t_actor)}; demanda {dict(t_demanda)}. {NOTA_R10}"
            )
            hallazgos.append(
                HallazgoPropuesto(
                    regla="discurso_contra_demanda",
                    clave_regla=f"discurso_contra_demanda:{actor_id}:{cvegeo}",
                    tipo="discurso_contra_demanda",
                    oracion=oracion,
                    valores=valores,
                    evidencia=(*_ev_afirmaciones(del_mun), *_ev_senales(demanda)),
                    confianza=CONFIANZA,
                    fecha=hoy,
                    caducidad=hoy + timedelta(days=dias),
                    evento_caducidad=f"Cambia de qué habla {nombre} en {municipio} o lo que se pide ahí",
                    base_calculo=base,
                    actores=(actor_id,),
                    municipios=(cvegeo,),
                    datos={
                        "municipio": municipio,
                        "cvegeo": cvegeo,
                        "actor": nombre,
                        "sentido": sentido,
                        "temas_actor": [{"tema": por_clave[t].nombre, "n": t_actor[t]} for t in top_a],
                        "temas_demanda": [{"tema": por_clave[t].nombre, "n": t_demanda[t]} for t in top_d],
                        "afirmaciones": len(del_mun),
                        "senales": len(demanda),
                    },
                )
            )
    return hallazgos


# ---------------------------------------------------------------------------- R-02 percepción por emisor


def percepcion_por_emisor(e: Escucha, d: Discurso, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    nombres = {c.actor_id: c.nombre for c in d.contendientes}
    hallazgos = []
    for actor_id, nombre in sorted(nombres.items()):
        ps = [p for p in e.percepciones if p.actor_id == actor_id and _en(p.fecha, e.desde, e.hasta)]
        if len(ps) < MIN_PERCEPCIONES:
            continue
        tonos = Counter(p.tono for p in ps)
        quien = Counter(p.quien for p in ps)
        orden = sorted(quien, key=lambda q: (-quien[q], q))
        partes = [f"{QUIEN_PERCEPCION.get(q, q.replace('_', ' '))} {quien[q]}" for q in orden]
        valores = {
            "actor": nombre,
            "n": str(len(ps)),
            "meses": str(e.meses),
            **{t: str(tonos[t]) for t in TONOS},
            **{f"quien_{q}": str(quien[q]) for q in orden},
        }
        ciudadania = quien["ciudadania"]
        cierre = " Ninguna viene de la ciudadanía." if ciudadania == 0 else ""
        oracion = (
            f"Sobre {nombre} se registran {_plural(len(ps), 'percepción', 'percepciones')} {_periodo(e)}: "
            f"{_plural(tonos['favorable'], 'favorable', 'favorables')}, "
            f"{_plural(tonos['desfavorable'], 'desfavorable', 'desfavorables')} y "
            f"{_plural(tonos['mixto'], 'mixta', 'mixtas')}. "
            f"Las expresan: {_lista(partes)}.{cierre}"
        )
        base = (
            "Juicios sobre el actor dichos por alguien que no es actor del catálogo (contrato 1.3), "
            f"{_periodo(e)}; "
            f"hacen falta {MIN_PERCEPCIONES}. Describe quién lo publica, no lo que piensa la población. "
            f"{NOTA_R10}"
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="percepcion_por_emisor",
                clave_regla=f"percepcion_por_emisor:{actor_id}",
                tipo="percepcion_por_emisor",
                oracion=oracion,
                valores=valores,
                evidencia=tuple(
                    Evidencia("percepcion", p.id, str(p.id))
                    for p in sorted(ps, key=lambda p: (p.fecha, p.id), reverse=True)[:MAX_EVIDENCIA]
                ),
                confianza=CONFIANZA,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=f"Cambia lo que se dice de {nombre}",
                base_calculo=base,
                actores=(actor_id,),
                datos={
                    "actor": nombre,
                    "n": len(ps),
                    "tonos": {t: tonos[t] for t in TONOS},
                    "quien": [
                        {
                            "quien": QUIEN_PERCEPCION.get(q, q),
                            "clave": q,
                            "n": quien[q],
                            "tonos": {t: sum(p.quien == q and p.tono == t for p in ps) for t in TONOS},
                        }
                        for q in orden
                    ],
                    "meses": e.meses,
                },
            )
        )
    return hallazgos


def reglas_escucha(e: Escucha | None, d: Discurso, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    if e is None:
        return []
    return [
        *dolores_sin_voz(e, d, hoy=hoy, dias=dias),
        *dolores_persistentes(e, hoy=hoy, dias=dias),
        *dolores_que_crecen(e, hoy=hoy, dias=dias),
        *discurso_contra_demanda(e, d, hoy=hoy, dias=dias),
        *percepcion_por_emisor(e, d, hoy=hoy, dias=dias),
    ]


__all__ = [
    "REGLAS_ESCUCHA",
    "AfirmacionOtro",
    "Escucha",
    "PercepcionEscucha",
    "SenalEscucha",
    "discurso_contra_demanda",
    "dolores_persistentes",
    "dolores_que_crecen",
    "dolores_sin_voz",
    "habla_del_asunto",
    "percepcion_por_emisor",
    "raices",
    "reglas_escucha",
]
