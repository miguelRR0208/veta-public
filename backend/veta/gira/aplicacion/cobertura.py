"""Caso de uso: cobertura por municipio de cada contendiente de una campaña (RF-M2-02, RF-M3-15; ADR-030).

Lee la versión vigente de la configuración (ventana y base mínima), cuenta visitas y menciones del candidato
y de cada rival en el periodo (mismas reglas para todos, decisión del 12 nov), clasifica cada municipio
(D-26) y reemplaza `lectura.cobertura_municipio`. Si el contenido cambió, publica
`gira.cobertura_actualizada` para que `territorial` recalcule el déficit de atención (gira no llama a
territorial ni territorial a gira: ADR-030).

- Un evento de configuración viejo (su versión es menor que la vigente) no hace nada: la versión vigente
  también llega y se procesa una sola vez.
- Sin cambios en el contenido no se escribe ni se publica (entrega «al menos una vez»).
- Corre en el contexto de seguridad de quien llama (la tarea lo abre para la campaña).
"""

import secrets
from dataclasses import dataclass
from datetime import date

from veta.compartido.eventos import EventoDominio
from veta.gira.dominio.cobertura import Cobertura, calcular, periodo
from veta.gira.puertos.cobertura import RepositorioCobertura
from veta.plataforma.aplicacion import configuracion, operacion

EVENTO_COBERTURA = "gira.cobertura_actualizada"


@dataclass(frozen=True)
class ResultadoCobertura:
    cobertura: Cobertura
    parametros_id: int | None
    publicado: bool


def actualizar_cobertura(
    campana_id: int,
    *,
    repo: RepositorioCobertura,
    hoy: date | None = None,
    parametros_id_evento: int | None = None,
) -> ResultadoCobertura | None:
    campana = configuracion.campana(campana_id)
    if campana is None or campana.candidato_actor_id is None:
        return None
    version = configuracion.vigentes(campana_id)
    if parametros_id_evento is not None and version.id is not None and parametros_id_evento < version.id:
        return None
    p = version.parametros
    del_periodo = periodo(hoy or date.today(), p.ventana_atencion_dias)
    candidato = campana.candidato_actor_id
    actores = [candidato, *sorted(a for a in set(campana.rivales) if a != candidato)]
    hechos = repo.hechos(actores, campana.cve_ent, del_periodo)
    ambitos = {a: repo.ambitos_con_propuesta(a, campana.cve_ent) for a in actores}
    cobertura = calcular(
        repo.municipios(campana.cve_ent),
        hechos,
        ambitos,
        candidato=candidato,
        periodo=del_periodo,
        minimo_documentos=p.minimo_documentos_cobertura,
    )
    huella = cobertura.huella()
    if repo.huella_guardada(campana_id) == huella:
        return ResultadoCobertura(cobertura, version.id, publicado=False)
    repo.reemplazar(campana_id, version.id, cobertura)
    operacion.publicar(
        EventoDominio(
            EVENTO_COBERTURA,
            {"campana_id": campana_id, "parametros_id": version.id, "huella": huella},
            # Un cálculo nuevo es un aviso nuevo aunque el contenido vuelva a uno anterior.
            f"cobertura:{campana_id}:{huella[:16]}:{secrets.token_hex(6)}",
        )
    )
    return ResultadoCobertura(cobertura, version.id, publicado=True)
