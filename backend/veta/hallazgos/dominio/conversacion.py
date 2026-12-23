"""Reglas de la conversación del motor (E9, sesión 3; RF-G-10, RF-M3-03, ADR-019). Puro, sin Django.

- `alerta`: un hallazgo por cada alerta de la semana cerrada que calcula entorno (estatal y por
  municipio, decisión del 11 nov): lo que publica un contendiente, lo que otros publican sobre él o lo que se
  publica de un tema llega a `umbral` veces su promedio anterior y al mínimo absoluto. La oración lleva los
  conteos absolutos (ADR-019), que son las afirmaciones de su evidencia. Confianza baja si sin el medio
  propio no llegaría al mínimo (R8). Las del tema sin clasificar («No cabe en los anteriores») no
  entran (fase 4, dic 2026): que suba no dice de qué se habla. Clave por semana: la regla solo revisa la
  semana evaluada; las de semanas anteriores siguen hasta su caducidad (`alcance`).
- `ataque_nuevo`: un contendiente ataca a un blanco (los compuestos ya vienen separados) al que no había
  atacado en los `dias_ventana` días anteriores. Si los datos de ese actor empiezan después del inicio de esa
  ventana, la oración y la base lo dicen y la confianza es baja (decisión del 11 nov). Un hallazgo por par y
  fecha de inicio; la evidencia son los ataques de ese día. Solo se proponen los de la ventana del discurso.

- `ataque_intensificado` (8 dic 2026, a pedido del usuario): un contendiente ataca al mismo blanco en una
  semana cerrada al menos `minimo` veces y `umbral` veces su promedio de las `ventana` semanas anteriores (los
  mismos parámetros de las alertas, ADR-019). Solo si ya lo había atacado antes y esa semana no empieza un
  ataque nuevo (para no decir dos veces lo mismo). Se revisan las semanas cerradas de la ventana del discurso;
  clave por par y semana. Confianza baja si sin el medio propio no llegaría al mínimo (R8) o si los datos del
  actor no cubren las semanas anteriores.

Todo describe a quien publica, no a la población (R10). Las reglas no interpretan: no dicen si un ataque o una
alerta es un riesgo (R7, R11).
"""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from veta.compartido.cifras import cifra

from .hallazgo import Evidencia, HallazgoPropuesto, numero
from .motor import TEMA_SIN_CLASIFICAR

REGLAS_CONVERSACION = ("alerta", "ataque_nuevo", "ataque_intensificado")
AVISO_R10 = "Señales de quien publica, no medición de opinión ni encuesta (R10)."


def _plural(n: int, uno: str, varios: str) -> str:
    return uno if n == 1 else varios


# --- alertas


@dataclass(frozen=True)
class AlertaConversacion:
    """Una alerta ya calculada por entorno (ADR-019), con los ids de su evidencia."""

    alcance: str  # estatal o municipal
    dimension: str  # actor (lo que publica), sobre (lo que otros publican de él) o tema
    sujeto: str  # clave del actor o del tema
    nombre: str  # legible
    actor_id: int | None
    tema_id: int | None
    cvegeo: str | None
    municipio: str | None
    inicio: date
    fin: date
    semanas: int  # semanas del bloque (1 en las estatales)
    conteo: int
    previos: tuple[int, ...]  # del bloque más antiguo al más cercano
    promedio: Decimal
    umbral: Decimal
    minimo: int
    medio_propio: int
    afirmaciones: tuple[tuple[int, str], ...]  # (id, afirmacion_id)
    documentos: int


def clave_alerta(semana: date, a: AlertaConversacion) -> str:
    base = f"alerta:{semana.isoformat()}:{a.alcance}:{a.dimension}:{a.sujeto}"
    return f"{base}:{a.cvegeo}" if a.cvegeo else base


def de_la_semana(semana: date) -> Callable[[str], bool]:
    """Alcance de una corrida de alertas: solo las claves de la semana evaluada."""
    return lambda clave: clave.split(":")[1] == semana.isoformat()


def _quien(a: AlertaConversacion) -> str:
    if a.dimension == "actor":
        return f"lo que publica {a.nombre}"
    if a.dimension == "sobre":
        return f"lo que otros actores publican sobre {a.nombre}"
    return f"lo que se publica del tema «{a.nombre}»"


def alertas(
    xs: Iterable[AlertaConversacion],
    *,
    semana: date,
    hoy: date,
    dias: int,
    contendientes: Collection[int] | None = None,
) -> list[HallazgoPropuesto]:
    """Las alertas de un actor (lo que publica o lo que publican de él) solo entran si es contendiente de la
    campaña (como las demás reglas del discurso); las de tema, todas."""
    hallazgos = []
    for a in xs:
        if contendientes is not None and a.dimension != "tema" and a.actor_id not in contendientes:
            continue
        if a.dimension == "tema" and a.sujeto == TEMA_SIN_CLASIFICAR:
            continue
        n = len(a.previos)
        valores = {
            "inicio": a.inicio.isoformat(),
            "fin": a.fin.isoformat(),
            "conteo": str(a.conteo),
            "promedio": cifra(a.promedio),
            "previos": ", ".join(str(x) for x in a.previos),
            "anteriores": str(n),
            "semanas": str(a.semanas),
            "umbral": cifra(a.umbral),
            "minimo": str(a.minimo),
            "medio_propio": str(a.medio_propio),
            "documentos": str(a.documentos),
            "sujeto": a.nombre,
        }
        if a.alcance == "estatal":
            periodo = f"la semana del {a.inicio.isoformat()} al {a.fin.isoformat()}"
            antes = f"las {n} {_plural(n, 'semana anterior', 'semanas anteriores')}"
            lugar = ""
        else:
            valores["municipio"] = a.municipio or a.cvegeo or ""
            periodo = f"las {a.semanas} semanas del {a.inicio.isoformat()} al {a.fin.isoformat()}"
            antes = (
                f"{_plural(n, 'el bloque anterior', f'los {n} bloques anteriores')} de {a.semanas} semanas"
            )
            lugar = f" en {valores['municipio']}"
        oracion = (
            f"En {periodo}{lugar}, {_quien(a)} llegó a {a.conteo} "
            f"{_plural(a.conteo, 'afirmación', 'afirmaciones')}, contra un promedio de {valores['promedio']} "
            f"en {antes}"
        )
        if a.medio_propio:
            oracion += f" ({a.medio_propio} de medio propio)"
        independientes = a.conteo - a.medio_propio
        base = (
            "Semana de lunes a domingo por fecha de publicación del documento; solo semanas cerradas. Alerta "
            f"si llega a {valores['umbral']} veces el promedio de {antes} y a por lo menos {a.minimo} "
            f"afirmaciones. Conteos anteriores, del más antiguo al más cercano: {valores['previos']}. "
            f"{a.documentos} {_plural(a.documentos, 'documento', 'documentos')}; {a.medio_propio} "
            f"afirmaciones de medio propio, que no son cobertura independiente (R8). {AVISO_R10}"
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="alerta",
                clave_regla=clave_alerta(semana, a),
                tipo="alerta",
                oracion=oracion + ".",
                valores=valores,
                evidencia=tuple(Evidencia("afirmacion", i, k) for i, k in a.afirmaciones),
                confianza="baja" if independientes < max(a.minimo, 1) else "media",
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad="Cierra otra semana con datos nuevos",
                base_calculo=base,
                marcas=("medio_propio",) if a.medio_propio else (),
                actores=(a.actor_id,) if a.actor_id is not None else (),
                temas=(a.tema_id,) if a.tema_id is not None else (),
                municipios=(a.cvegeo,) if a.cvegeo else (),
                datos={
                    "alcance": a.alcance,
                    "dimension": a.dimension,
                    "sujeto": a.sujeto,
                    "nombre": a.nombre,
                    "actor_id": a.actor_id,
                    "cvegeo": a.cvegeo,
                    "municipio": a.municipio,
                    "inicio": a.inicio.isoformat(),
                    "fin": a.fin.isoformat(),
                    "semanas": a.semanas,
                    "conteo": a.conteo,
                    "previos": list(a.previos),
                    "promedio": numero(a.promedio),
                    "umbral": numero(a.umbral),
                    "medio_propio": a.medio_propio,
                    "documentos": a.documentos,
                },
            )
        )
    return hallazgos


# --- ataque nuevo


@dataclass(frozen=True)
class AtaqueDiscurso:
    """Una afirmación de tipo ataque contra un blanco (una por blanco si el blanco es compuesto)."""

    afirmacion_id: int
    clave: str
    actor_id: int
    blanco: str  # clave del blanco
    blanco_nombre: str
    fecha: date  # de publicación
    medio_propio: bool
    verificada: bool
    blanco_actor_id: int | None = None


def clave_ataque(actor_id: int, blanco: str, fecha: date) -> str:
    return f"ataque_nuevo:{actor_id}:{blanco}:{fecha.isoformat()}"


def en_la_ventana(desde: date, hoy: date) -> Callable[[str], bool]:
    """Alcance de una corrida de ataques: solo los que empiezan dentro de la ventana evaluada."""
    return lambda clave: desde <= date.fromisoformat(clave.rsplit(":", 1)[1]) <= hoy


def _episodios(fechas: Sequence[date], dias_ventana: int) -> list[date]:
    """Fechas en que empieza un ataque nuevo: sin otro igual en los `dias_ventana` días anteriores."""
    inicios: list[date] = []
    anterior: date | None = None
    for f in sorted(set(fechas)):
        if anterior is None or anterior < f - timedelta(days=dias_ventana):
            inicios.append(f)
        anterior = f
    return inicios


def ataques_nuevos(
    ataques: Iterable[AtaqueDiscurso],
    *,
    nombres: Mapping[int, str],
    datos_desde: Mapping[int, date],
    desde: date,
    hoy: date,
    dias_ventana: int,
    dias: int,
) -> list[HallazgoPropuesto]:
    """`nombres`: los contendientes de la campaña (solo ellos cuentan como quien ataca). `datos_desde`: la
    primera fecha de publicación con datos de cada actor."""
    pares: dict[tuple[int, str], list[AtaqueDiscurso]] = defaultdict(list)
    for x in ataques:
        if x.actor_id in nombres:
            pares[(x.actor_id, x.blanco)].append(x)
    hallazgos = []
    for (actor, _), lista in sorted(pares.items()):
        for inicio in _episodios([x.fecha for x in lista], dias_ventana):
            if not desde <= inicio <= hoy:
                continue
            del_dia = sorted((x for x in lista if x.fecha == inicio), key=lambda x: x.clave)
            antes = max((x.fecha for x in lista if x.fecha < inicio), default=None)
            hallazgos.append(
                _ataque(
                    del_dia, nombres[actor], datos_desde.get(actor, inicio), dias_ventana, hoy, dias, antes
                )
            )
    return hallazgos


def _ataque(
    del_dia: Sequence[AtaqueDiscurso],
    nombre: str,
    primera: date,
    dias_ventana: int,
    hoy: date,
    dias: int,
    anterior: date | None = None,
) -> HallazgoPropuesto:
    x = del_dia[0]
    completo = primera <= x.fecha - timedelta(days=dias_ventana)
    valores = {
        "actor": nombre,
        "blanco": x.blanco_nombre,
        "fecha": x.fecha.isoformat(),
        "dias": str(dias_ventana),
        "datos_desde": primera.isoformat(),
        "afirmaciones": str(len(del_dia)),
    }
    oracion = f"{nombre} atacó a «{x.blanco_nombre}» el {x.fecha.isoformat()}; "
    if completo:
        oracion += f"no lo había hecho en los {dias_ventana} días anteriores."
        confianza = "alta" if all(a.verificada for a in del_dia) else "media"
    else:
        oracion += (
            f"no lo había hecho antes en los datos, que empiezan el {primera.isoformat()}, menos de "
            f"{dias_ventana} días antes."
        )
        confianza = "baja"
    propios = sum(a.medio_propio for a in del_dia)
    base = (
        f"Ataques de {nombre} con blanco «{x.blanco_nombre}» por fecha de publicación del documento (un "
        f"blanco compuesto cuenta por separado). Nuevo si no hubo otro igual en los {dias_ventana} días "
        "anteriores. "
        f"Los datos de {nombre} empiezan el {primera.isoformat()}"
        + ("." if completo else ": no alcanzan para saber si el ataque es nuevo de verdad.")
        + f" Ese día: {len(del_dia)} {_plural(len(del_dia), 'afirmación', 'afirmaciones')}, {propios} de "
        "medio propio (R8)."
    )
    actores = (x.actor_id,) + ((x.blanco_actor_id,) if x.blanco_actor_id not in (None, x.actor_id) else ())
    return HallazgoPropuesto(
        regla="ataque_nuevo",
        clave_regla=clave_ataque(x.actor_id, x.blanco, x.fecha),
        tipo="ataque_nuevo",
        oracion=oracion,
        valores=valores,
        evidencia=tuple(Evidencia("afirmacion", a.afirmacion_id, a.clave) for a in del_dia),
        confianza=confianza,
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        evento_caducidad="Llega un paquete o un lote nuevo del discurso",
        base_calculo=base,
        marcas=("medio_propio",) if propios else (),
        actores=tuple(a for a in actores if a is not None),
        datos={
            "actor_id": x.actor_id,
            "actor": nombre,
            "blanco": x.blanco,
            "blanco_nombre": x.blanco_nombre,
            "fecha": x.fecha.isoformat(),
            "ataque_anterior": anterior.isoformat() if anterior else None,
            "datos_desde": primera.isoformat(),
            "dias_ventana": dias_ventana,
            "completo": completo,
            "afirmaciones": len(del_dia),
            "medio_propio": propios,
        },
    )


def datos_de_alerta(valores: Mapping[str, str]) -> dict[str, Any]:
    """Los `datos` de la tarjeta de una alerta guardada antes del 8 dic 2026 (sin `datos`), a partir de sus
    `valores`: las alertas de semanas pasadas ya no las vuelve a proponer ninguna corrida."""

    def entero(clave: str) -> int | None:
        texto = valores.get(clave, "").replace(",", "")
        return int(texto) if texto.isdigit() else None

    def decimal(clave: str) -> float | None:
        texto = valores.get(clave, "").replace(",", "")
        try:
            return float(texto)
        except ValueError:
            return None

    previos = [int(x) for x in valores.get("previos", "").replace(" ", "").split(",") if x.isdigit()]
    return {
        "alcance": "municipal" if valores.get("municipio") else "estatal",
        "nombre": valores.get("sujeto"),
        "municipio": valores.get("municipio"),
        "inicio": valores.get("inicio"),
        "fin": valores.get("fin"),
        "semanas": entero("semanas"),
        "conteo": entero("conteo"),
        "previos": previos,
        "promedio": decimal("promedio"),
        "umbral": decimal("umbral"),
        "medio_propio": entero("medio_propio"),
        "documentos": entero("documentos"),
    }


# --- ataque intensificado


def _lunes(d: date) -> date:
    return d - timedelta(days=d.weekday())


def clave_intensificado(actor_id: int, blanco: str, semana: date) -> str:
    return f"ataque_intensificado:{actor_id}:{blanco}:{semana.isoformat()}"


def ataques_intensificados(
    ataques: Iterable[AtaqueDiscurso],
    *,
    nombres: Mapping[int, str],
    datos_desde: Mapping[int, date],
    desde: date,
    hoy: date,
    ventana: int,
    umbral: Decimal,
    minimo: int,
    dias_ventana: int,
    dias: int,
) -> list[HallazgoPropuesto]:
    """Semanas (de lunes a domingo, solo cerradas, que empiezan en la ventana del discurso) en que un
    contendiente atacó a un blanco más que de costumbre."""
    pares: dict[tuple[int, str], list[AtaqueDiscurso]] = defaultdict(list)
    for x in ataques:
        if x.actor_id in nombres:
            pares[(x.actor_id, x.blanco)].append(x)
    ultima = _lunes(hoy) - timedelta(days=7)  # lunes de la última semana cerrada
    hallazgos = []
    for (actor, _), lista in sorted(pares.items()):
        nuevos = {_lunes(f) for f in _episodios([x.fecha for x in lista], dias_ventana)}
        por_semana: dict[date, list[AtaqueDiscurso]] = defaultdict(list)
        for x in lista:
            por_semana[_lunes(x.fecha)].append(x)
        for semana in sorted(por_semana):
            if not (desde <= semana <= ultima) or semana in nuevos:
                continue
            de_la_semana = sorted(por_semana[semana], key=lambda x: (x.fecha, x.clave))
            conteo = len(de_la_semana)
            previos = tuple(
                len(por_semana.get(semana - timedelta(weeks=k), [])) for k in range(ventana, 0, -1)
            )
            promedio = Decimal(sum(previos)) / ventana
            if conteo < minimo or Decimal(conteo) < umbral * promedio:
                continue
            if not any(x.fecha < semana for x in lista):
                continue  # nunca lo había atacado: eso es un ataque nuevo
            hallazgos.append(
                _intensificado(
                    de_la_semana, nombres[actor], semana, previos, promedio, umbral, minimo,
                    datos_desde.get(actor, semana), hoy, dias,
                )
            )  # fmt: skip
    return hallazgos


def _intensificado(
    del_periodo: Sequence[AtaqueDiscurso],
    nombre: str,
    semana: date,
    previos: tuple[int, ...],
    promedio: Decimal,
    umbral: Decimal,
    minimo: int,
    primera: date,
    hoy: date,
    dias: int,
) -> HallazgoPropuesto:
    x = del_periodo[0]
    fin = semana + timedelta(days=6)
    conteo, n = len(del_periodo), len(previos)
    propios = sum(a.medio_propio for a in del_periodo)
    completo = primera <= semana - timedelta(weeks=n)
    valores = {
        "actor": nombre,
        "blanco": x.blanco_nombre,
        "inicio": semana.isoformat(),
        "fin": fin.isoformat(),
        "conteo": str(conteo),
        "promedio": cifra(promedio),
        "previos": ", ".join(str(v) for v in previos),
        "anteriores": str(n),
        "umbral": cifra(umbral),
        "minimo": str(minimo),
        "medio_propio": str(propios),
        "datos_desde": primera.isoformat(),
    }
    oracion = (
        f"En la semana del {semana.isoformat()} al {fin.isoformat()}, {nombre} atacó a "
        f"«{x.blanco_nombre}» en {conteo} {_plural(conteo, 'afirmación', 'afirmaciones')}, contra un "
        f"promedio de {valores['promedio']} en "
        f"{_plural(n, 'la semana anterior', f'las {n} semanas anteriores')}"
    )
    if propios:
        oracion += f" ({propios} de medio propio)"
    base = (
        f"Ataques de {nombre} con blanco «{x.blanco_nombre}» por semana de lunes a domingo (fecha de "
        "publicación; solo semanas cerradas; un blanco compuesto cuenta por separado). Se marca si llega a "
        f"{valores['umbral']} veces el promedio de las {n} semanas anteriores y a por lo menos {minimo} "
        "afirmaciones, si ya lo había atacado antes y si esa semana no empieza un ataque nuevo. Conteos "
        f"anteriores, del más antiguo al más cercano: {valores['previos']}. Los datos de {nombre} "
        f"empiezan el {primera.isoformat()}"
        + ("." if completo else ": no cubren todas las semanas anteriores.")
        + f" {propios} afirmaciones de medio propio, que no son cobertura independiente (R8). {AVISO_R10}"
    )
    baja = (conteo - propios) < max(minimo, 1) or not completo
    actores = (x.actor_id,) + ((x.blanco_actor_id,) if x.blanco_actor_id not in (None, x.actor_id) else ())
    return HallazgoPropuesto(
        regla="ataque_intensificado",
        clave_regla=clave_intensificado(x.actor_id, x.blanco, semana),
        tipo="ataque_intensificado",
        oracion=oracion + ".",
        valores=valores,
        evidencia=tuple(Evidencia("afirmacion", a.afirmacion_id, a.clave) for a in del_periodo),
        confianza="baja" if baja else "media",
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        evento_caducidad="Llega un paquete o un lote nuevo del discurso",
        base_calculo=base,
        marcas=("medio_propio",) if propios else (),
        actores=tuple(a for a in actores if a is not None),
        datos={
            "actor_id": x.actor_id,
            "actor": nombre,
            "blanco": x.blanco,
            "blanco_nombre": x.blanco_nombre,
            "inicio": semana.isoformat(),
            "fin": fin.isoformat(),
            "conteo": conteo,
            "previos": list(previos),
            "promedio": numero(promedio),
            "medio_propio": propios,
            "datos_desde": primera.isoformat(),
            "completo": completo,
        },
    )


def de_la_ventana(desde: date, hoy: date) -> Callable[[str], bool]:
    """Alcance de una corrida de ataques intensificados: las semanas que empiezan en la ventana evaluada."""
    return lambda clave: desde <= date.fromisoformat(clave.rsplit(":", 1)[1]) <= hoy
