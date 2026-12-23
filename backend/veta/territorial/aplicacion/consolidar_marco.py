"""Caso de uso: consolidar en oro el marco electoral provisional y sus secciones (ADR-018, ADR-027).

Escucha `plata.conjunto_validado`. Solo actúa con versiones de la capa de secciones del INE (`mgs_32`). Ese
archivo no dice de qué acuerdo del INE sale: se guarda como marco provisional (decisión del 4 nov 2026)
hasta que llegue el de 2026-2027, que entra como marco nuevo. Un marco por entidad; su vigencia empieza en
la fecha de corte de la versión (o en la de obtención, si no hay corte). El `tipo` de sección del INE no
pasa a oro hasta confirmar qué significa cada código.

Toda sección cuelga de un municipio del catálogo: si falta alguno, no se escribe nada y el despachador
reintenta (ADR-038). Idempotente por entidad y acuerdo (marco) y por marco y número (sección).
"""

from collections import defaultdict
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import LectorConfigurado, LinajeVersion, SeccionLeida
from veta.plataforma.aplicacion import operacion as servicios
from veta.territorial.aplicacion.consolidar_localidades import MunicipioInexistente
from veta.territorial.puertos.electoral import MarcoParaGuardar, RepositorioMarco

Transaccion = Callable[[], AbstractContextManager[Any]]
EVENTO_MARCO_ACTUALIZADO = "oro.marco_electoral_actualizado"
ACUERDO_PROVISIONAL = "mgs_32 INE, sin acuerdo identificado"
PROCESOS_PROVISIONAL = "provisional, hasta el marco 2026-2027"


class LectorSecciones(Protocol):
    def es_secciones_ine(self, version_id: int) -> bool: ...

    def secciones_ine(self, version_id: int) -> list[SeccionLeida]: ...

    def linaje_de_version(self, version_id: int) -> LinajeVersion | None: ...


class Operacion:
    """Eventos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)


@dataclass(frozen=True)
class ResultadoMarco:
    marcos: int
    secciones: int


def consolidar_marco_electoral(
    version_id: int,
    *,
    repo: RepositorioMarco,
    lector: LectorSecciones | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> ResultadoMarco | None:
    lector = lector or LectorConfigurado()
    operacion = operacion or Operacion()
    if not lector.es_secciones_ine(version_id):
        return None
    secciones = lector.secciones_ine(version_id)
    requeridos = {s.cvegeo_mun for s in secciones}
    faltantes = sorted(requeridos - repo.municipios_existentes(requeridos))
    if faltantes:
        raise MunicipioInexistente(
            f"Faltan {len(faltantes)} municipios en el catálogo (¿ya se consolidó el Marco Geoestadístico?): "
            + ", ".join(faltantes[:10])
        )
    linaje = lector.linaje_de_version(version_id)
    if linaje is None:
        raise LookupError(f"La versión {version_id} no existe")
    vigente_desde = linaje.fecha_corte or linaje.fecha_obtencion.date()

    por_entidad: dict[str, list[SeccionLeida]] = defaultdict(list)
    for seccion in secciones:
        por_entidad[seccion.cve_ent].append(seccion)
    total = 0
    with transaccion():
        for cve_ent, propias in sorted(por_entidad.items()):
            marco_id = repo.guardar_marco(
                MarcoParaGuardar(
                    cve_ent=cve_ent,
                    acuerdo=ACUERDO_PROVISIONAL,
                    procesos=PROCESOS_PROVISIONAL,
                    vigente_desde=vigente_desde,
                    distritos_federales=len({s.distrito_federal for s in propias}),
                    distritos_locales=len({s.distrito_local for s in propias}),
                    secciones=len(propias),
                    version_id=version_id,
                )
            )
            total += repo.guardar_secciones(marco_id, propias)
        resultado = ResultadoMarco(len(por_entidad), total)
        operacion.publicar(
            EventoDominio(
                EVENTO_MARCO_ACTUALIZADO,
                {"version_id": version_id, "marcos": resultado.marcos, "secciones": resultado.secciones},
                f"marco_electoral:{version_id}",
            )
        )
    return resultado
