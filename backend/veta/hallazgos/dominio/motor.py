"""Reglas deterministas del motor de hallazgos (E5, RF-G-10, RF-M1-04). Puro, sin Django.

Cada regla recibe hechos ya leídos (valores de indicadores con su lugar en el estado, afirmaciones, propuestas
y cifras citadas) y devuelve hallazgos propuestos: una oración de plantilla con los valores de su evidencia,
su evidencia, su base de cálculo, su confianza y su caducidad. Ninguna regla calcula una cifra nueva para la
oración (R11): los conteos van en la base de cálculo, no en la oración. Las reglas describen patrones; la
interpretación la hace la persona que revisa (R7).

Reglas de datos (umbrales de ADR-024, configurables por campaña):

- `extremo_estatal`: por indicador de la campaña, los municipios en los primeros y en los últimos
  `lugares_extremos` lugares del estado (empates incluidos), un hallazgo por lado.
- `cambio_fuerte`: por indicador, los municipios cuyo cambio entre periodos (misma metodología) está en el
  percentil `percentil_cambio` o más de los cambios del estado (rango más cercano).
- Los valores con precisión baja (CV de 30 % o más) no entran; CV de 15 % o más o una marca de cuidado bajan
  la confianza a media y la marca se hereda al hallazgo.

Reglas del discurso (solo los contendientes de la campaña; ventana por fecha de publicación):

- `tema_vacio`: tema ligado a un ámbito del que algún contendiente habla, sin propuesta de ninguno y fuera de
  los temas excluidos de la campaña (`temas_excluidos_vacio`).
- `tema_exclusivo`: un solo contendiente habla del tema, con al menos `minimo_afirmaciones`.
- `tema_disputado`: el candidato y al menos un rival tienen propuesta del tema.
- Fase 4 (dic 2026): el tema sin clasificar (`TEMA_SIN_CLASIFICAR`, «No cabe en los anteriores») no da
  hallazgos de tema (vacío, exclusivo, disputado ni contraste): agrupa lo que no tiene tema y no describe
  nada. Sus afirmaciones siguen contando en las demás reglas (inconsistencias, ataques, base de cálculo).
- E9, sesión 3: «tiene propuesta» incluye las afirmaciones de tipo propuesta o compromiso que todavía no están
  en una propuesta («por consolidar»; la base de cálculo lo dice), y una propuesta cuenta si sus afirmaciones
  se traslapan con la ventana. Mismo criterio que `clasificar_temas` de entorno (las etiquetas de la matriz de
  temas y estos hallazgos coinciden).
- `contraste_concrecion` (E9, sesión 3; decisión del 11 nov: solo entre propuestas): en un tema donde el
  candidato y un rival proponen, lo más concreto de uno es el nivel más alto del catálogo de concreción
  (compromiso con cifra y fecha) y lo más concreto del otro es el más bajo (idea general). Tipo `contraste`.
- `inconsistencia`: cifras citadas marcadas `difiere` (contra la oficial) o `inconsistente_consigo_mismo`
  **del mismo periodo y con valores distintos**, por actor e indicador (sin ventana: una contradicción no deja
  de serlo con el tiempo).
- `cambio_de_cifra` (8 dic 2026, decisión del usuario): las cifras `inconsistente_consigo_mismo` de un actor e
  indicador que se refieren a **periodos distintos** («130 en 2022-2023, 36 en 2024, 4 en 2026») no son una
  contradicción: la cifra cambió con el tiempo. Se presentan en serie, por periodo. El periodo es el que
  citó el actor (`periodo_referido`), comparado como texto normalizado; sin periodo cuenta como uno más.
- `candidato_contra_partido` (E8; rehecha en la sesión 9, decisiones del usuario del 10 nov 2026): en la misma
  encuesta y escenario, la intención bruta de un contendiente contra la preferencia por quien lo postula según
  la encuesta (coalición o partido) o, si la encuesta no lo dice, por su partido. Sin esa preferencia
  publicada no se compara (no se suman partidos). **Solo cuenta lo que supera el margen publicado**; sin
  margen no cuenta. Un hallazgo por actor, encuesta y sentido (por encima o por debajo), con cada escenario y
  su partido en la oración y la resta en la base de cálculo; y uno **general** por actor y sentido cuando lo
  muestran al menos `MINIMO_CASAS` casas distintas y ninguna en sentido contrario. Confianza media; baja si la
  difundió un medio propio (R8). Sin ventana: la encuesta describe su fecha.
- Base de cálculo por actor (documentos, de ellos de medio propio, afirmaciones y periodo); las bases son
  comparables si cada actor que se compara llega a `minimo_documentos`. Confianza: baja si no son
  comparables; alta si además todo lo citado está verificado; media en otro caso.
"""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from veta.compartido.cifras import UNIDADES, cifra
from veta.compartido.destacados import (
    CV_EXCLUYE,
    CV_MEDIA,
    MARCAS_EXCLUYEN,
    MARCAS_MEDIA,
    confianza_dato,
    lados_extremos,
    marcas_de_cuidado,
    umbral_cambio,
)

from .hallazgo import CONFIANZAS, Evidencia, HallazgoPropuesto, numero

__all__ = ["CV_EXCLUYE", "CV_MEDIA", "MARCAS_EXCLUYEN", "MARCAS_MEDIA", "UNIDADES", "cifra"]

MAXIMO_LADO = 4  # propuestas por actor en la tarjeta de tema disputado (el resto se cuenta)
REGLAS_DATOS = ("extremo_estatal", "cambio_fuerte", "cifra_titular")
REGLAS_DISCURSO = (
    "tema_vacio",
    "tema_exclusivo",
    "tema_disputado",
    "inconsistencia",
    "cambio_de_cifra",
    "candidato_contra_partido",
    "contraste_concrecion",
    "le_disputan_su_tema",
    "vacio_del_actor",
)
# Temas donde nadie propone gobierno (9 dic 2026, decisión del usuario): no entran a la concreción ni a las
# comparaciones contra la demanda. Se suman a los `temas_excluidos_vacio` de la campaña.
TEMAS_SIN_PROPUESTA = frozenset(
    {
        "alianza_politica",
        "critica_gobierno",
        "proceso_electoral",
        "trayectoria",
        "estilo_politico",
        "vision_general",
    }
)

# Tipos de afirmación que, sin estar en una propuesta, cuentan como «propuesta por consolidar» (los mismos
# que `TIPOS_PROPUESTA` de entorno; decisión del 11 nov).
TIPOS_PROPUESTA = frozenset({"propuesta", "compromiso"})

ESTADOS_INCONSISTENTES = ("difiere", "inconsistente_consigo_mismo")
# Clave del tema comodín del catálogo de discurso (contrato de datos): lo que no cabe en ningún tema.
TEMA_SIN_CLASIFICAR = "otro"
# Candidato contra partido: casas distintas que hacen falta para el hallazgo general (el efecto de casa no
# deja leer un patrón en una sola).
MINIMO_CASAS = 2


# --- formato y confianza (criterios en veta.compartido: los mismos de «lo que destaca»)


def _peor(confianzas: Iterable[str]) -> str:
    return max(confianzas, key=CONFIANZAS.index, default="alta")


def _lista(partes: Sequence[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def _fecha_larga(f: date) -> str:
    return f"{f.day} de {_MESES[f.month - 1]} de {f.year}"


_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip


# --- reglas de datos


@dataclass(frozen=True)
class ValorMunicipal:
    """Valor municipal del periodo más reciente con su lugar en el estado (lectura.indicador_territorio)."""

    valor_id: int
    indicador_clave: str
    indicador: str
    unidad: str
    sentido: str
    cvegeo: str
    municipio: str
    periodo: str
    valor: Decimal
    valor_estatal: Decimal | None
    estatal_id: int | None
    lugar: int
    total: int
    cv: Decimal | None
    marcas: tuple[str, ...]
    fuente: str
    anterior_id: int | None = None
    valor_anterior: Decimal | None = None
    periodo_anterior: str | None = None


def confianza_valor(v: ValorMunicipal) -> str | None:
    """None = no entra a ninguna regla (precisión baja)."""
    return confianza_dato(v.cv, v.marcas)


def _por_indicador(valores: Iterable[ValorMunicipal]) -> dict[str, list[ValorMunicipal]]:
    grupos: dict[str, list[ValorMunicipal]] = defaultdict(list)
    for v in valores:
        if confianza_valor(v) is not None:
            grupos[v.indicador_clave].append(v)
    return {k: sorted(g, key=lambda v: (v.lugar, v.cvegeo)) for k, g in grupos.items()}


def _comunes(v: ValorMunicipal) -> dict[str, str]:
    return {
        "indicador": v.indicador,
        "fuente": v.fuente,
        "periodo": v.periodo,
        "unidad": UNIDADES.get(v.unidad, ""),
    }


def _datos_indicador(v: ValorMunicipal) -> dict[str, Any]:
    return {
        "indicador": v.indicador,
        "indicador_clave": v.indicador_clave,
        "unidad": UNIDADES.get(v.unidad, ""),
        "sentido": v.sentido,
        "fuente": v.fuente,
        "periodo": v.periodo,
    }


def _marcas(grupo: Iterable[ValorMunicipal]) -> tuple[str, ...]:
    return marcas_de_cuidado(m for v in grupo for m in v.marcas)


def extremos(
    valores: Iterable[ValorMunicipal], *, lugares: int, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    hallazgos: list[HallazgoPropuesto] = []
    for clave, grupo in _por_indicador(valores).items():
        total = max(v.total for v in grupo)
        primeros, ultimos = lados_extremos(grupo, lambda v: v.lugar, total=total, n=lugares)
        for lado, elegidos in (("primeros", primeros), ("ultimos", ultimos)):
            if elegidos:
                hallazgos.append(_extremo(clave, lado, elegidos, total, hoy, dias))
    return hallazgos


def _extremo(
    clave: str, lado: str, elegidos: list[ValorMunicipal], total: int, hoy: date, dias: int
) -> HallazgoPropuesto:
    v0 = elegidos[0]
    valores = {**_comunes(v0), "total": str(total)}
    u = valores["unidad"]
    altos = (lado == "primeros") != (v0.sentido == "mas_es_peor")
    partes = []
    for v in elegidos:
        valores |= {f"{v.cvegeo}.municipio": v.municipio, f"{v.cvegeo}.valor": cifra(v.valor)}
        valores[f"{v.cvegeo}.lugar"] = str(v.lugar)
        partes.append(f"{v.municipio} ({cifra(v.valor)}{u}, lugar {v.lugar} de {total})")
    if len(elegidos) == 1:
        inicio = f"El municipio con el valor {'más alto' if altos else 'más bajo'}"
        verbo = "es"
    else:
        inicio = f"Los municipios con los valores {'más altos' if altos else 'más bajos'}"
        verbo = "son"
    oracion = f"{inicio} de «{v0.indicador}» en el estado {verbo} {_lista(partes)}"
    evidencia = [Evidencia("indicador_valor", v.valor_id, str(v.valor_id)) for v in elegidos]
    if v0.valor_estatal is not None and v0.estatal_id is not None:
        valores["estatal"] = cifra(v0.valor_estatal)
        oracion += f"; el valor estatal es {valores['estatal']}{u}"
        evidencia.append(Evidencia("indicador_valor", v0.estatal_id, str(v0.estatal_id)))
    nota = (
        "los lugares van de mayor a menor valor" if v0.sentido == "neutro" else "el primer lugar es el mejor"
    )
    oracion += f"; {nota} ({v0.fuente}, {v0.periodo})."
    datos = _datos_indicador(v0) | {
        "lado": lado,
        "altos": altos,
        "total": total,
        "estatal": numero(v0.valor_estatal) if v0.estatal_id is not None else None,
        "municipios": [
            {"cvegeo": v.cvegeo, "municipio": v.municipio, "valor": numero(v.valor), "lugar": v.lugar}
            for v in elegidos
        ],
    }
    return HallazgoPropuesto(
        regla="extremo_estatal",
        clave_regla=f"extremo_estatal:{clave}:{lado}",
        tipo="extremo_estatal",
        oracion=oracion,
        valores=valores,
        evidencia=tuple(evidencia),
        confianza=_peor(confianza_valor(v) or "baja" for v in elegidos),
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        evento_caducidad=f"Llega un valor más reciente de «{v0.indicador}»",
        base_calculo=(
            f"Lugares entre {total} municipios con dato en {v0.periodo} ({v0.fuente}); no entran los valores "
            "de precisión baja (CV de 30 % o más)."
        ),
        marcas=_marcas(elegidos),
        municipios=tuple(v.cvegeo for v in elegidos),
        datos=datos,
    )


def cambios_fuertes(
    valores: Iterable[ValorMunicipal], *, percentil: Decimal, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    hallazgos: list[HallazgoPropuesto] = []
    for clave, grupo in _por_indicador(valores).items():
        con = [v for v in grupo if v.valor_anterior is not None and v.anterior_id is not None]
        umbral = umbral_cambio((v.valor - (v.valor_anterior or Decimal(0)) for v in con), percentil)
        if umbral is None:
            continue
        fuertes = [v for v in con if abs(v.valor - (v.valor_anterior or Decimal(0))) >= umbral]
        hallazgos.append(_cambio(clave, fuertes, len(con), percentil, hoy, dias))
    return hallazgos


def _cambio(
    clave: str, fuertes: list[ValorMunicipal], n: int, percentil: Decimal, hoy: date, dias: int
) -> HallazgoPropuesto:
    v0 = fuertes[0]
    anterior = v0.periodo_anterior or ""
    valores = {**_comunes(v0), "periodo_anterior": anterior}
    u = valores["unidad"]
    partes, evidencia = [], []
    for v in fuertes:
        antes = cifra(v.valor_anterior or Decimal(0))
        valores |= {f"{v.cvegeo}.municipio": v.municipio, f"{v.cvegeo}.antes": antes}
        valores[f"{v.cvegeo}.valor"] = cifra(v.valor)
        partes.append(f"{v.municipio} (de {antes}{u} a {cifra(v.valor)}{u})")
        evidencia += [
            Evidencia("indicador_valor", v.anterior_id or 0, str(v.anterior_id)),
            Evidencia("indicador_valor", v.valor_id, str(v.valor_id)),
        ]
    if len(fuertes) == 1:
        inicio = "el cambio más fuerte del estado"
        verbo = "está"
    else:
        inicio = "los cambios más fuertes del estado"
        verbo = "están"
    oracion = (
        f"En «{v0.indicador}», {inicio} entre {anterior} y {v0.periodo} {verbo} en {_lista(partes)} "
        f"({v0.fuente})."
    )
    datos = _datos_indicador(v0) | {
        "periodo_anterior": anterior,
        "municipios": [
            {
                "cvegeo": v.cvegeo,
                "municipio": v.municipio,
                "antes": numero(v.valor_anterior),
                "valor": numero(v.valor),
            }
            for v in fuertes
        ],
    }
    return HallazgoPropuesto(
        regla="cambio_fuerte",
        clave_regla=f"cambio_fuerte:{clave}",
        tipo="cambio_fuerte",
        oracion=oracion,
        valores=valores,
        evidencia=tuple(evidencia),
        confianza=_peor(confianza_valor(v) or "baja" for v in fuertes),
        fecha=hoy,
        caducidad=hoy + timedelta(days=dias),
        evento_caducidad=f"Llega un valor más reciente de «{v0.indicador}»",
        base_calculo=(
            f"Cambios de {n} municipios con dato en ambos periodos y la misma metodología; se marcan los que "
            f"están en el percentil {cifra(percentil)} o más ({v0.fuente})."
        ),
        marcas=_marcas(fuertes),
        municipios=tuple(v.cvegeo for v in fuertes),
        datos=datos,
    )


@dataclass(frozen=True)
class DatoCitableRevisado:
    """Un dato citable vigente y revisado por una persona (`oro.dato_citable`, RF-M1-11). `valores` son los
    textos de su evidencia (territorio, indicador, cifras, periodos y fuente) que pueden ir en la frase."""

    dato_id: int
    tema_id: int
    cvegeo: str
    frase: str
    valores: Mapping[str, str]
    valor_id: int
    anterior_id: int | None
    indicador: str
    cv: Decimal | None
    marcas: tuple[str, ...]


def cifras_titulares(
    datos: Iterable[DatoCitableRevisado], *, hoy: date, dias: int
) -> list[HallazgoPropuesto]:
    """Una cifra titular por dato citable revisado (decisión AD): la oración es la frase que revisó la
    persona; sus números siguen saliendo de la evidencia. Sin dato de precisión suficiente no hay cifra
    titular."""
    hallazgos: list[HallazgoPropuesto] = []
    for d in datos:
        confianza = confianza_dato(d.cv, d.marcas)
        if confianza is None:
            continue
        evidencia = [Evidencia("indicador_valor", d.valor_id, str(d.valor_id))]
        if d.anterior_id is not None:
            evidencia.insert(0, Evidencia("indicador_valor", d.anterior_id, str(d.anterior_id)))
        hallazgos.append(
            HallazgoPropuesto(
                regla="cifra_titular",
                clave_regla=f"cifra_titular:{d.tema_id}:{d.cvegeo}",
                tipo="cifra_titular",
                oracion=d.frase,
                valores=dict(d.valores),
                evidencia=tuple(evidencia),
                confianza=confianza,
                fecha=hoy,
                caducidad=hoy + timedelta(days=dias),
                evento_caducidad=f"Llega un valor más reciente de «{d.indicador}»",
                base_calculo=(
                    "Dato citable revisado por una persona: la cifra oficial única del tema en el territorio."
                ),
                marcas=marcas_de_cuidado(d.marcas),
                municipios=(d.cvegeo,) if len(d.cvegeo) == 5 else (),
                datos={"cvegeo": d.cvegeo, "indicador": d.indicador},
            )
        )
    return hallazgos


# --- reglas del discurso


@dataclass(frozen=True)
class Contendiente:
    actor_id: int
    nombre: str
    es_candidato: bool


@dataclass(frozen=True)
class TemaDiscurso:
    id: int
    clave: str
    nombre: str
    con_ambito: bool


@dataclass(frozen=True)
class AfirmacionDiscurso:
    id: int
    clave: str
    actor_id: int
    tema_id: int
    documento_id: int
    fecha: date  # de publicación del documento (R11)
    medio_propio: bool
    verificada: bool
    tipo: str = ""  # D-07
    concrecion: str = ""  # D-08
    ligada: bool = False  # ya forma parte de una propuesta
    texto: str = ""  # lo que dijo (para mostrar lado a lado lo que propone cada uno; no entra en la oración)
    municipios: tuple[str, ...] = ()  # cvegeo que nombra (9 dic 2026: discurso contra demanda, R-07)
    subtema: str = ""  # asunto que anotó quien extrajo (9 dic 2026: dolor sin voz busca también aquí)

    @property
    def por_consolidar(self) -> bool:
        return self.tipo in TIPOS_PROPUESTA and not self.ligada


@dataclass(frozen=True)
class PropuestaDiscurso:
    id: int
    clave: str
    actor_id: int
    tema_id: int
    fecha: date | None  # publicación más reciente de sus afirmaciones; None = sin fecha (cuenta)
    verificada: bool
    concrecion: str = ""  # D-08
    primera: date | None = None  # publicación más antigua de sus afirmaciones
    descripcion: str = ""  # descripción corta (para la tarjeta; no entra en la oración)

    def en_ventana(self, desde: date, hoy: date) -> bool:
        """Sus afirmaciones se traslapan con la ventana (mismo criterio que la matriz de temas)."""
        if self.fecha is None:
            return True
        return self.fecha >= desde and (self.primera or self.fecha) <= hoy


@dataclass(frozen=True)
class CifraDiscurso:
    id: int
    clave: str
    actor_id: int
    indicador: str
    valor: Decimal
    valor_maximo: Decimal | None
    unidad: str
    valor_oficial: Decimal | None
    fuente_oficial: str | None
    estado: str
    fecha: date  # de publicación
    verificada: bool
    periodo: str | None = None  # el que citó el actor (`periodo_referido`)


@dataclass(frozen=True)
class DiferenciaEncuesta:
    encuesta_id: int
    encuesta: str
    casa: str
    fecha: date | None
    margen: Decimal | None
    medio_propio: bool
    escenario: str  # su nombre legible (va en la oración)
    candidato_id: int
    metrica: str
    valor_candidato: Decimal
    partido: str  # nombre del partido o coalición
    escenario_partido: str
    valor_partido: Decimal
    diferencia: Decimal
    contra: str = "partido"  # postulacion (la encuesta dice quién lo postula) o partido (no lo dice)
    supera_margen: bool | None = None  # None: sin margen publicado


@dataclass(frozen=True)
class Antecedente:
    """Un registro de trayectoria (iniciativa o punto de acuerdo) ligado a una afirmación del tema: dice desde
    cuándo un actor trató el tema en su registro oficial (8 dic 2026: «quién llegó primero»)."""

    actor_id: int
    tema_id: int
    fecha: date
    clave: str  # registro_id


@dataclass(frozen=True)
class Discurso:
    contendientes: tuple[Contendiente, ...]
    temas: tuple[TemaDiscurso, ...]
    afirmaciones: tuple[AfirmacionDiscurso, ...]
    propuestas: tuple[PropuestaDiscurso, ...]
    cifras: tuple[CifraDiscurso, ...]
    diferencias: tuple[DiferenciaEncuesta, ...] = ()
    antecedentes: tuple[Antecedente, ...] = ()


@dataclass(frozen=True)
class _Contexto:
    nombres: dict[int, str]
    afirmaciones: list[AfirmacionDiscurso]
    propuestas: list[PropuestaDiscurso]
    desde: date
    hoy: date
    minimo_documentos: int
    dias: int

    def base(self, actores: Iterable[int]) -> tuple[str, bool]:
        partes, comparable = [], True
        for a in actores:
            propias = [x for x in self.afirmaciones if x.actor_id == a]
            documentos = {x.documento_id for x in propias}
            propios = {x.documento_id for x in propias if x.medio_propio}
            comparable &= len(documentos) >= self.minimo_documentos
            if documentos:
                partes.append(
                    f"{self.nombres[a]}: {len(documentos)} documentos ({len(propios)} de medio propio), "
                    f"{len(propias)} afirmaciones"
                )
            else:
                partes.append(f"{self.nombres[a]}: sin documentos")
        texto = (
            f"Fecha de publicación del {self.desde.isoformat()} al {self.hoy.isoformat()}. "
            + "; ".join(partes)
            + f". Comparables si cada actor tiene al menos {self.minimo_documentos} documentos."
        )
        return texto, comparable

    def hallazgo(
        self,
        regla: str,
        sujeto: str,
        oracion: str,
        valores: dict[str, str],
        evidencia: Sequence[Evidencia],
        involucrados: Sequence[int],
        verificadas: bool,
        *,
        actores: Sequence[int],
        temas: Sequence[int],
        tipo: str | None = None,
        nota: str = "",
        datos: Mapping[str, Any] | None = None,
    ) -> HallazgoPropuesto:
        base, comparable = self.base(involucrados)
        confianza = "baja" if not comparable else ("alta" if verificadas else "media")
        return HallazgoPropuesto(
            regla=regla,
            clave_regla=f"{regla}:{sujeto}",
            tipo=tipo or regla,
            oracion=oracion,
            valores=valores,
            evidencia=tuple(evidencia),
            confianza=confianza,
            fecha=self.hoy,
            caducidad=self.hoy + timedelta(days=self.dias),
            evento_caducidad="Llega un paquete nuevo del discurso",
            base_calculo=f"{base} {nota}".strip(),
            comparable=comparable,
            actores=tuple(actores),
            temas=tuple(temas),
            datos=dict(datos or {}),
        )


def _nombres(ids: Iterable[int], nombres: dict[int, str]) -> list[str]:
    return [nombres[i] for i in ids]


def _primera(d: Discurso, actor: int, tema: int) -> tuple[date, str, str] | None:
    """La fecha más antigua en que el actor propuso algo del tema en todo lo registrado (sin ventana): sus
    propuestas, sus afirmaciones de propuesta o compromiso y su trayectoria ligada al tema. (fecha, origen,
    clave) o None."""
    candidatas: list[tuple[date, str, str]] = []
    for p in d.propuestas:
        f = p.primera or p.fecha
        if p.actor_id == actor and p.tema_id == tema and f is not None:
            candidatas.append((f, "propuesta", p.clave))
    candidatas += [
        (a.fecha, "afirmacion", a.clave)
        for a in d.afirmaciones
        if a.actor_id == actor and a.tema_id == tema and a.tipo in TIPOS_PROPUESTA
    ]
    candidatas += [
        (t.fecha, "trayectoria", t.clave) for t in d.antecedentes if t.actor_id == actor and t.tema_id == tema
    ]
    return min(candidatas) if candidatas else None


def _actores_tema(
    d: Discurso,
    tema: TemaDiscurso,
    del_tema: Sequence[AfirmacionDiscurso],
    propuestas: Sequence[PropuestaDiscurso],
    sueltas: Sequence[AfirmacionDiscurso],
) -> dict[str, Any]:
    """`datos` comunes de las reglas de tema: cada contendiente con si habla y si propone en la ventana, y su
    primera propuesta del tema en todo lo registrado (la línea de tiempo de la tarjeta)."""
    proponen = _proponen(propuestas, sueltas)
    actores = []
    for c in d.contendientes:
        primera = _primera(d, c.actor_id, tema.id)
        actores.append(
            {
                "actor_id": c.actor_id,
                "nombre": c.nombre,
                "candidato": c.es_candidato,
                "habla": any(a.actor_id == c.actor_id for a in del_tema),
                "propone": c.actor_id in proponen,
                "primera": primera[0].isoformat() if primera else None,
                "primera_origen": primera[1] if primera else None,
                "primera_clave": primera[2] if primera else None,
            }
        )
    return {"tema": tema.nombre, "tema_clave": tema.clave, "actores": actores}


def reglas_discurso(
    d: Discurso,
    *,
    desde: date,
    hoy: date,
    minimo_afirmaciones: int,
    minimo_documentos: int,
    dias: int,
    excluidos_vacio: Collection[str] = (),
    concreciones: Mapping[str, tuple[int, str]] | None = None,
) -> list[HallazgoPropuesto]:
    """`concreciones`: clave → (orden, nombre) del catálogo de concreción (D-08), para el contraste."""
    ids = [c.actor_id for c in d.contendientes]
    nombres = {c.actor_id: c.nombre for c in d.contendientes}
    afs = [a for a in d.afirmaciones if a.actor_id in nombres and desde <= a.fecha <= hoy]
    props = [p for p in d.propuestas if p.actor_id in nombres and p.en_ventana(desde, hoy)]
    ctx = _Contexto(nombres, afs, props, desde, hoy, minimo_documentos, dias)
    hallazgos: list[HallazgoPropuesto] = []
    for tema in d.temas:
        if tema.clave == TEMA_SIN_CLASIFICAR:
            continue
        del_tema = [a for a in afs if a.tema_id == tema.id]
        propuestas = [p for p in props if p.tema_id == tema.id]
        sueltas = [a for a in del_tema if a.por_consolidar]
        hablan = [i for i in ids if any(a.actor_id == i for a in del_tema)]
        valores = {"tema": tema.nombre}
        datos = _actores_tema(d, tema, del_tema, propuestas, sueltas)
        if (
            tema.con_ambito
            and del_tema
            and not propuestas
            and not sueltas
            and tema.clave not in excluidos_vacio
        ):
            quienes = _lista(_nombres(hablan, nombres))
            oracion = (
                f"Ningún contendiente tiene una propuesta sobre «{tema.nombre}», aunque {quienes} "
                f"{'habla' if len(hablan) == 1 else 'hablan'} del tema."
            )
            hallazgos.append(
                ctx.hallazgo(
                    "tema_vacio",
                    tema.clave,
                    oracion,
                    valores | {"actores": quienes},
                    [Evidencia("afirmacion", a.id, a.clave) for a in del_tema],
                    ids,
                    all(a.verificada for a in del_tema),
                    actores=hablan,
                    temas=[tema.id],
                    datos=datos,
                )
            )
        if len(ids) >= 2 and len(hablan) == 1 and len(del_tema) >= minimo_afirmaciones:
            unico = hablan[0]
            otros = _lista(_nombres([i for i in ids if i != unico], nombres))
            oracion = (
                f"Entre los contendientes, solo {nombres[unico]} habla de «{tema.nombre}»; {otros} no "
                "tienen afirmaciones del tema."
            )
            hallazgos.append(
                ctx.hallazgo(
                    "tema_exclusivo",
                    tema.clave,
                    oracion,
                    valores | {"actor": nombres[unico], "otros": otros},
                    [Evidencia("afirmacion", a.id, a.clave) for a in del_tema],
                    ids,
                    all(a.verificada for a in del_tema),
                    actores=[unico],
                    temas=[tema.id],
                    datos=datos,
                )
            )
        # 9 dic 2026: los temas que no son de gobierno (TEMAS_SIN_PROPUESTA y los excluidos de la campaña) no
        # entran a la concreción ni a «le disputan su tema» (R-03).
        de_gobierno = tema.clave not in TEMAS_SIN_PROPUESTA and tema.clave not in excluidos_vacio
        disputas = _disputas(d, ctx, tema, minimo_afirmaciones) if de_gobierno else {}
        disputado, enriquecidos = _disputado(d, ctx, tema, propuestas, sueltas, valores, datos, disputas)
        hallazgos += disputado
        hallazgos += [_le_disputan(ctx, tema, x, datos) for r, x in disputas.items() if r not in enriquecidos]
        if de_gobierno:
            hallazgos += _contraste_concrecion(d, ctx, tema, propuestas, sueltas, concreciones or {}, datos)
    hallazgos += _vacios_del_actor(d, ctx, excluidos_vacio, minimo_afirmaciones)
    hallazgos += _inconsistencias(d, ctx)
    hallazgos += _candidato_contra_partido(d, ctx)
    return hallazgos


def _proponen(propuestas: Iterable[PropuestaDiscurso], sueltas: Iterable[AfirmacionDiscurso]) -> set[int]:
    return {p.actor_id for p in propuestas} | {a.actor_id for a in sueltas}


def _citas(
    propuestas: Sequence[PropuestaDiscurso], sueltas: Sequence[AfirmacionDiscurso], actores: Collection[int]
) -> tuple[list[Evidencia], bool, str]:
    """Evidencia de lo que proponen `actores` en el tema: sus propuestas y sus afirmaciones por consolidar,
    si todo está verificado y la nota para la base de cálculo."""
    ps = [p for p in propuestas if p.actor_id in actores]
    sus = [a for a in sueltas if a.actor_id in actores]
    evidencia = [Evidencia("propuesta", p.id, p.clave) for p in ps]
    evidencia += [Evidencia("afirmacion", a.id, a.clave) for a in sus]
    nota = (
        f"Incluye {len(sus)} {'afirmación' if len(sus) == 1 else 'afirmaciones'} de propuesta o compromiso "
        "por consolidar (aún sin propuesta)."
        if sus
        else ""
    )
    return evidencia, all(p.verificada for p in ps) and all(a.verificada for a in sus), nota


def _disputado(
    d: Discurso,
    ctx: _Contexto,
    tema: TemaDiscurso,
    propuestas: list[PropuestaDiscurso],
    sueltas: list[AfirmacionDiscurso],
    valores: dict[str, str],
    datos: Mapping[str, Any],
    disputas: Mapping[int, "_Disputa"] | None = None,
) -> tuple[list[HallazgoPropuesto], set[int]]:
    """El tema disputado y los rivales cuya disputa (R-03) quedó dentro de su tarjeta."""
    candidato = next((c for c in d.contendientes if c.es_candidato), None)
    if candidato is None:
        return [], set()
    proponen = _proponen(propuestas, sueltas)
    rivales = [c.actor_id for c in d.contendientes if not c.es_candidato and c.actor_id in proponen]
    if not rivales or candidato.actor_id not in proponen:
        return [], set()
    involucrados = [candidato.actor_id, *rivales]
    evidencia, verificadas, nota = _citas(propuestas, sueltas, involucrados)
    nombres_rivales = _lista(_nombres(rivales, ctx.nombres))
    todos = _lista(_nombres(involucrados, ctx.nombres))
    oracion = f"{todos} tienen propuestas sobre «{tema.nombre}»."
    # 9 dic 2026 (R-03): si además un rival que propone habla más del tema que el candidato, que llegó antes,
    # se dice aquí y no en otra tarjeta.
    dentro = [disputas[r] for r in rivales if disputas and r in disputas]
    for x in dentro:
        oracion += f" {x.oracion_corta}"
        evidencia += [e for e in x.evidencia if e not in evidencia]
        verificadas = verificadas and x.verificadas
        nota = f"{nota} {x.base}".strip()
    # 8 dic 2026: lo que propone cada uno, lado a lado, para ver qué ideas chocan (no se interpreta: R7, R11)
    lado_a_lado = []
    for actor in involucrados:
        ps = [p for p in propuestas if p.actor_id == actor]
        sus = [a for a in sueltas if a.actor_id == actor]
        lado_a_lado.append(
            {
                "actor_id": actor,
                "nombre": ctx.nombres[actor],
                "candidato": actor == candidato.actor_id,
                "propuestas": [
                    {
                        "clave": p.clave,
                        "texto": p.descripcion,
                        "concrecion": p.concrecion,
                        "origen": "propuesta",
                    }
                    for p in ps[:MAXIMO_LADO]
                ]
                + [
                    {"clave": a.clave, "texto": a.texto, "concrecion": a.concrecion, "origen": "afirmacion"}
                    for a in sus[: max(0, MAXIMO_LADO - len(ps))]
                ],
                "total": len(ps) + len(sus),
            }
        )
    return [
        ctx.hallazgo(
            "tema_disputado",
            tema.clave,
            oracion,
            valores | {"candidato": candidato.nombre, "rivales": nombres_rivales},
            evidencia,
            involucrados,
            verificadas,
            actores=involucrados,
            temas=[tema.id],
            nota=nota,
            datos={**datos, "lado_a_lado": lado_a_lado, "disputas": [x.datos for x in dentro]},
        )
    ], {x.rival for x in dentro}


# Cómo se llama lo primero que propuso el candidato (R-03).
_ORIGEN_PRIMERA = {
    "propuesta": "una propuesta",
    "afirmacion": "una afirmación de propuesta",
    "trayectoria": "su registro legislativo",
}


@dataclass(frozen=True)
class _Disputa:
    """R-03: un rival habla del tema en la ventana más que el candidato, que llegó antes al tema."""

    rival: int
    oracion_corta: str  # sin números (decisión AB del plan: los conteos van a la base de cálculo)
    evidencia: list[Evidencia]
    verificadas: bool
    base: str
    datos: dict[str, Any]


def _disputas(d: Discurso, ctx: _Contexto, tema: TemaDiscurso, minimo: int) -> dict[int, _Disputa]:
    """R-03 `le_disputan_su_tema`. El candidato llegó antes al tema si propuso algo de él antes que el rival
    (`_primera`: propuestas, afirmaciones de propuesta y trayectoria, sin ventana) o, si ninguno de los dos
    propuso antes, si antes de la ventana sumaba más afirmaciones del tema que el rival (con el mínimo).
    Dispara si en la ventana el rival tiene al menos el mínimo de afirmaciones del tema y más que el
    candidato."""
    candidato = next((c for c in d.contendientes if c.es_candidato), None)
    if candidato is None:
        return {}
    del_tema = [a for a in ctx.afirmaciones if a.tema_id == tema.id]
    en_ventana = Counter(a.actor_id for a in del_tema)
    antes = Counter(a.actor_id for a in d.afirmaciones if a.tema_id == tema.id and a.fecha < ctx.desde)
    n_c = en_ventana[candidato.actor_id]
    p_c = _primera(d, candidato.actor_id, tema.id)
    claves = {p.clave: Evidencia("propuesta", p.id, p.clave) for p in d.propuestas}
    claves |= {a.clave: Evidencia("afirmacion", a.id, a.clave) for a in d.afirmaciones}
    resultado: dict[int, _Disputa] = {}
    for rival in (c for c in d.contendientes if not c.es_candidato):
        n_r = en_ventana[rival.actor_id]
        if n_r < minimo or n_r <= n_c:
            continue
        p_r = _primera(d, rival.actor_id, tema.id)
        h_c, h_r = antes[candidato.actor_id], antes[rival.actor_id]
        evidencia = [
            Evidencia("afirmacion", a.id, a.clave)
            for a in del_tema
            if a.actor_id in (candidato.actor_id, rival.actor_id)
        ]
        if p_c is not None and (p_r is None or p_c[0] < p_r[0]):
            # Si el rival nunca propuso nada del tema, «primero» engaña: solo el candidato lo ha propuesto.
            motivo = "primero" if p_r is not None else "solo_el"
            por_que = "lo propuso primero" if p_r is not None else "es el único que lo ha propuesto"
            antecedente = f"{_ORIGEN_PRIMERA[p_c[1]]} del {p_c[0].isoformat()} ({p_c[2]})"
            if p_c[2] in claves:
                evidencia.append(claves[p_c[2]])
        elif p_c is None and p_r is None and h_c >= minimo and h_c > h_r:
            motivo, por_que = "antes", "hablaba más de él antes"
            antecedente = f"antes del {ctx.desde.isoformat()}: {candidato.nombre} {h_c}, {rival.nombre} {h_r}"
        else:
            continue
        cuantas = "ninguna" if n_c == 0 else str(n_c)
        resultado[rival.actor_id] = _Disputa(
            rival=rival.actor_id,
            oracion_corta=(
                f"{rival.nombre} habla del tema más que {candidato.nombre}, aunque {candidato.nombre} "
                f"{por_que}."
            ),
            evidencia=evidencia,
            verificadas=all(
                a.verificada for a in del_tema if a.actor_id in (candidato.actor_id, rival.actor_id)
            ),
            base=(
                f"Le disputan su tema: {rival.nombre} {n_r} afirmaciones del tema en la ventana, "
                f"{candidato.nombre} {cuantas}; antecedente: {antecedente}."
            ),
            datos={
                "rival": rival.nombre,
                "rival_id": rival.actor_id,
                "candidato": candidato.nombre,
                "candidato_id": candidato.actor_id,
                "n_rival": n_r,
                "n_candidato": n_c,
                "motivo": motivo,
                "primera": p_c[0].isoformat() if motivo != "antes" and p_c else None,
                "primera_origen": p_c[1] if motivo != "antes" and p_c else None,
                "primera_clave": p_c[2] if motivo != "antes" and p_c else None,
                "antes_candidato": h_c,
                "antes_rival": h_r,
                "desde": ctx.desde.isoformat(),
            },
        )
    return resultado


def _le_disputan(
    ctx: _Contexto, tema: TemaDiscurso, x: _Disputa, datos: Mapping[str, Any]
) -> HallazgoPropuesto:
    """R-03 como hallazgo propio: cuando no hay tema disputado (el candidato o el rival no proponen en la
    ventana)."""
    candidato = x.datos["candidato"]
    par = [x.datos["candidato_id"], x.rival]
    return ctx.hallazgo(
        "le_disputan_su_tema",
        f"{tema.clave}:{x.rival}",
        f"En «{tema.nombre}», {x.oracion_corta}",
        {"tema": tema.nombre, "rival": x.datos["rival"], "candidato": candidato},
        x.evidencia,
        par,
        x.verificadas,
        actores=par,
        temas=[tema.id],
        nota=x.base,
        datos={**datos, "disputa": x.datos},
    )


MAXIMO_TEMAS_ORACION = 3  # vacío del actor: temas que se nombran en la oración (la tarjeta los lista todos)
MAXIMO_EVIDENCIA_VACIO = 60


def _vacios_del_actor(
    d: Discurso, ctx: _Contexto, excluidos: Collection[str], minimo: int
) -> list[HallazgoPropuesto]:
    """R-13 `vacio_del_actor`: por contendiente, los temas ligados a un ámbito de los que no dijo nada en la
    ventana mientras los demás contendientes suman al menos el mínimo de afirmaciones. Solo con base
    suficiente: el actor debe tener el mínimo de documentos para comparar (si no, el silencio puede ser un
    hueco de la recolección)."""
    temas = [
        t
        for t in d.temas
        if t.con_ambito
        and t.clave != TEMA_SIN_CLASIFICAR
        and t.clave not in TEMAS_SIN_PROPUESTA
        and t.clave not in excluidos
    ]
    hallazgos = []
    for c in d.contendientes:
        propias = [a for a in ctx.afirmaciones if a.actor_id == c.actor_id]
        documentos = len({a.documento_id for a in propias})
        if documentos < max(1, ctx.minimo_documentos):
            continue
        habla = {a.tema_id for a in propias}
        vacios = []
        for t in temas:
            de_otros = [a for a in ctx.afirmaciones if a.tema_id == t.id and a.actor_id != c.actor_id]
            if t.id not in habla and len(de_otros) >= minimo:
                vacios.append((t, de_otros))
        if not vacios:
            continue
        vacios.sort(key=lambda v: (-len(v[1]), v[0].nombre))
        nombrados = [f"«{t.nombre}»" for t, _ in vacios[:MAXIMO_TEMAS_ORACION]]
        if len(vacios) > MAXIMO_TEMAS_ORACION:
            lista_temas = ", ".join(nombrados) + " y otros temas"
        else:
            lista_temas = _lista(nombrados)
        oracion = (
            f"{c.nombre} no tiene afirmaciones sobre {lista_temas} de los que sí hablan otros contendientes "
            "en la ventana."
        )
        citadas = [a for _, otros in vacios for a in otros]
        filas = []
        for t, otros in vacios:
            por_actor = Counter(a.actor_id for a in otros)
            filas.append(
                {
                    "tema": t.nombre,
                    "tema_clave": t.clave,
                    "n": len(otros),
                    "quienes": [{"nombre": ctx.nombres[a], "n": n} for a, n in por_actor.most_common()],
                }
            )
        hallazgos.append(
            ctx.hallazgo(
                "vacio_del_actor",
                str(c.actor_id),
                oracion,
                {"actor": c.nombre, "temas": lista_temas},
                [Evidencia("afirmacion", a.id, a.clave) for a in citadas[:MAXIMO_EVIDENCIA_VACIO]],
                [c.actor_id],
                all(a.verificada for a in citadas),
                actores=[c.actor_id],
                temas=[t.id for t, _ in vacios],
                nota=(
                    f"{len(vacios)} temas ligados a un ámbito sin afirmaciones de {c.nombre} y con al menos "
                    f"{minimo} de los demás contendientes. Se citan hasta {MAXIMO_EVIDENCIA_VACIO} "
                    f"afirmaciones de los demás ({len(citadas)} en total)."
                ),
                datos={"actor": c.nombre, "actor_id": c.actor_id, "documentos": documentos, "temas": filas},
            )
        )
    return hallazgos


def _contraste_concrecion(
    d: Discurso,
    ctx: _Contexto,
    tema: TemaDiscurso,
    propuestas: list[PropuestaDiscurso],
    sueltas: list[AfirmacionDiscurso],
    concreciones: Mapping[str, tuple[int, str]],
    datos_tema: Mapping[str, Any],
) -> list[HallazgoPropuesto]:
    candidato = next((c for c in d.contendientes if c.es_candidato), None)
    if candidato is None or len(concreciones) < 2:
        return []
    orden = {k: o for k, (o, _) in concreciones.items()}
    alto, bajo = max(orden, key=lambda k: orden[k]), min(orden, key=lambda k: orden[k])

    def nivel(actor: int) -> str | None:
        niveles = [p.concrecion for p in propuestas if p.actor_id == actor]
        niveles += [a.concrecion for a in sueltas if a.actor_id == actor]
        return max(niveles, key=lambda x: orden.get(x, 0)) if niveles else None

    del_candidato = nivel(candidato.actor_id)
    hallazgos = []
    for rival in (c for c in d.contendientes if not c.es_candidato):
        del_rival = nivel(rival.actor_id)
        if {del_candidato, del_rival} != {alto, bajo}:
            continue
        concreto, general = (candidato, rival) if del_candidato == alto else (rival, candidato)
        par = [candidato.actor_id, rival.actor_id]
        evidencia, verificadas, nota = _citas(propuestas, sueltas, par)
        valores = {
            "tema": tema.nombre,
            "concreto": concreto.nombre,
            "general": general.nombre,
            "alto": concreciones[alto][1],
            "bajo": concreciones[bajo][1],
        }
        oracion = (
            f"En «{tema.nombre}», lo más concreto que propone {concreto.nombre} es «{valores['alto']}»; lo "
            f"más concreto de {general.nombre}, «{valores['bajo']}»."
        )
        hallazgos.append(
            ctx.hallazgo(
                "contraste_concrecion",
                f"{tema.clave}:{rival.actor_id}",
                oracion,
                valores,
                evidencia,
                par,
                verificadas,
                actores=par,
                temas=[tema.id],
                tipo="contraste",
                nota=(
                    "Concreción: el nivel más alto entre sus propuestas y afirmaciones de propuesta del tema "
                    f"en la ventana. {nota}"
                ).strip(),
                datos={
                    **datos_tema,
                    "actores": [x for x in datos_tema["actores"] if x["actor_id"] in par],
                    "concreto": {
                        "actor_id": concreto.actor_id,
                        "nombre": concreto.nombre,
                        "nivel": valores["alto"],
                    },
                    "general": {
                        "actor_id": general.actor_id,
                        "nombre": general.nombre,
                        "nivel": valores["bajo"],
                    },
                },
            )
        )
    return hallazgos


def _periodo(c: CifraDiscurso) -> str:
    """El periodo que citó el actor, para comparar: minúsculas, sin acentos ni espacios de más."""
    t = unicodedata.normalize("NFKD", (c.periodo or "").lower())
    return " ".join("".join(x for x in t if not unicodedata.combining(x)).split())


def _dicho(c: CifraDiscurso) -> str:
    return cifra(c.valor) + (f" a {cifra(c.valor_maximo)}" if c.valor_maximo is not None else "")


def _con_periodo(c: CifraDiscurso) -> str:
    """«40,000 empleos para «a feb 2026» (publicado el 2026-02-18)»: lo dicho, su periodo y su fecha."""
    texto = f"{_dicho(c)} {c.unidad}"
    if c.periodo:
        texto += f" para «{c.periodo}»"
    return f"{texto} (publicado el {c.fecha.isoformat()})"


def _en_orden_de_periodo(c: CifraDiscurso) -> tuple[int, date, str]:
    """Del periodo más antiguo al más reciente: el primer año que nombra el periodo; sin año, el de la
    publicación. Mismo año: por fecha de publicación."""
    m = re.search(r"\b(1[89]|20)\d{2}\b", c.periodo or "")
    return (int(m.group(0)) if m else c.fecha.year, c.fecha, c.clave)


def _datos_cifra(c: CifraDiscurso) -> dict[str, Any]:
    return {
        "clave": c.clave,
        "valor": numero(c.valor),
        "valor_maximo": numero(c.valor_maximo),
        "unidad": c.unidad,
        "fecha": c.fecha.isoformat(),
        "periodo": c.periodo,
        "valor_oficial": numero(c.valor_oficial),
        "fuente_oficial": c.fuente_oficial,
    }


def _inconsistencias(d: Discurso, ctx: _Contexto) -> list[HallazgoPropuesto]:
    grupos: dict[tuple[int, str], list[CifraDiscurso]] = defaultdict(list)
    for c in d.cifras:
        if c.actor_id in ctx.nombres and c.estado in ESTADOS_INCONSISTENTES:
            grupos[(c.actor_id, c.indicador)].append(c)
    hallazgos = []
    for (actor, indicador), cifras in sorted(grupos.items()):
        cifras.sort(key=lambda c: (c.fecha, c.clave))
        propias = [c for c in cifras if c.estado == "inconsistente_consigo_mismo"]
        por_periodo: dict[str, list[CifraDiscurso]] = defaultdict(list)
        for c in propias:
            por_periodo[_periodo(c)].append(c)
        # Una contradicción es del mismo periodo; entre periodos distintos, la cifra cambió con el tiempo.
        choques = [
            c
            for grupo in por_periodo.values()
            if len({(x.valor, x.valor_maximo) for x in grupo}) > 1
            for c in grupo
        ]
        contradicen = sorted(
            [c for c in cifras if c.estado != "inconsistente_consigo_mismo"] + choques,
            key=lambda c: (c.fecha, c.clave),
        )
        if contradicen:
            hallazgos.append(_inconsistencia(actor, indicador, contradicen, ctx, consigo_mismo=bool(choques)))
        if len(por_periodo) > 1:
            hallazgos.append(_cambio_de_cifra(actor, indicador, propias, ctx))
    return hallazgos


def _inconsistencia(
    actor: int, indicador: str, cifras: Sequence[CifraDiscurso], ctx: _Contexto, *, consigo_mismo: bool
) -> HallazgoPropuesto:
    nombre, legible = ctx.nombres[actor], indicador.replace("_", " ")
    valores = {"actor": nombre, "indicador": legible}
    partes = []
    for c in cifras:
        texto = _con_periodo(c)
        valores[c.clave] = texto
        partes.append(texto)
    oficiales = []
    for c in cifras:
        if c.valor_oficial is not None:
            texto = cifra(c.valor_oficial) + (f" ({c.fuente_oficial})" if c.fuente_oficial else "")
            if texto not in oficiales:
                oficiales.append(texto)
                valores[f"{c.clave}.oficial"] = texto
    if consigo_mismo:
        oracion = (
            f"Las cifras que da {nombre} sobre «{legible}» para el mismo periodo no coinciden entre sí: "
            f"{'; '.join(partes)}"
        )
    else:
        oracion = f"{nombre} citó sobre «{legible}»: {'; '.join(partes)}"
    if oficiales:
        oracion += f"; la cifra oficial comparable es {_lista(oficiales)}"
    return HallazgoPropuesto(
        regla="inconsistencia",
        clave_regla=f"inconsistencia:{actor}:{indicador}",
        tipo="inconsistencia",
        oracion=oracion + ".",
        valores=valores,
        evidencia=tuple(Evidencia("cifra_citada", c.id, c.clave) for c in cifras),
        confianza="alta" if all(c.verificada for c in cifras) else "media",
        fecha=ctx.hoy,
        caducidad=ctx.hoy + timedelta(days=ctx.dias),
        evento_caducidad="Llega un paquete nuevo del discurso",
        base_calculo=(
            f"{len(cifras)} cifras citadas de {nombre} marcadas como «difiere» o que no coinciden con otra "
            "suya del mismo periodo, con su fecha de publicación; sin límite de ventana."
        ),
        actores=(actor,),
        datos={
            "actor_id": actor,
            "actor": nombre,
            "indicador": legible,
            "consigo_mismo": consigo_mismo,
            "cifras": [_datos_cifra(c) for c in cifras],
        },
    )


def _cambio_de_cifra(
    actor: int, indicador: str, cifras: Sequence[CifraDiscurso], ctx: _Contexto
) -> HallazgoPropuesto:
    nombre, legible = ctx.nombres[actor], indicador.replace("_", " ")
    cifras = sorted(cifras, key=_en_orden_de_periodo)
    valores = {"actor": nombre, "indicador": legible}
    partes = []
    for c in cifras:
        texto = _con_periodo(c)
        valores[c.clave] = texto
        partes.append(texto)
    periodos = len({_periodo(c) for c in cifras})
    return HallazgoPropuesto(
        regla="cambio_de_cifra",
        clave_regla=f"cambio_de_cifra:{actor}:{indicador}",
        tipo="cambio_de_cifra",
        oracion=f"La cifra que da {nombre} sobre «{legible}» cambió con el tiempo: {'; '.join(partes)}.",
        valores=valores,
        evidencia=tuple(Evidencia("cifra_citada", c.id, c.clave) for c in cifras),
        confianza="alta" if all(c.verificada for c in cifras) else "media",
        fecha=ctx.hoy,
        caducidad=ctx.hoy + timedelta(days=ctx.dias),
        evento_caducidad="Llega un paquete nuevo del discurso",
        base_calculo=(
            f"{len(cifras)} cifras citadas de {nombre} sobre el mismo indicador que se refieren a {periodos} "
            "periodos distintos (el periodo que citó el actor). Entre periodos no es una contradicción: "
            "describe cómo cambió la cifra que da; sin límite de ventana."
        ),
        actores=(actor,),
        datos={
            "actor_id": actor,
            "actor": nombre,
            "indicador": legible,
            "cifras": [_datos_cifra(c) for c in cifras],
        },
    )


_SENTIDO = {"mas": "más", "menos": "menos"}
_CONTRA = {
    "postulacion": "quien lo postula según la encuesta",
    "partido": "su partido, porque la encuesta no dice quién lo postula",
}
_REGLA_MARGEN = (
    "Solo intención bruta (misma base que la preferencia por partido). Cuenta si la diferencia supera el "
    "margen publicado: regla prudente, no prueba estadística."
)


def _sentido(x: DiferenciaEncuesta) -> str:
    return "mas" if x.diferencia > 0 else "menos"


def _comparacion(x: DiferenciaEncuesta) -> str:
    return f"«{x.escenario}», {cifra(x.valor_candidato)} % contra {cifra(x.valor_partido)} % de {x.partido}"


def _resta(x: DiferenciaEncuesta) -> str:
    return (
        f"«{x.escenario}»: {cifra(x.valor_candidato)} − {cifra(x.valor_partido)} ({x.partido}, contra "
        f"{_CONTRA.get(x.contra, x.contra)}) = {cifra(x.diferencia)} puntos; margen publicado "
        f"{cifra(x.margen) if x.margen is not None else 'ninguno'}"
    )


def _comparacion_datos(x: DiferenciaEncuesta) -> dict[str, Any]:
    return {
        "casa": x.casa,
        "encuesta": x.encuesta,
        "fecha": x.fecha.isoformat() if x.fecha else None,
        "escenario": x.escenario,
        "candidato": numero(x.valor_candidato),
        "partido": x.partido,
        "valor_partido": numero(x.valor_partido),
        "diferencia": numero(x.diferencia),
        "margen": numero(x.margen),
        "contra": x.contra,
    }


def _candidato_contra_partido(d: Discurso, ctx: _Contexto) -> list[HallazgoPropuesto]:
    cuentan = [x for x in d.diferencias if x.supera_margen and x.candidato_id in ctx.nombres]
    por_encuesta: dict[tuple[int, str, str], list[DiferenciaEncuesta]] = defaultdict(list)
    for x in cuentan:
        por_encuesta[(x.candidato_id, x.encuesta, _sentido(x))].append(x)
    hallazgos = []
    for (cid, encuesta, sentido), xs in sorted(por_encuesta.items()):
        xs.sort(key=lambda x: (x.escenario, x.partido))
        p, nombre = xs[0], ctx.nombres[cid]
        cuando = p.fecha.isoformat() if p.fecha else "sin fecha"
        lista = "; ".join(_comparacion(x) for x in xs)
        oracion = (
            f"En la encuesta de {p.casa} ({cuando}), {nombre} obtiene {_SENTIDO[sentido]} intención bruta "
            "que la preferencia por su partido o coalición en el mismo escenario, por encima del margen "
            f"publicado: {lista}."
        )
        base = "Misma encuesta. " + "; ".join(_resta(x) for x in xs) + ". " + _REGLA_MARGEN
        if p.medio_propio:
            base += " Difundida por un medio propio (R8)."
        hallazgos.append(
            HallazgoPropuesto(
                regla="candidato_contra_partido",
                clave_regla=f"candidato_contra_partido:{cid}:{encuesta}:{sentido}",
                tipo="contraste",
                oracion=oracion,
                valores={
                    "casa": p.casa,
                    "fecha": cuando,
                    "candidato": nombre,
                    "sentido": sentido,
                    "comparaciones": lista,
                },
                evidencia=(Evidencia("encuesta", p.encuesta_id, p.encuesta),),
                confianza="baja" if p.medio_propio else "media",
                fecha=ctx.hoy,
                caducidad=ctx.hoy + timedelta(days=ctx.dias),
                evento_caducidad="Llega una encuesta nueva o un paquete nuevo del discurso",
                base_calculo=base,
                marcas=("medio_propio",) if p.medio_propio else (),
                actores=(cid,),
                datos={
                    "candidato_id": cid,
                    "candidato": nombre,
                    "sentido": sentido,
                    "general": False,
                    "comparaciones": [_comparacion_datos(x) for x in xs],
                },
            )
        )
    hallazgos += _candidato_contra_partido_general(cuentan, ctx)
    return hallazgos


def _candidato_contra_partido_general(
    cuentan: Sequence[DiferenciaEncuesta], ctx: _Contexto
) -> list[HallazgoPropuesto]:
    """Un patrón por actor: al menos `MINIMO_CASAS` casas en el mismo sentido y ninguna en sentido
    contrario."""
    por_actor: dict[int, dict[str, list[DiferenciaEncuesta]]] = defaultdict(lambda: defaultdict(list))
    for x in cuentan:
        por_actor[x.candidato_id][_sentido(x)].append(x)
    hallazgos = []
    for cid, sentidos in sorted(por_actor.items()):
        if len(sentidos) != 1:
            continue
        [(sentido, xs)] = sentidos.items()
        casas = sorted({x.casa for x in xs})
        if len(casas) < MINIMO_CASAS:
            continue
        nombre = ctx.nombres[cid]
        encuestas = sorted({(x.encuesta_id, x.encuesta) for x in xs})
        restas = sorted(abs(x.diferencia) for x in xs)
        propio = any(x.medio_propio for x in xs)
        oracion = (
            f"En encuestas de {len(casas)} casas distintas ({_lista(casas)}), {nombre} obtiene "
            f"{_SENTIDO[sentido]} intención bruta que la preferencia por su partido o coalición en el mismo "
            "escenario, por encima del margen publicado."
        )
        detalle = "; ".join(f"{x.casa}, {_resta(x)}" for x in sorted(xs, key=lambda x: (x.casa, x.escenario)))
        base = (
            f"{len(xs)} comparaciones en {len(encuestas)} encuestas, de {cifra(restas[0])} a "
            f"{cifra(restas[-1])} puntos; ninguna casa en sentido contrario por encima del margen. "
            f"{detalle}. {_REGLA_MARGEN}"
        )
        if propio:
            base += " Alguna la difundió un medio propio (R8)."
        hallazgos.append(
            HallazgoPropuesto(
                regla="candidato_contra_partido",
                clave_regla=f"candidato_contra_partido:{cid}:general:{sentido}",
                tipo="contraste",
                oracion=oracion,
                valores={
                    "candidato": nombre,
                    "sentido": sentido,
                    "casas": _lista(casas),
                    "num_casas": str(len(casas)),  # la oración cita cuántas casas, no cuántas encuestas
                    "encuestas": str(len(encuestas)),
                },
                evidencia=tuple(Evidencia("encuesta", i, clave) for i, clave in encuestas),
                confianza="baja" if propio else "media",
                fecha=ctx.hoy,
                caducidad=ctx.hoy + timedelta(days=ctx.dias),
                evento_caducidad="Llega una encuesta nueva o un paquete nuevo del discurso",
                base_calculo=base,
                marcas=("medio_propio",) if propio else (),
                actores=(cid,),
                datos={
                    "candidato_id": cid,
                    "candidato": nombre,
                    "sentido": sentido,
                    "general": True,
                    "casas": casas,
                    "comparaciones": [
                        _comparacion_datos(x) for x in sorted(xs, key=lambda x: (x.casa, x.escenario))
                    ],
                },
            )
        )
    return hallazgos
