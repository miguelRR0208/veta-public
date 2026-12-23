"""Modo lectura de «Entorno político» (UI-08; 9 dic 2026, maqueta `modo-lectura-v1.html`).

Lo que el candidato y su equipo leen en dos minutos, en el teléfono: qué se movió esta semana (en frases),
qué se dice de él, sus flancos (cifras que no se sostienen y temas donde le ganan la propuesta) y qué hacen
sus rivales. Junta en una sola lectura lo que la pantalla completa pide por separado, para no hacer una
petición por bloque y para poder reutilizarlo como entregable.

Solo elige y ordena lo que ya está en la base (R11): la frase con más sustancia de cada alerta, los juicios en
contra, las cifras que difieren del dato oficial, las versiones de un mismo dato y los temas con propuesta. No
sugiere qué decir ni qué hacer (R7); es señal de quien publica, no encuesta (R10). Nada aquí escribe.
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import date

from veta.entorno.aplicacion import conversacion as conv
from veta.entorno.aplicacion.consultas_verificacion import CifraConFuente, Consistencia
from veta.entorno.puertos.conversacion import DetalleMencion, LectorConversacion, PercepcionLeida

# Tipos de afirmación con sustancia (un dato, una propuesta, un juicio); los genéricos van después.
TIPOS_CON_SUSTANCIA = frozenset(
    {"dato_citado", "propuesta", "compromiso", "ataque", "defensa", "diagnostico"}
)
ESTADO_DIFIERE = "difiere"
ESTADO_INCONSISTENTE = "inconsistente_consigo_mismo"
MOVIDAS = 3  # alertas que se cuentan
CITAS_POR_RIVAL = 30  # de dónde se elige su frase
JUICIOS = 3  # juicios en contra y a favor que se muestran
PARTIDO_PROPIO = "partido_propio"


# --- reglas puras


def con_sustancia(frases: Sequence[DetalleMencion]) -> list[DetalleMencion]:
    """De más a menos sustancia: tipo con sustancia, cita directa y lo más reciente."""
    return sorted(
        frases,
        key=lambda d: (
            d.tipo not in TIPOS_CON_SUSTANCIA,
            d.forma != "cita_directa",
            -d.fecha.toordinal(),
            d.clave,
        ),
    )


@dataclass(frozen=True)
class Version:
    """Una vez que dijo un dato: su valor, cuándo y dónde."""

    valor: str
    valor_maximo: str | None
    unidad: str
    cita: DetalleMencion | None
    fecha: date


@dataclass(frozen=True)
class DatoConVersiones:
    """Un mismo dato que ha dicho de varias formas (cifras «inconsistentes consigo mismo»)."""

    clave: str  # indicador_texto del dato (p. ej. empleados_empresas_propias)
    versiones: tuple[Version, ...]  # en orden de fecha

    @property
    def valores_distintos(self) -> int:
        return len({(v.valor, v.valor_maximo) for v in self.versiones})


def versiones_de_datos(
    cifras: Sequence[CifraConFuente], citas: dict[str, DetalleMencion]
) -> list[DatoConVersiones]:
    """Agrupa las cifras inconsistentes consigo mismas por el dato que miden (`indicador_texto`), uniendo
    además las que el cotejo liga entre sí (`inconsistente_con`). Solo quedan los datos con dos valores
    distintos o más."""
    inconsistentes = [c.cifra for c in cifras if c.cifra.estado == ESTADO_INCONSISTENTE]
    padre = {c.cifra_id: c.cifra_id for c in inconsistentes}

    def raiz(x: str) -> str:
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    def unir(a: str, b: str) -> None:
        if a in padre and b in padre:
            padre[raiz(a)] = raiz(b)

    por_dato: dict[str, str] = {}
    for c in inconsistentes:
        clave = c.indicador_texto.strip().lower()
        if clave in por_dato:
            unir(c.cifra_id, por_dato[clave])
        else:
            por_dato[clave] = c.cifra_id
        for otra in c.cotejo.get("inconsistente_con", []) or []:
            unir(c.cifra_id, str(otra))
    grupos: dict[str, list] = {}
    for c in inconsistentes:
        grupos.setdefault(raiz(c.cifra_id), []).append(c)
    salida = []
    for lista in grupos.values():
        versiones = tuple(
            sorted(
                (
                    Version(
                        str(c.valor),
                        str(c.valor_maximo) if c.valor_maximo is not None else None,
                        c.unidad,
                        citas.get(c.afirmacion_id),
                        c.fecha_cita,
                    )
                    for c in lista
                ),
                key=lambda v: v.fecha,
            )
        )
        dato = DatoConVersiones(lista[0].indicador_texto, versiones)
        if dato.valores_distintos >= 2:
            salida.append(dato)
    return sorted(
        salida, key=lambda d: (-d.valores_distintos, -max(v.fecha for v in d.versiones).toordinal())
    )


@dataclass(frozen=True)
class TemaPropuesta:
    tema: str
    descripcion: str
    quienes: tuple[tuple[str, str | None], ...]  # (actor, concreción más alta) de quienes proponen


def temas_de_propuesta(t: conv.Temas, actor: str) -> tuple[list[TemaPropuesta], list[TemaPropuesta]]:
    """(temas donde otro contendiente propone y el actor no, temas que solo el actor propone), sin los temas
    que la campaña excluye de «vacío» (coalición, proceso electoral…)."""
    te_ganan, solo_suyos = [], []
    for f in t.filas:
        if f.excluido_de_vacio:
            continue
        proponen = tuple(
            (c, f.celdas[c].concrecion)
            for c in t.contendientes
            if c in f.celdas and f.celdas[c].propuestas > 0
        )
        suyo = any(c == actor for c, _ in proponen)
        otros = tuple(x for x in proponen if x[0] != actor)
        if otros and not suyo:
            te_ganan.append(TemaPropuesta(f.tema, f.descripcion, otros))
        elif suyo and not otros:
            solo_suyos.append(TemaPropuesta(f.tema, f.descripcion, ((actor, f.celdas[actor].concrecion),)))
    return te_ganan, solo_suyos


# --- el resumen


@dataclass(frozen=True)
class Movida:
    alcance: str
    dimension: str
    sujeto: str
    cvegeo: str | None
    conteo: int
    previos: tuple[int, ...]
    promedio: str
    frase: DetalleMencion | None


@dataclass(frozen=True)
class DeCandidato:
    total: int
    por_tono: dict[str, int]
    favorables_de_su_partido: int
    en_contra: tuple[PercepcionLeida, ...]
    a_favor_fuera_de_su_partido: tuple[PercepcionLeida, ...]
    lo_nombran_rivales: int


@dataclass(frozen=True)
class CifraDiferente:
    cifra_id: str
    valor: str
    valor_maximo: str | None
    unidad: str
    valor_oficial: str
    diferencia_relativa: str | None
    indicador: str  # nombre del indicador oficial
    fuente: str
    fecha: date
    cita: DetalleMencion | None


@dataclass(frozen=True)
class RivalEnLectura:
    actor: str
    afirmaciones: int
    ultima: date | None
    frase: DetalleMencion | None
    por_tono: dict[str, int]
    en_contra: PercepcionLeida | None
    propuestas: int


@dataclass(frozen=True)
class Lectura:
    semana: date
    fin: date
    periodo: conv.Periodo
    candidato: str | None
    movidas: tuple[Movida, ...]
    de_candidato: DeCandidato | None
    difieren: tuple[CifraDiferente, ...]
    versiones: tuple[DatoConVersiones, ...]
    te_ganan: tuple[TemaPropuesta, ...]
    solo_suyos: tuple[TemaPropuesta, ...]
    rivales: tuple[RivalEnLectura, ...]


def _movidas(ctx: conv.Contexto, alertas: conv.Alertas, lec: LectorConversacion) -> list[Movida]:
    contendientes = set(ctx.contendientes)
    elegidas = sorted(
        (a for a in alertas.alertas if a.dimension == "tema" or a.sujeto in contendientes),
        key=lambda a: (a.alcance == "municipal", -a.conteo),
    )[:MOVIDAS]
    detalle = conv.citas([k for a in elegidas for k in a.claves], lector=lec)
    return [
        Movida(
            a.alcance,
            a.dimension,
            a.sujeto,
            a.cvegeo,
            a.conteo,
            tuple(a.previos),
            str(a.promedio),
            next(iter(con_sustancia([detalle[k] for k in a.claves if k in detalle])), None),
        )
        for a in elegidas
    ]


def _de_candidato(
    ctx: conv.Contexto, per: conv.Periodo, lec: LectorConversacion, nombran: int
) -> DeCandidato | None:
    if not ctx.candidato:
        return None
    p = conv.percepcion(per, sobre=ctx.candidato, limite=500, lector=lec)
    propios = sum(1 for x in p.recientes if x.quien == PARTIDO_PROPIO and x.tono == "favorable")
    return DeCandidato(
        total=p.total,
        por_tono=p.por_tono,
        favorables_de_su_partido=propios,
        en_contra=tuple(x for x in p.recientes if x.tono != "favorable")[:JUICIOS],
        a_favor_fuera_de_su_partido=tuple(
            x for x in p.recientes if x.tono == "favorable" and x.quien != PARTIDO_PROPIO
        )[:JUICIOS],
        lo_nombran_rivales=nombran,
    )


def _flancos(
    consistencia: Consistencia | None, lec: LectorConversacion
) -> tuple[list[CifraDiferente], list[DatoConVersiones]]:
    if consistencia is None:
        return [], []
    cifras = consistencia.cifras
    citas = conv.citas([c.cifra.afirmacion_id for c in cifras], lector=lec)
    difieren = [
        CifraDiferente(
            cifra_id=c.cifra.cifra_id,
            valor=str(c.cifra.valor),
            valor_maximo=str(c.cifra.valor_maximo) if c.cifra.valor_maximo is not None else None,
            unidad=c.cifra.unidad,
            valor_oficial=str(c.cifra.valor_oficial),
            diferencia_relativa=(
                str(c.cifra.cotejo["diferencia_relativa"])
                if c.cifra.cotejo.get("diferencia_relativa") is not None
                else None
            ),
            indicador=c.valores[0].indicador_nombre if c.valores else (c.cifra.indicador or ""),
            fuente=c.cifra.fuente_oficial or "",
            fecha=c.cifra.fecha_cita,
            cita=citas.get(c.cifra.afirmacion_id),
        )
        for c in cifras
        # Difiere de un valor oficial que sí está; un «difiere» sin valor oficial no se puede contrastar aquí.
        if c.cifra.estado == ESTADO_DIFIERE and c.cifra.valor_oficial is not None and not c.cifra.motivo
    ]
    return sorted(difieren, key=lambda x: x.fecha, reverse=True), versiones_de_datos(cifras, citas)


def _rivales(
    ctx: conv.Contexto, per: conv.Periodo, todas: Collection, t: conv.Temas, lec: LectorConversacion
) -> list[RivalEnLectura]:
    salida = []
    for r in ctx.rivales:
        m = conv.menciones_de(ctx, r, per, todas, limite=CITAS_POR_RIVAL, lector=lec)
        p = conv.percepcion(per, sobre=r, limite=50, lector=lec)
        salida.append(
            RivalEnLectura(
                actor=r,
                afirmaciones=m.dice.afirmaciones,
                ultima=m.base.ultima,
                frase=next(iter(con_sustancia(m.recientes_dice)), None),
                por_tono=p.por_tono,
                en_contra=next((x for x in p.recientes if x.tono != "favorable"), None),
                propuestas=sum(f.celdas[r].propuestas for f in t.filas if r in f.celdas),
            )
        )
    # Primero quien tiene actividad, de más a menos afirmaciones.
    return sorted(salida, key=lambda x: (x.afirmaciones == 0, -x.afirmaciones))


def lectura(
    ctx: conv.Contexto,
    per: conv.Periodo,
    *,
    hoy: date,
    consistencia: Callable[[str], Consistencia] | None = None,
    lector: LectorConversacion | None = None,
) -> Lectura:
    lec = conv.lector_actual(lector)
    alertas = conv.alertas(ctx, hoy=hoy, lector=lec)
    todas = lec.menciones(per.desde, per.hasta)
    t = conv.temas(ctx, per, lector=lec)
    nombran = (
        conv.menciones_de(ctx, ctx.candidato, per, todas, limite=0, lector=lec).dicen_de.afirmaciones
        if ctx.candidato
        else 0
    )
    difieren, versiones = _flancos(
        consistencia(ctx.candidato) if consistencia and ctx.candidato else None, lec
    )
    te_ganan, solo_suyos = temas_de_propuesta(t, ctx.candidato) if ctx.candidato else ([], [])
    return Lectura(
        semana=alertas.semana,
        fin=alertas.fin,
        periodo=per,
        candidato=ctx.candidato,
        movidas=tuple(_movidas(ctx, alertas, lec)),
        de_candidato=_de_candidato(ctx, per, lec, nombran),
        difieren=tuple(difieren),
        versiones=tuple(versiones),
        te_ganan=tuple(te_ganan),
        solo_suyos=tuple(solo_suyos),
        rivales=tuple(_rivales(ctx, per, todas, t, lec)),
    )
