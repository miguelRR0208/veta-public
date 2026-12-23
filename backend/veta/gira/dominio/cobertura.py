"""Cobertura de un municipio por cada contendiente de la campaña (RF-M2-02, RF-M3-15; D-26; ADR-024, ADR-030).

- **Actores (E11, decisión del 12 nov):** el candidato y cada rival de la campaña se procesan con las mismas
  reglas; de los rivales suele haber menos datos, por eso cada actor lleva su propia base de cálculo. La
  prioridad (déficit de atención) solo lee la fila del candidato.
- **Periodo:** los últimos `ventana_atencion_dias` días hasta la fecha de cálculo, ambos incluidos.
- **Visitas:** eventos públicos en el municipio dentro del periodo donde el actor encabeza o acompaña
  (decisión del 5 nov). Se cuentan aparte las que solo salen en medio propio (R8).
- **Última visita histórica:** la más reciente de todo lo registrado, no solo del periodo, con la marca de
  si su fecha es la de la nota (R11). Sirve para «días desde la última visita».
- **Menciones:** afirmaciones del actor que nombran el municipio (una afirmación vigente con ese municipio),
  por la fecha de su documento, con su desglose por los 9 tipos de afirmación (E9: el SRS quedó atrás) y
  por tema.
- **Clasificación (D-26):** atendido (visita y mención), solo de paso (visita sin mención), solo de palabra
  (mención sin visita) e ignorado (ninguna).
- **Base de cálculo:** por actor, los documentos distintos que respaldan sus visitas y afirmaciones en el
  periodo (en todo el estado); por municipio, los que respaldan lo de ese municipio. Si la base del actor es
  menor que `minimo_documentos_cobertura`, se avisa (decisión I, 4 nov): la fórmula no cambia.
- **Ámbitos con propuesta:** los ámbitos de los temas en que el actor tiene una propuesta para el municipio
  o estatal. La afinidad temática usa los del candidato (decisión J); no dependen del periodo.

Describe hechos públicos agregados; no es pronóstico (R10, R11).
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

CLASIFICACIONES = ("atendido", "solo_de_paso", "solo_de_palabra", "ignorado")  # D-26

Conteo = tuple[tuple[str, int], ...]


class CoberturaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Periodo:
    inicio: date
    fin: date


def periodo(hoy: date, dias: int) -> Periodo:
    if dias < 1:
        raise CoberturaInvalida("La ventana de atención es de al menos un día")
    return Periodo(hoy - timedelta(days=dias - 1), hoy)


def conteo(valores: Mapping[str, int]) -> Conteo:
    """Conteo ordenado de mayor a menor y, en empate, por clave; sin ceros."""
    return tuple(sorted(((k, int(n)) for k, n in valores.items() if n), key=lambda x: (-x[1], x[0])))


def dias_desde(fecha: date | None, hoy: date) -> int | None:
    return None if fecha is None else (hoy - fecha).days


@dataclass(frozen=True)
class HechosMunicipio:
    visitas: int = 0
    ultima_visita: date | None = None
    visitas_solo_medio_propio: int = 0
    menciones: int = 0
    ultima_mencion: date | None = None
    menciones_por_tipo: Conteo = ()
    temas: Conteo = ()
    documentos: int = 0
    ultima_visita_historica: date | None = None
    ultima_visita_es_publicacion: bool | None = None


@dataclass(frozen=True)
class HechosActor:
    """Lo que se sabe de un actor en el periodo: por municipio y su base de documentos en el estado."""

    por_municipio: Mapping[str, HechosMunicipio] = field(default_factory=dict)
    documentos: int = 0


@dataclass(frozen=True)
class FilaCobertura:
    actor_id: int
    cvegeo: str
    hechos: HechosMunicipio
    clasificacion: str
    ambitos_propuesta: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class CoberturaActor:
    actor_id: int
    es_candidato: bool
    documentos_base: int
    filas: tuple[FilaCobertura, ...]


@dataclass(frozen=True)
class Cobertura:
    periodo: Periodo
    minimo_documentos: int
    actores: tuple[CoberturaActor, ...]

    def del_actor(self, actor_id: int) -> CoberturaActor | None:
        return next((a for a in self.actores if a.actor_id == actor_id), None)

    @property
    def candidato(self) -> CoberturaActor | None:
        return next((a for a in self.actores if a.es_candidato), None)

    def base_suficiente(self, actor_id: int) -> bool:
        a = self.del_actor(actor_id)
        return a is not None and a.documentos_base >= self.minimo_documentos

    @property
    def filas(self) -> tuple[FilaCobertura, ...]:
        return tuple(f for a in self.actores for f in a.filas)

    def huella(self) -> str:
        """Resumen del contenido: si no cambia, no hace falta guardar ni avisar a nadie."""
        datos = {
            "periodo": [self.periodo.inicio.isoformat(), self.periodo.fin.isoformat()],
            "minimo": self.minimo_documentos,
            "actores": [asdict(a) for a in self.actores],
        }
        texto = json.dumps(datos, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def clasificar(visitas: int, menciones: int) -> str:
    if visitas < 0 or menciones < 0:
        raise CoberturaInvalida("Las visitas y las menciones no pueden ser negativas")
    if visitas and menciones:
        return "atendido"
    if visitas:
        return "solo_de_paso"
    if menciones:
        return "solo_de_palabra"
    return "ignorado"


@dataclass(frozen=True)
class AmbitosDelActor:
    estatales: frozenset[str] = frozenset()
    por_municipio: Mapping[str, frozenset[str]] = field(default_factory=dict)


def calcular(
    municipios: Sequence[str],
    hechos: Mapping[int, HechosActor],
    ambitos: Mapping[int, AmbitosDelActor],
    *,
    candidato: int,
    periodo: Periodo,
    minimo_documentos: int,
) -> Cobertura:
    """Una fila por actor y municipio del estado; un municipio sin hechos queda ignorado (no se omite).

    El candidato va primero y los rivales después, por su id."""
    if candidato not in hechos:
        raise CoberturaInvalida("El candidato debe estar entre los actores de la cobertura")
    actores = []
    for actor_id in [candidato, *sorted(a for a in hechos if a != candidato)]:
        h_actor = hechos[actor_id]
        amb = ambitos.get(actor_id, AmbitosDelActor())
        filas = []
        for cvegeo in sorted(set(municipios)):
            h = h_actor.por_municipio.get(cvegeo, HechosMunicipio())
            propios = amb.estatales | amb.por_municipio.get(cvegeo, frozenset())
            filas.append(
                FilaCobertura(actor_id, cvegeo, h, clasificar(h.visitas, h.menciones), tuple(sorted(propios)))
            )
        actores.append(CoberturaActor(actor_id, actor_id == candidato, h_actor.documentos, tuple(filas)))
    return Cobertura(periodo, minimo_documentos, tuple(actores))


# ------------------------------------------------------------------------------------- prioritarios


@dataclass(frozen=True)
class Prioritario:
    """Un municipio entre los N primeros del índice de prioridad (decisión del 12 nov), con su cobertura."""

    lugar: int
    cvegeo: str
    indice: float
    clasificacion: str | None
    visitas: int
    ultima_visita_historica: date | None
    ultima_visita_es_publicacion: bool | None
    dias_desde_ultima: int | None
    deficit_atencion: float | None


def prioritarios(
    indices: Mapping[str, float | None],
    cobertura: Mapping[str, FilaCobertura],
    n: int,
    hoy: date,
    aporte_atencion: Mapping[str, float | None] | None = None,
) -> tuple[tuple[Prioritario, ...], tuple[str, ...]]:
    """Los `n` primeros por índice (empates por clave) y, aparte, los municipios sin índice.

    El lugar es la posición en el índice completo (1 = el de mayor prioridad)."""
    if n < 1:
        raise CoberturaInvalida("Los prioritarios son al menos uno")
    con_indice = sorted(((c, i) for c, i in indices.items() if i is not None), key=lambda x: (-x[1], x[0]))
    sin_indice = tuple(sorted(c for c, i in indices.items() if i is None))
    salida = []
    for lugar, (cvegeo, indice) in enumerate(con_indice[:n], start=1):
        f = cobertura.get(cvegeo)
        h = f.hechos if f else HechosMunicipio()
        salida.append(
            Prioritario(
                lugar=lugar,
                cvegeo=cvegeo,
                indice=indice,
                clasificacion=f.clasificacion if f else None,
                visitas=h.visitas,
                ultima_visita_historica=h.ultima_visita_historica,
                ultima_visita_es_publicacion=h.ultima_visita_es_publicacion,
                dias_desde_ultima=dias_desde(h.ultima_visita_historica, hoy),
                deficit_atencion=(aporte_atencion or {}).get(cvegeo),
            )
        )
    return tuple(salida), sin_indice
