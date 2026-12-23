"""Caso de uso: sembrar la configuración del verificador de cifras y de las series de encuestas (E8).

Idempotente: solo crea lo que falta (ligas cifra–indicador, periodos con nombre, escenarios, grupos de métrica
vínculos candidato–partido y postulaciones en encuestas); lo editado en el panel no se sobrescribe. Un
vínculo cuyo actor no está en el catálogo, o una postulación de una encuesta que no está, no se crea y se
informa.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from veta.entorno.dominio.captura_encuestas import Casa
from veta.entorno.dominio.semillas_verificacion import (
    SemillaEscenario,
    SemillaLiga,
    SemillaMetrica,
    SemillaPeriodo,
    SemillaPostulacion,
    SemillaVinculo,
)
from veta.entorno.puertos.verificacion import RepositorioConfiguracionVerificacion
from veta.plataforma.aplicacion.catalogo_actores import ResultadoVinculos, VinculoNuevo


@dataclass(frozen=True)
class SemillasVerificacion:
    ligas: Sequence[SemillaLiga]
    periodos: Sequence[SemillaPeriodo]
    escenarios: Sequence[SemillaEscenario]
    metricas: Sequence[SemillaMetrica]
    vinculos: Sequence[SemillaVinculo]
    casas: Sequence[Casa] = ()  # E8, sesión 4: casas encuestadoras (clave de la encuesta y detector)
    postulaciones: Sequence[SemillaPostulacion] = ()  # E8, sesión 9


@dataclass
class ResultadoSiembraVerificacion:
    ligas: int = 0
    periodos: int = 0
    escenarios: int = 0
    metricas: int = 0
    vinculos: int = 0
    casas: int = 0
    vinculos_sin_actor: list[str] = field(default_factory=list)
    postulaciones: int = 0
    postulaciones_sin_encuesta: list[str] = field(default_factory=list)


def sembrar(
    semillas: SemillasVerificacion,
    *,
    repo: RepositorioConfiguracionVerificacion,
    sembrar_vinculos: Callable[[Sequence[VinculoNuevo]], ResultadoVinculos],
    transaccion: Callable[[], Any],
) -> ResultadoSiembraVerificacion:
    r = ResultadoSiembraVerificacion()
    with transaccion():
        r.ligas = sum(repo.asegurar_liga(x) for x in semillas.ligas)
        r.periodos = sum(repo.asegurar_periodo(x) for x in semillas.periodos)
        r.escenarios = sum(repo.asegurar_escenario(x) for x in semillas.escenarios)
        r.metricas = sum(repo.asegurar_metrica(x) for x in semillas.metricas)
        r.casas = sum(repo.asegurar_casa(x) for x in semillas.casas)
        for x in semillas.postulaciones:
            try:
                r.postulaciones += repo.asegurar_postulacion(x)
            except LookupError as error:
                r.postulaciones_sin_encuesta.append(str(error))
        v = sembrar_vinculos(
            [VinculoNuevo(x.actor, x.vinculado, x.tipo, x.desde, x.hasta) for x in semillas.vinculos]
        )
    r.vinculos, r.vinculos_sin_actor = v.creados, v.sin_actor
    return r
