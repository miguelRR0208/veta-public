"""Consultas estatales de gira para la API (E11; RF-M2-01, RF-M2-02, RF-M2-04; UI-07 y UI-14).

- **Visitas del estado:** con filtros de actor, municipio y periodo; cada visita lleva los temas tratados
  (afirmaciones de su documento hechas por sus actores) y su municipio. Es lo que publica la prensa, no la
  agenda de nadie.
- **Cobertura contra prioridad:** la cobertura del actor elegido (el candidato por omisión) frente al índice
  de prioridad de la campaña; los N primeros sin visita y, aparte, los municipios sin índice. Para un rival se
  ve la misma lista, con la prioridad de la campaña (decisión del 12 nov).
- **Demanda estatal:** rankings por tema y por municipio en documentos distintos, con medio propio aparte
  (R8) y la nota R10; con campaña activa, el cruce con los indicadores que la campaña asignó a cada tema.
- **Lo que se comenta en redes** (4 dic 2026): las citas verificadas de redes por grupo o página, de la más
  reciente a la más antigua, con los filtros de periodo, quién lo dice, fuente, municipio y tema.

Solo lectura; lo que es de una campaña corre en el contexto de la petición (RT-05).
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction

from veta.compartido.periodos import desde_meses
from veta.gira.dominio.citas_redes import (
    CITAS_POR_PAGINA,
    FuenteRedes,
    PaginaCitas,
    citas_redes,
    fuentes_redes,
    opciones_citas,
)
from veta.gira.dominio.cobertura import Conteo, FilaCobertura, Prioritario, dias_desde, prioritarios
from veta.gira.dominio.demanda import (
    NOTA_CRUCE,
    NOTA_R10,
    DemandaEstatal,
    FilaCruce,
    IndicadorDelTema,
    agregar,
    cruzar,
)
from veta.gira.dominio.problemas import (
    NOTA_HONESTIDAD,
    NOTA_REDES,
    PercepcionLeida,
    Problema,
    Redes,
    ResumenMunicipio,
    SenalDetalle,
    clave_asunto,
    filtrar_percepciones,
    filtrar_senales,
    fuente_de,
    problemas,
    redes,
    resumen_municipios,
    sin_cobertura,
)
from veta.gira.dominio.visitas import temas_tratados
from veta.gira.puertos.consultas import BaseActor, LectorConsultasGira
from veta.gira.puertos.lectura import VisitaLeida
from veta.plataforma.aplicacion import catalogo_actores, configuracion

__all__ = [
    "AVISO_GIRA",
    "NOTA_CRUCE",
    "NOTA_HONESTIDAD",
    "NOTA_R10",
    "NOTA_REDES",
    "ActorNoValido",
    "EscuchaParaHallazgos",
    "clave_de_asunto",
    "cobertura_contra_prioridad",
    "configurar",
    "demanda_estatal",
    "escucha_para_hallazgos",
    "fuente_de_senal",
    "lo_que_se_comenta",
    "visitas_estado",
]

AVISO_GIRA = "Solo lo que publica la prensa: no es la agenda de nadie."
MESES_PERMITIDOS = (0, 3, 6, 12)


class ActorNoValido(LookupError):
    pass


_lector: LectorConsultasGira | None = None


def configurar(lector: LectorConsultasGira | None) -> None:
    global _lector
    _lector = lector


def _actual(lector: LectorConsultasGira | None) -> LectorConsultasGira:
    if lector is not None:
        return lector
    if _lector is None:
        raise RuntimeError("Consultas de gira sin configurar: GiraConfig.ready() debe llamar a configurar()")
    return _lector


# ------------------------------------------------------------------------------------------------ visitas


@dataclass(frozen=True)
class VisitaConTemas:
    visita: VisitaLeida
    municipio: str
    temas: Conteo


@dataclass(frozen=True)
class VisitasEstado:
    total: int
    con_fecha_de_publicacion: int
    en_medio_propio: int
    municipios: int
    por_mes: tuple[tuple[str, int], ...]
    visitas: tuple[VisitaConTemas, ...] = field(default_factory=tuple)


def visitas_estado(
    actor: str | None = None,
    cvegeo: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    *,
    lector: LectorConsultasGira | None = None,
) -> VisitasEstado:
    lec = _actual(lector)
    visitas = lec.visitas_estado(actor, cvegeo, desde, hasta)
    afirmaciones = lec.afirmaciones_de_visitas([v.evento_id for v in visitas])
    nombres = lec.nombres_municipios()
    vacio: tuple[frozenset[int], list[tuple[int, str | None]]] = (frozenset(), [])
    con_temas = []
    for v in visitas:
        actores, del_documento = afirmaciones.get(v.evento_id, vacio)
        municipio = nombres.get(v.cvegeo or "", v.cvegeo or "")
        con_temas.append(VisitaConTemas(v, municipio, temas_tratados(del_documento, actores)))
    meses = Counter(v.fecha.strftime("%Y-%m") for v in visitas)
    return VisitasEstado(
        total=len(visitas),
        con_fecha_de_publicacion=sum(1 for v in visitas if v.fecha_es_publicacion),
        en_medio_propio=sum(1 for v in visitas if v.medio_propio),
        municipios=len({v.cvegeo for v in visitas if v.cvegeo}),
        por_mes=tuple(sorted(meses.items(), reverse=True)),
        visitas=tuple(con_temas),
    )


# --------------------------------------------------------------------------------- cobertura y prioridad


@dataclass(frozen=True)
class ActorElegible:
    clave: str
    nombre: str
    es_candidato: bool


@dataclass(frozen=True)
class FilaCoberturaPrioridad:
    cvegeo: str
    municipio: str
    lugar: int | None
    indice: Fraction | None
    fila: FilaCobertura | None
    dias_desde_ultima: int | None


@dataclass(frozen=True)
class CoberturaContraPrioridad:
    actor: ActorElegible
    actores: tuple[ActorElegible, ...]
    base: BaseActor | None
    prioritarios_n: int
    prioritarios: tuple[Prioritario, ...]
    sin_indice: tuple[str, ...]
    filas: tuple[FilaCoberturaPrioridad, ...]
    nombres: dict[str, str]

    @property
    def prioritarios_sin_visita(self) -> tuple[Prioritario, ...]:
        """Los N primeros sin visita en el periodo (ignorados o solo de palabra)."""
        return tuple(p for p in self.prioritarios if p.visitas == 0)


def _actores(campana_id: int) -> list[tuple[int, ActorElegible]]:
    campana = configuracion.campana(campana_id)
    if campana is None or campana.candidato_actor_id is None:
        return []
    por_id = {a.id: a for a in catalogo_actores.catalogo().values()}
    ids = [campana.candidato_actor_id, *sorted(set(campana.rivales) - {campana.candidato_actor_id})]
    return [
        (i, ActorElegible(por_id[i].clave, por_id[i].nombre, i == campana.candidato_actor_id))
        for i in ids
        if i in por_id
    ]


def cobertura_contra_prioridad(
    campana_id: int, actor: str | None, hoy: date, *, lector: LectorConsultasGira | None = None
) -> CoberturaContraPrioridad | None:
    """None si la campaña no tiene candidato. `ActorNoValido` si el actor no es de la campaña."""
    lec = _actual(lector)
    actores = _actores(campana_id)
    if not actores:
        return None
    elegido = next(((i, a) for i, a in actores if a.clave == actor), None) if actor else actores[0]
    if elegido is None:
        raise ActorNoValido(f"«{actor}» no es el candidato ni un rival de la campaña")
    actor_id, datos_actor = elegido
    n = configuracion.vigentes(campana_id).parametros.prioritarios_n
    filas, base = lec.cobertura(campana_id, actor_id)
    prioridad = lec.prioridad(campana_id)
    indices = {c: (float(p.indice) if p.indice is not None else None) for c, p in prioridad.items()}
    aporte = {
        c: (float(p.deficit_atencion) if p.deficit_atencion is not None else None)
        for c, p in prioridad.items()
    }
    primeros, sin_indice = prioritarios(indices, filas, n, hoy, aporte) if indices else ((), ())
    orden = sorted((c for c, i in indices.items() if i is not None), key=lambda c: (-(indices[c] or 0), c))
    lugares = {c: k for k, c in enumerate(orden, start=1)}
    nombres = lec.nombres_municipios()
    todos = sorted(set(filas) | set(prioridad), key=lambda c: (c not in lugares, lugares.get(c, 0), c))
    return CoberturaContraPrioridad(
        actor=datos_actor,
        actores=tuple(a for _, a in actores),
        base=base,
        prioritarios_n=n,
        prioritarios=primeros,
        sin_indice=sin_indice,
        filas=tuple(
            FilaCoberturaPrioridad(
                cvegeo=c,
                municipio=nombres.get(c, c),
                lugar=lugares.get(c),
                indice=prioridad[c].indice if c in prioridad else None,
                fila=filas.get(c),
                dias_desde_ultima=dias_desde(f.hechos.ultima_visita_historica, hoy)
                if (f := filas.get(c))
                else None,
            )
            for c in todos
        ),
        nombres=nombres,
    )


# ------------------------------------------------------------------------------------------------ demanda


@dataclass(frozen=True)
class CruceTema:
    indicador: IndicadorDelTema
    filas: tuple[FilaCruce, ...]


@dataclass(frozen=True)
class DemandaConCruce:
    meses: int
    desde: date | None
    hasta: date
    demanda: DemandaEstatal
    minimo_documentos: int
    nombres_municipios: dict[str, str]
    nombres_temas: dict[str, str]
    cruce: tuple[CruceTema, ...] | None  # None sin campaña activa
    # Rediseño del 3 dic 2026: por asunto, con los filtros de quién lo dice y de fuente.
    quien: str = "todos"
    fuente: str = "todas"
    senales: int = 0
    fuentes: int = 0
    senales_sin_asunto: int = 0
    problemas: tuple[Problema, ...] = ()
    resumen: tuple[ResumenMunicipio, ...] = ()
    sin_cobertura: tuple[tuple[str, str], ...] = ()
    redes: Redes | None = None  # None con el filtro de fuente «prensa»


def demanda_estatal(
    meses: int | None,
    hoy: date,
    campana_id: int | None = None,
    *,
    quien: str = "todos",
    fuente: str = "todas",
    entidades: Sequence[str] = ("32",),
    lector: LectorConsultasGira | None = None,
) -> DemandaConCruce:
    """Sin `meses`, el de la campaña (o el de omisión); 0 = todo el historial. `quien` y `fuente` filtran los
    problemas, el resumen por municipio y lo sin cobertura (y `quien` también lo de redes); los rankings por
    tema y municipio y el cruce siguen contando documentos de todo (la capa del mapa los usa)."""
    lec = _actual(lector)
    p = (
        configuracion.vigentes(campana_id).parametros
        if campana_id is not None
        else configuracion.Parametros()
    )
    meses = p.meses_demanda if meses is None else meses
    if meses not in MESES_PERMITIDOS:
        raise ValueError(f"El periodo de la demanda es de {', '.join(map(str, MESES_PERMITIDOS))} meses")
    desde = desde_meses(meses, hoy)
    demanda = agregar(lec.senales_demanda(desde), desde, hoy)
    cruce: tuple[CruceTema, ...] | None = None
    campana = configuracion.campana(campana_id) if campana_id is not None else None
    if campana is not None:
        indicadores = lec.indicadores_demanda(campana.id, campana.cve_ent)
        filas = cruzar(demanda, indicadores, p.minimo_documentos_dolor)
        cruce = tuple(
            CruceTema(ind, tuple(f for f in filas if f.tema == ind.tema and f.indicador == ind.indicador))
            for ind in indicadores
        )
    nombres = lec.nombres_municipios()
    detalle = filtrar_senales(lec.senales_detalle(), quien, fuente)
    en_periodo = [s for s in detalle if (desde is None or s.fecha >= desde) and s.fecha <= hoy]
    con_asunto = [s for s in en_periodo if s.asunto.strip()]
    percepciones = filtrar_percepciones(lec.percepciones(), quien) if fuente != "prensa" else []
    return DemandaConCruce(
        meses=meses,
        desde=desde,
        hasta=hoy,
        demanda=demanda,
        minimo_documentos=p.minimo_documentos_dolor,
        nombres_municipios=nombres,
        nombres_temas=lec.nombres_temas(),
        cruce=cruce,
        quien=quien,
        fuente=fuente,
        senales=len(con_asunto),
        fuentes=len({fuente_de(s)[0] for s in con_asunto}),
        senales_sin_asunto=len(en_periodo) - len(con_asunto),
        problemas=problemas(detalle, hoy, desde),
        resumen=resumen_municipios(detalle, hoy, desde, nombres),
        sin_cobertura=sin_cobertura(nombres, {s.cvegeo for s in con_asunto}, tuple(entidades)),
        redes=None if fuente == "prensa" else redes(detalle, percepciones, hoy, desde, nombres),
    )


@dataclass(frozen=True)
class LoQueSeComenta:
    meses: int
    desde: date | None
    hasta: date
    fuentes: tuple[FuenteRedes, ...]  # con los filtros de municipio y tema (no el de fuente)
    pagina: PaginaCitas
    municipios: tuple[str, ...]  # opciones del filtro: los que tienen citas en el periodo
    temas: tuple[str, ...]
    nombres_municipios: dict[str, str]
    nombres_temas: dict[str, str]


def lo_que_se_comenta(
    meses: int | None,
    hoy: date,
    campana_id: int | None = None,
    *,
    quien: str = "todos",
    fuente: str | None = None,
    municipio: str | None = None,
    tema: str | None = None,
    limite: int = CITAS_POR_PAGINA,
    despues_de: str | None = None,
    lector: LectorConsultasGira | None = None,
) -> LoQueSeComenta:
    """Las citas verificadas de redes (UI-14, «Lo que se comenta»). Sin `meses`, el de la campaña (o el de
    omisión), como la demanda; `quien` es el mismo filtro de la pantalla. `fuente` es la clave de un grupo o
    una página; `despues_de`, el cursor de la página anterior. `ValueError` si un filtro no vale."""
    lec = _actual(lector)
    p = (
        configuracion.vigentes(campana_id).parametros
        if campana_id is not None
        else configuracion.Parametros()
    )
    meses = p.meses_demanda if meses is None else meses
    if meses not in MESES_PERMITIDOS:
        raise ValueError(f"El periodo es de {', '.join(map(str, MESES_PERMITIDOS))} meses")
    desde = desde_meses(meses, hoy)
    senales = filtrar_senales(lec.senales_detalle(), quien, "redes")
    percepciones = filtrar_percepciones(lec.percepciones(), quien)
    municipios, temas = opciones_citas(senales, percepciones, desde=desde, hoy=hoy)
    return LoQueSeComenta(
        meses=meses,
        desde=desde,
        hasta=hoy,
        fuentes=fuentes_redes(senales, percepciones, municipio=municipio, tema=tema, desde=desde, hoy=hoy),
        pagina=citas_redes(
            senales,
            percepciones,
            hoy=hoy,
            fuente=fuente,
            municipio=municipio,
            tema=tema,
            desde=desde,
            limite=limite,
            despues_de=despues_de,
        ),
        municipios=municipios,
        temas=temas,
        nombres_municipios=lec.nombres_municipios(),
        nombres_temas=lec.nombres_temas(),
    )


@dataclass(frozen=True)
class EscuchaParaHallazgos:
    """Señales y percepción para las reglas de escucha social del motor (9 dic 2026). Toda la historia: cada
    regla corta su periodo (la de persistencia mira 12 meses aunque la campaña use otro)."""

    meses: int
    desde: date | None
    hasta: date
    senales: tuple[SenalDetalle, ...]
    percepciones: tuple[PercepcionLeida, ...]
    nombres_municipios: dict[str, str]


def escucha_para_hallazgos(
    hoy: date, campana_id: int | None = None, *, lector: LectorConsultasGira | None = None
) -> EscuchaParaHallazgos:
    lec = _actual(lector)
    p = (
        configuracion.vigentes(campana_id).parametros
        if campana_id is not None
        else configuracion.Parametros()
    )
    meses = p.meses_demanda if p.meses_demanda in MESES_PERMITIDOS else 12
    return EscuchaParaHallazgos(
        meses=meses,
        desde=desde_meses(meses, hoy),
        hasta=hoy,
        senales=tuple(lec.senales_detalle()),
        percepciones=tuple(lec.percepciones()),
        nombres_municipios=lec.nombres_municipios(),
    )


def clave_de_asunto(asunto: str) -> str:
    """La normalización del asunto de «Dolor y demanda», para que el motor agrupe igual que la pantalla."""
    return clave_asunto(asunto)


def fuente_de_senal(x: SenalDetalle | PercepcionLeida) -> str:
    """La clave de la fuente distinta (medio, grupo o página), como la cuenta «Dolor y demanda»."""
    return fuente_de(x)[0]
