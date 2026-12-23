"""Casos de uso del motor de hallazgos (E5, RF-G-10, IC-18): correr las reglas en una campaña y caducar.

- `correr_reglas`: lee los hechos, corre las reglas de las familias pedidas con los parámetros vigentes de la
  campaña (ADR-024), concilia con lo que la campaña ya tiene (sin duplicar; reemplazo con rastro) y guarda.
  Todo hallazgo de regla entra en borrador con origen `regla` (R7, RT-12: sin IA). Deja una entrada en la
  bitácora con conteos (nunca el texto) y un aviso si hay hallazgos nuevos que revisar.
  E9, sesión 3: la familia del discurso suma la alerta de la última semana cerrada y el ataque nuevo (ambos
  con alcance: solo caduca «sin sustento» lo del periodo que revisó la corrida), los temas cuentan las
  propuestas por consolidar y los temas excluidos, y las alertas nuevas dejan un aviso `alerta_conversacion`.
- E11, sesión 3: la familia de gira corre `prioritario_sin_atencion` (prioritarios del índice sin visita
  publicada del candidato, con base suficiente) y `coincidencia_demanda` (demanda e indicador adverso en el
  mismo municipio). Sus hechos llegan por la capa de aplicación de gira y por SQL de solo lectura.
- `caducar_vencidos`: caducidad por fecha. **Ya no la corre ninguna tarea** (8 dic 2026: la bandeja ordena
  por antigüedad); se conserva para el comando, a pedido explícito.
- Todo hallazgo que caduca (por fecha, reemplazado o sin sustento) publica `hallazgo.caducado` y la campaña
  recibe un aviso con los conteos.

Corre en el contexto de seguridad de la campaña y en la transacción de quien llama (ADR-015).
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Protocol

from veta.compartido.eventos import EventoDominio
from veta.hallazgos.dominio.conversacion import (
    AVISO_R10,
    REGLAS_CONVERSACION,
    AlertaConversacion,
    AtaqueDiscurso,
    alertas,
    ataques_intensificados,
    ataques_nuevos,
    de_la_semana,
    de_la_ventana,
    en_la_ventana,
)
from veta.hallazgos.dominio.encuestas import REGLAS_ENCUESTAS, IntencionEncuesta, reglas_encuestas
from veta.hallazgos.dominio.escucha import REGLAS_ESCUCHA, Escucha, reglas_escucha
from veta.hallazgos.dominio.gira import REGLAS_GIRA, DemandaLeida, GiraCandidato, reglas_gira
from veta.hallazgos.dominio.hallazgo import (
    REEMPLAZADO,
    SIN_SUSTENTO,
    VENCIDO,
    HallazgoPropuesto,
    Plan,
    Vigente,
    conciliar,
    vencidos,
)
from veta.hallazgos.dominio.motor import (
    REGLAS_DATOS,
    REGLAS_DISCURSO,
    DatoCitableRevisado,
    Discurso,
    ValorMunicipal,
    cambios_fuertes,
    cifras_titulares,
    extremos,
    reglas_discurso,
)
from veta.plataforma.aplicacion import configuracion, operacion

DATOS, DISCURSO, GIRA = "datos", "discurso", "gira"
FAMILIAS = (DATOS, DISCURSO, GIRA)
EVENTO_CADUCADO = "hallazgo.caducado"
AVISO_NUEVOS = "hallazgos_generados"
AVISO_CADUCADOS = "hallazgo_caducado"
AVISO_ALERTAS = "alerta_conversacion"  # D-34 (IC-18), E9
OBJETO = "campana.hallazgo"


class RepositorioMotor(Protocol):
    def valores_municipales(self, campana_id: int, cve_ent: str) -> list[ValorMunicipal]:
        """Valores municipales del periodo más reciente de los indicadores que marcó la campaña."""
        ...

    def datos_citables(self, cve_ent: str) -> list[DatoCitableRevisado]:
        """Datos citables vigentes y revisados de la entidad (para la regla `cifra_titular`)."""
        ...

    def discurso(self, contendientes: Sequence[int], candidato: int | None) -> Discurso: ...

    def concreciones(self) -> dict[str, tuple[int, str]]:
        """Catálogo de concreción (D-08): clave → (orden, nombre)."""
        ...

    def conversacion(self, campana_id: int, hoy: date) -> "Conversacion":
        """Las alertas de la última semana cerrada y los ataques con su primera fecha por actor (E9)."""
        ...

    def gira(self, campana_id: int, hoy: date) -> GiraCandidato | None:
        """Los prioritarios del índice sin visita del candidato en la ventana, con su evidencia (E11)."""
        ...

    def demanda(self, campana_id: int, hoy: date) -> DemandaLeida | None:
        """Las coincidencias de demanda e indicador adverso del periodo de la campaña (E11)."""
        ...

    def intenciones(self, contendientes: Sequence[int]) -> list[IntencionEncuesta]:
        """Intención de voto publicada en las encuestas, con su ficha (9 dic 2026: R-14 y R-15)."""
        ...

    def escucha(self, campana_id: int, hoy: date, contendientes: Sequence[int]) -> Escucha | None:
        """Señales de demanda, percepción y afirmaciones de quienes no compiten (9 dic 2026)."""
        ...

    def ultimos(self, campana_id: int) -> dict[str, Vigente]:
        """El último hallazgo de regla de cada clave (vigente o caducado)."""
        ...

    def guardar(self, campana_id: int, plan: Plan, ahora: datetime) -> None:
        """Caduca primero lo del plan y después crea lo nuevo, en borrador y con su evidencia."""
        ...

    def caducidades(self, campana_id: int) -> dict[int, date]:
        """Caducidad de cada hallazgo todavía vigente de la campaña."""
        ...

    def caducar(self, campana_id: int, caducados: Sequence[tuple[int, str]], ahora: datetime) -> None: ...


@dataclass(frozen=True)
class Conversacion:
    semana: date  # lunes de la semana cerrada evaluada
    alertas: tuple[AlertaConversacion, ...]
    ataques: tuple[AtaqueDiscurso, ...]
    datos_desde: dict[int, date]  # primera fecha de publicación de cada actor


@dataclass(frozen=True)
class ResultadoMotor:
    creados: int
    reemplazados: int
    sin_sustento: int
    por_regla: dict[str, int] = field(default_factory=dict)


def _contendientes(cfg: configuracion.CampanaParaCalculo) -> list[int]:
    ids = [cfg.candidato_actor_id] if cfg.candidato_actor_id is not None else []
    return ids + [r for r in cfg.rivales if r not in ids]


def correr_reglas(
    campana_id: int,
    *,
    repo: RepositorioMotor,
    hoy: date,
    familias: Iterable[str] = FAMILIAS,
    ahora: datetime | None = None,
) -> ResultadoMotor | None:
    cfg = configuracion.campana(campana_id)
    if cfg is None:
        return None
    p = configuracion.vigentes(campana_id).parametros
    pedidas = set(familias)
    propuestos: list[HallazgoPropuesto] = []
    corridas: set[str] = set()
    if DATOS in pedidas:
        valores = repo.valores_municipales(campana_id, cfg.cve_ent)
        dias = p.dias_caducidad_datos
        propuestos += extremos(valores, lugares=p.lugares_extremos, hoy=hoy, dias=dias)
        propuestos += cambios_fuertes(valores, percentil=p.percentil_cambio, hoy=hoy, dias=dias)
        propuestos += cifras_titulares(repo.datos_citables(cfg.cve_ent), hoy=hoy, dias=dias)
        corridas |= set(REGLAS_DATOS)
    alcance: dict[str, Callable[[str], bool]] = {}
    semana: date | None = None
    if DISCURSO in pedidas:
        discurso = repo.discurso(_contendientes(cfg), cfg.candidato_actor_id)
        desde = hoy - timedelta(days=p.ventana_discurso_dias)
        dias = p.dias_caducidad_discurso
        propuestos += reglas_discurso(
            discurso,
            desde=desde,
            hoy=hoy,
            minimo_afirmaciones=p.minimo_afirmaciones_tema,
            minimo_documentos=p.minimo_documentos_comparable,
            dias=dias,
            excluidos_vacio=p.temas_excluidos_vacio,
            concreciones=repo.concreciones(),
        )
        # E9, sesión 3: alertas de la última semana cerrada y ataques nuevos (solo contendientes).
        conv = repo.conversacion(campana_id, hoy)
        nombres = {c.actor_id: c.nombre for c in discurso.contendientes}
        semana = conv.semana
        propuestos += alertas(conv.alertas, semana=semana, hoy=hoy, dias=dias, contendientes=set(nombres))
        propuestos += ataques_nuevos(
            conv.ataques, nombres=nombres, datos_desde=conv.datos_desde, desde=desde, hoy=hoy,
            dias_ventana=p.dias_ataque_nuevo, dias=dias,
        )  # fmt: skip
        propuestos += ataques_intensificados(
            conv.ataques, nombres=nombres, datos_desde=conv.datos_desde, desde=desde, hoy=hoy,
            ventana=p.ventana_alerta_semanas, umbral=Decimal(p.umbral_alerta), minimo=p.minimo_alerta,
            dias_ventana=p.dias_ataque_nuevo, dias=dias,
        )  # fmt: skip
        # 9 dic 2026: casas que no coinciden y tendencia en la misma casa (R-14 y R-15).
        propuestos += reglas_encuestas(repo.intenciones(_contendientes(cfg)), desde=desde, hoy=hoy, dias=dias)
        corridas |= set(REGLAS_DISCURSO) | set(REGLAS_CONVERSACION) | set(REGLAS_ENCUESTAS)
        alcance = {
            "alerta": de_la_semana(semana),
            "ataque_nuevo": en_la_ventana(desde, hoy),
            "ataque_intensificado": de_la_ventana(desde, hoy),
        }
    if GIRA in pedidas:
        propuestos += reglas_gira(
            repo.gira(campana_id, hoy), repo.demanda(campana_id, hoy), hoy=hoy, dias=p.dias_caducidad_datos
        )
        # 9 dic 2026: escucha social (demanda contra discurso y percepción), con la demanda de la campaña.
        contendientes = _contendientes(cfg)
        escucha = repo.escucha(campana_id, hoy, contendientes)
        if escucha is not None:
            discurso_escucha = repo.discurso(contendientes, cfg.candidato_actor_id)
            propuestos += reglas_escucha(escucha, discurso_escucha, hoy=hoy, dias=p.dias_caducidad_datos)
        corridas |= set(REGLAS_GIRA) | set(REGLAS_ESCUCHA)
    plan = conciliar(repo.ultimos(campana_id), propuestos, corridas, alcance)
    motivos = Counter(m for _, m in plan.caducar)
    resultado = ResultadoMotor(
        creados=len(plan.crear),
        reemplazados=motivos[REEMPLAZADO],
        sin_sustento=motivos[SIN_SUSTENTO],
        por_regla=dict(Counter(h.regla for h, _ in plan.crear)),
    )
    if not plan.crear and not plan.caducar and not plan.confirmar:
        return resultado
    momento = ahora or datetime.now(UTC)
    repo.guardar(campana_id, plan, momento)
    if not plan.crear and not plan.caducar:
        return resultado  # solo se pusieron al día los datos de lo confirmado: nada que avisar
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo=OBJETO,
        campana_id=campana_id,
        detalle={
            "origen": "regla",
            "familias": sorted(pedidas & set(FAMILIAS)),
            "creados": resultado.creados,
            "reemplazados": resultado.reemplazados,
            "sin_sustento": resultado.sin_sustento,
            "por_regla": resultado.por_regla,
        },
    )
    if plan.crear:
        n = resultado.creados
        operacion.emitir_aviso(
            AVISO_NUEVOS,
            f"Las reglas dejaron {n} {'hallazgo' if n == 1 else 'hallazgos'} en borrador para revisar.",
            campana_id=campana_id,
        )
        _avisar_alertas(campana_id, [h for h, _ in plan.crear if h.regla == "alerta"], semana)
    _avisar_caducados(campana_id, plan.caducar)
    return resultado


def caducar_vencidos(
    campana_id: int, *, repo: RepositorioMotor, hoy: date, ahora: datetime | None = None
) -> list[int]:
    ids = vencidos(repo.caducidades(campana_id), hoy)
    if not ids:
        return []
    caducados = [(i, VENCIDO) for i in ids]
    repo.caducar(campana_id, caducados, ahora or datetime.now(UTC))
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo=OBJETO,
        campana_id=campana_id,
        detalle={"caducados": len(ids), "motivo": VENCIDO, "hoy": hoy.isoformat()},
    )
    _avisar_caducados(campana_id, caducados)
    return ids


def _avisar_alertas(campana_id: int, nuevas: Sequence[HallazgoPropuesto], semana: date | None) -> None:
    """IC-18 (E9): un aviso por corrida con las alertas de conversación nuevas de la semana."""
    if not nuevas or semana is None:
        return
    n = len(nuevas)
    estatales = sum(":estatal:" in h.clave_regla for h in nuevas)
    operacion.emitir_aviso(
        AVISO_ALERTAS,
        f"{n} {'alerta' if n == 1 else 'alertas'} de conversación de la semana del {semana.isoformat()} "
        f"({estatales} {'estatal' if estatales == 1 else 'estatales'} y {n - estatales} por municipio), en "
        f"borrador para revisar. {AVISO_R10}",
        campana_id=campana_id,
    )


_FRASES = {
    VENCIDO: "llegaron a su fecha de revisión",
    REEMPLAZADO: "los reemplazó una corrida con datos nuevos",
    SIN_SUSTENTO: "sus datos ya no los sostienen",
}


def _avisar_caducados(campana_id: int, caducados: Sequence[tuple[int, str]]) -> None:
    if not caducados:
        return
    for hallazgo_id, motivo in caducados:
        operacion.publicar(
            EventoDominio(
                EVENTO_CADUCADO,
                {"campana_id": campana_id, "hallazgo_id": hallazgo_id, "motivo": motivo},
                f"{EVENTO_CADUCADO}:{hallazgo_id}",
            )
        )
    motivos = Counter(m for _, m in caducados)
    detalle = "; ".join(f"{n} porque {_FRASES[m]}" for m, n in sorted(motivos.items()))
    n = len(caducados)
    operacion.emitir_aviso(
        AVISO_CADUCADOS,
        f"{'Caducó' if n == 1 else 'Caducaron'} {n} {'hallazgo' if n == 1 else 'hallazgos'}: {detalle}. "
        "Lo caducado ya no se exporta.",
        campana_id=campana_id,
    )
