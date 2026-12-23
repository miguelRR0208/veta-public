"""Reglas de gira y demanda del motor de hallazgos (E11, sesión 3; RF-G-10, RF-M2-02, RF-M2-04). Puro.

- `prioritario_sin_atencion` (decisiones 5 a 8 y 19): por cada municipio entre los `prioritarios_n` primeros
  del índice de prioridad de la campaña sin visita publicada del candidato en la ventana de atención (ignorado
  o solo de palabra), **solo con base suficiente** del candidato. Informa, no sugiere visitar. La oración no
  lleva «hace n días» (cambiaría cada día y obligaría a revisar de nuevo): lleva la fecha de la última visita
  histórica, rotulada si es la de la nota. La base de cálculo dice el periodo, los documentos y cuántos puntos
  del índice pone el déficit de atención (el mismo índice que la capa de Prioridad, decisión 6). Evidencia:
  los valores de necesidad del municipio, las afirmaciones del candidato que lo mencionan en la ventana y la
  última visita (evento); sin nada que citar no hay hallazgo (R7).
- `coincidencia_demanda` (decisiones 11, 12 y 18): por municipio, tema e indicador donde coinciden al menos
  `minimo_documentos_dolor` documentos de demanda que no son de medio propio y un valor del indicador en el
  quintil más adverso. Dice «coinciden» y que no es una causa (falacia ecológica, R11); es señal de quien
  publica, no encuesta (R10). Evidencia: las señales independientes y el valor del indicador.

Los dos son tipos descriptivos (D-19) en borrador y con confianza media: la prensa no publica todo.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from veta.compartido.cifras import cifra, sufijo

from .hallazgo import Evidencia, HallazgoPropuesto, numero

REGLAS_GIRA = ("prioritario_sin_atencion", "coincidencia_demanda")
SIN_VISITA = ("ignorado", "solo_de_palabra")
AVISO_PRENSA = "Solo lo que publica la prensa: no es la agenda de nadie."
NOTA_R10 = "Señal de quien publica, no encuesta ni medición de opinión (R10)."
CONFIANZA = "media"


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


# --------------------------------------------------------------------------- prioritario sin atención


@dataclass(frozen=True)
class PrioritarioSinVisita:
    lugar: int
    cvegeo: str
    municipio: str
    clasificacion: str
    indice: Decimal
    aporte_atencion: Decimal | None  # puntos del índice que pone el déficit de atención
    menciones: int
    documentos: int  # documentos del municipio en la ventana
    ultima_visita: date | None  # la más reciente de todo lo registrado
    ultima_es_publicacion: bool | None
    evidencia: tuple[Evidencia, ...]


@dataclass(frozen=True)
class GiraCandidato:
    candidato_id: int
    candidato: str
    inicio: date
    fin: date
    documentos_base: int
    minimo: int
    suficiente: bool
    con_indice: int  # municipios con índice
    prioritarios_n: int
    prioritarios: tuple[PrioritarioSinVisita, ...]  # los N primeros sin visita en la ventana

    @property
    def dias(self) -> int:
        return (self.fin - self.inicio).days + 1


def _ultima(p: PrioritarioSinVisita) -> str:
    if p.ultima_visita is None:
        return "no hay una visita suya registrada"
    nota = ", fecha de la nota" if p.ultima_es_publicacion else ""
    return f"su última visita publicada es del {p.ultima_visita.isoformat()}{nota}"


def prioritarios_sin_atencion(g: GiraCandidato | None, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    if g is None or not g.suficiente:
        return []
    hallazgos = []
    for p in g.prioritarios:
        if p.clasificacion not in SIN_VISITA or not p.evidencia:
            continue
        valores = {
            "municipio": p.municipio,
            "lugar": str(p.lugar),
            "dias": str(g.dias),
            "documentos": str(p.documentos),
            "ultima_visita": p.ultima_visita.isoformat() if p.ultima_visita else "",
            "candidato": g.candidato,
        }
        inicio = (
            f"{p.municipio} es el prioritario n.º {p.lugar} de la campaña y {g.candidato} no tiene visitas"
        )
        if p.clasificacion == "ignorado":
            oracion = f"{inicio} ni menciones publicadas en los últimos {g.dias} días; {_ultima(p)}."
        else:
            oracion = (
                f"{inicio} publicadas en los últimos {g.dias} días, aunque lo mencionó en "
                f"{_plural(p.documentos, 'documento', 'documentos')}; {_ultima(p)}."
            )
        aporte = (
            f"; el déficit de atención aporta {cifra(p.aporte_atencion)} de ellos"
            if p.aporte_atencion is not None
            else ""
        )
        base = (
            f"Índice de prioridad de la campaña: lugar {p.lugar} de {g.con_indice} municipios con índice "
            f"({cifra(p.indice)} puntos{aporte}); se revisan los {g.prioritarios_n} primeros. Cobertura de "
            f"{g.candidato} del {g.inicio.isoformat()} al {g.fin.isoformat()}: "
            f"{_plural(g.documentos_base, 'documento', 'documentos')} en el estado (mínimo {g.minimo}); "
            f"en el municipio, {_plural(p.menciones, 'mención', 'menciones')} en "
            f"{_plural(p.documentos, 'documento', 'documentos')} y ninguna visita. {AVISO_PRENSA}"
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="prioritario_sin_atencion",
                clave_regla=f"prioritario_sin_atencion:{p.cvegeo}:{p.clasificacion}",
                tipo="prioritario_sin_atencion",
                oracion=oracion,
                valores=valores,
                evidencia=p.evidencia,
                confianza=CONFIANZA,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=(
                    f"Se publica una visita de {g.candidato} a {p.municipio} o cambia la prioridad de la "
                    "campaña"
                ),
                base_calculo=base,
                actores=(g.candidato_id,),
                municipios=(p.cvegeo,),
                datos={
                    "candidato_id": g.candidato_id,
                    "candidato": g.candidato,
                    "cvegeo": p.cvegeo,
                    "municipio": p.municipio,
                    "lugar": p.lugar,
                    "con_indice": g.con_indice,
                    "indice": numero(p.indice),
                    "aporte_atencion": numero(p.aporte_atencion),
                    "clasificacion": p.clasificacion,
                    "menciones": p.menciones,
                    "documentos": p.documentos,
                    "visitas": 0,
                    "dias": g.dias,
                    "ultima_visita": p.ultima_visita.isoformat() if p.ultima_visita else None,
                    "ultima_es_publicacion": p.ultima_es_publicacion,
                },
            )
        )
    return hallazgos


# ------------------------------------------------------------------------------- coincidencia de demanda


@dataclass(frozen=True)
class CoincidenciaLeida:
    cvegeo: str
    municipio: str
    tema_id: int
    tema: str  # clave
    tema_nombre: str
    indicador_clave: str
    indicador: str
    unidad: str
    periodo: str
    fuente: str
    valor: Decimal
    valor_id: int
    documentos: int
    independientes: int
    senales: tuple[int, ...]  # ids de oro.demanda_ciudadana que no son de medio propio


@dataclass(frozen=True)
class DemandaLeida:
    meses: int  # 0 = todo lo registrado
    desde: date | None
    hasta: date
    minimo: int
    coincidencias: tuple[CoincidenciaLeida, ...]


def _periodo(d: DemandaLeida) -> str:
    return "en todo lo registrado" if d.meses == 0 else f"en los últimos {d.meses} meses"


def coincidencias_demanda(d: DemandaLeida | None, *, hoy: date, dias: int) -> list[HallazgoPropuesto]:
    if d is None:
        return []
    hallazgos = []
    for c in d.coincidencias:
        if c.independientes < d.minimo or not c.senales:
            continue
        valores = {
            "municipio": c.municipio,
            "tema": c.tema_nombre,
            "independientes": str(c.independientes),
            "meses": str(d.meses),
            "indicador": c.indicador,
            "valor": cifra(c.valor),
            "unidad": sufijo(c.unidad),
            "periodo": c.periodo,
            "fuente": c.fuente,
        }
        oracion = (
            f"En {c.municipio} coinciden {_plural(c.independientes, 'documento', 'documentos')} con demanda "
            f"ciudadana sobre «{c.tema_nombre}» {_periodo(d)}, sin contar medio propio, y un valor de "
            f"«{c.indicador}» de {cifra(c.valor)}{sufijo(c.unidad)} ({c.periodo}) en el quintil más "
            "desfavorable del estado; es una coincidencia, no una causa."
        )
        lapso = (
            f"del {d.desde.isoformat()} al {d.hasta.isoformat()}"
            if d.desde
            else f"hasta el {d.hasta.isoformat()}"
        )
        base = (
            f"{_plural(c.documentos, 'documento', 'documentos')} del tema en el municipio {lapso}, "
            f"{c.documentos - c.independientes} de medio propio (no cuentan, R8); hacen "
            f"falta {d.minimo} independientes. Quintil adverso: el 20 % de los municipios con dato con el "
            "valor más desfavorable según el sentido del indicador, empates incluidos "
            f"({c.fuente}, {c.periodo}). "
            f"{NOTA_R10}"
        )
        evidencia = (
            *(Evidencia("demanda_ciudadana", s, str(s)) for s in c.senales),
            Evidencia("indicador_valor", c.valor_id, str(c.valor_id)),
        )
        hallazgos.append(
            HallazgoPropuesto(
                regla="coincidencia_demanda",
                clave_regla=f"coincidencia_demanda:{c.tema}:{c.indicador_clave}:{c.cvegeo}",
                tipo="coincidencia_demanda",
                oracion=oracion,
                valores=valores,
                evidencia=evidencia,
                confianza=CONFIANZA,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=(
                    f"Cambian las señales de «{c.tema_nombre}» en {c.municipio} o llega un valor más "
                    f"reciente de «{c.indicador}»"
                ),
                base_calculo=base,
                temas=(c.tema_id,),
                municipios=(c.cvegeo,),
                datos={
                    "cvegeo": c.cvegeo,
                    "municipio": c.municipio,
                    "tema": c.tema_nombre,
                    "tema_clave": c.tema,
                    "documentos": c.documentos,
                    "independientes": c.independientes,
                    "minimo": d.minimo,
                    "meses": d.meses,
                    "indicador": c.indicador,
                    "indicador_clave": c.indicador_clave,
                    "valor": numero(c.valor),
                    "unidad": c.unidad,
                    "periodo": c.periodo,
                    "fuente": c.fuente,
                },
            )
        )
    return hallazgos


def reglas_gira(
    gira: GiraCandidato | None, demanda: DemandaLeida | None, *, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    return [
        *prioritarios_sin_atencion(gira, hoy=hoy, dias=dias),
        *coincidencias_demanda(demanda, hoy=hoy, dias=dias),
    ]


__all__ = [
    "REGLAS_GIRA",
    "CoincidenciaLeida",
    "DemandaLeida",
    "GiraCandidato",
    "PrioritarioSinVisita",
    "coincidencias_demanda",
    "prioritarios_sin_atencion",
    "reglas_gira",
]
