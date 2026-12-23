"""Caso de uso: cotejar las cifras citadas contra su valor oficial comparable (RF-M3-14, E8 sesión 2).

Para cada cifra vigente: lee su liga (`oro.cifra_indicador`), su periodo (texto citado, periodos con nombre o
«no declarado») y los valores oficiales del indicador ligado (por la capa de aplicación de territorial);
compara con la tolerancia de la liga y busca las cifras del mismo actor que no cuadran entre sí. Escribe el
estado, el motivo, el periodo, el valor oficial y el rastro del cotejo (`estado_origen = calculado`).

No toca: las cifras que fijó una persona (`estado_origen = persona`) ni las de encuestas (liga con motivo
`cifra_de_encuesta`, que conservan el estado del paquete). Si VETA no concluye y el paquete trae el juicio del
analista, se conserva ese juicio (`resolver_estado`). Idempotente: correrlo dos veces no cambia nada.
Al cambiar algo publica `discurso.cifras_cotejadas` (lo escuchan los hallazgos, sesión 3).
"""

import hashlib
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.entorno.dominio import cifras as c
from veta.entorno.puertos.verificacion import CifraGuardada, CotejoAGuardar, RepositorioCotejo
from veta.territorial.aplicacion.valores_oficiales import ValorPublicado

EVENTO_CIFRAS_COTEJADAS = "discurso.cifras_cotejadas"
MOTIVO_ENCUESTA = "cifra_de_encuesta"


@dataclass
class ResultadoCotejo:
    revisadas: int = 0
    cambiadas: int = 0
    omitidas_persona: int = 0
    omitidas_encuesta: int = 0
    conservadas_del_paquete: int = 0
    por_estado: Counter[str] = field(default_factory=Counter)


def _oficial(v: ValorPublicado) -> c.ValorOficial:
    return c.ValorOficial(v.id, c.Periodo(v.inicio, v.fin), v.valor, v.territorio, v.metodologia, v.ruptura)


def _texto(d: Decimal | None) -> str | None:
    return None if d is None else format(d.normalize(), "f")


def cotejar_cifras(
    *,
    repo: RepositorioCotejo,
    valores_de: Callable[[str], Sequence[ValorPublicado]],
    no_declarados: Sequence[str],
    publicar: Callable[[EventoDominio], Any],
    transaccion: Callable[[], Any],
) -> ResultadoCotejo:
    r = ResultadoCotejo()
    ligas = repo.ligas()
    nombrados = repo.periodos_nombrados()
    cache: dict[str, list[ValorPublicado]] = {}

    def oficiales(indicador: str) -> list[ValorPublicado]:
        if indicador not in cache:
            cache[indicador] = list(valores_de(indicador))
        return cache[indicador]

    a_cotejar: list[tuple[CifraGuardada, c.CifraACotejar]] = []
    for g in repo.cifras():
        if g.estado_origen == "persona":
            r.omitidas_persona += 1
            continue
        liga = ligas.get(g.indicador_texto)
        if liga is not None and liga.motivo == MOTIVO_ENCUESTA:
            r.omitidas_encuesta += 1
            continue
        lectura = c.leer_periodo(
            g.periodo_referido, fecha_cita=g.fecha_cita, nombrados=nombrados, no_declarados=no_declarados
        )
        a_cotejar.append(
            (
                g,
                c.CifraACotejar(
                    g.clave, g.actor, g.indicador_texto, g.valor, g.valor_maximo, lectura, g.territorio
                ),
            )
        )

    grupos = c.inconsistencias_propias([x for _, x in a_cotejar], ligas)
    companeras = {clave: tuple(k for k in grupo if k != clave) for grupo in grupos for clave in grupo}

    resultado: dict[str, str] = {}
    with transaccion():
        for g, cifra in a_cotejar:
            liga = ligas.get(g.indicador_texto)
            usados_todos = oficiales(liga.indicador) if liga is not None and liga.indicador else []
            cotejo = c.cotejar(cifra, liga, [_oficial(v) for v in usados_todos])
            resuelto = c.resolver_estado(g.estado, cotejo, g.clave in companeras)
            por_id = {v.id: v for v in usados_todos}
            usados = [por_id[i] for i in cotejo.valores if i in por_id]
            rastro: dict[str, Any] = {
                "estado_calculado": resuelto.estado_calculado,
                "valores": list(cotejo.valores),
                "marcas": list(cotejo.marcas),
                "diferencia_relativa": _texto(cotejo.diferencia_relativa),
                "lectura_periodo": "declarado" if cifra.lectura.declarado else "no_declarado",
            }
            if liga is not None and liga.indicador:
                rastro["tolerancia"] = {
                    "relativa": _texto(liga.tolerancia_relativa),
                    "absoluta": _texto(liga.tolerancia_absoluta),
                    "agregacion": liga.agregacion,
                    "factor": _texto(liga.factor),
                }
            if g.clave in companeras:
                rastro["inconsistente_con"] = list(companeras[g.clave])
            fuente = None
            if usados:
                u = usados[-1]
                fuente = f"{u.indicador} {u.indicador_nombre} ({u.fuente}, {u.conjunto})"
            guardar = CotejoAGuardar(
                estado=resuelto.estado,
                calculado=resuelto.calculado,
                motivo=cotejo.motivo,
                indicador=liga.indicador if liga is not None else None,
                indicador_valor=cotejo.valores[0] if len(cotejo.valores) == 1 else None,
                valor_oficial=cotejo.valor_oficial,
                fuente_oficial=fuente,
                periodo_inicio=cotejo.periodo.inicio if cotejo.periodo else None,
                periodo_fin=cotejo.periodo.fin if cotejo.periodo else None,
                rastro=rastro,
            )
            r.revisadas += 1
            resultado[g.clave] = resuelto.estado
            r.por_estado[resuelto.estado] += 1
            r.conservadas_del_paquete += not resuelto.calculado
            r.cambiadas += repo.guardar(g.id, guardar)
        if r.cambiadas:
            # La clave resume el resultado: el mismo cotejo no se anuncia dos veces.
            huella = hashlib.sha256(repr(sorted(resultado.items())).encode()).hexdigest()[:16]
            carga = {"cambiadas": r.cambiadas}
            publicar(EventoDominio(EVENTO_CIFRAS_COTEJADAS, carga, f"cifras_cotejadas:{huella}"))
    return r
