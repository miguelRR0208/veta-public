"""Suscriptores que refrescan las vistas de lectura cuando cambia oro (ADR-014, ADR-015).

Refrescar dos veces da lo mismo: los suscriptores son idempotentes.
"""

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import paquetes
from veta.territorial.aplicacion.actualizar_resultados import actualizar_resultados
from veta.territorial.aplicacion.datos_citables import actualizar_datos_citables
from veta.territorial.aplicacion.derivar_indicadores_electorales import derivar_indicadores_electorales
from veta.territorial.aplicacion.lecturas_estado import actualizar_lecturas

from ..orm.consultas_estado import LectorEstadoOrm
from ..orm.lectura import refrescar_lectura
from ..orm.repositorio_destacados import RepositorioCitablesOrm
from ..orm.repositorio_electoral import RepositorioElectoralOrm
from ..orm.repositorio_indicadores_electorales import RepositorioIndicadoresElectoralesOrm
from ..orm.repositorio_lecturas_estado import RepositorioLecturasOrm
from .recalculo import recalcular_campanas_del_paquete


def al_actualizar_indicadores(evento: EventoDominio) -> None:
    refrescar_lectura(["lectura.indicador_territorio"])
    # E5: un dato citable cuyo valor ya no es el más reciente se renueva (sin revisar) y se avisa.
    version_id = int(evento.carga["version_id"])
    actualizar_datos_citables(
        repo=RepositorioCitablesOrm(), usuario_id=paquetes.usuario_que_registro(version_id)
    )
    # E13, sesión 6: las oraciones de «Mi estado» que cambiaron quedan por revisar (con aviso).
    actualizar_lecturas(
        lector=LectorEstadoOrm(),
        repo=RepositorioLecturasOrm(),
        usuario_id=paquetes.usuario_que_registro(version_id),
    )
    # E4: la necesidad de la prioridad sale de esta vista; se recalcula después de refrescarla.
    recalcular_campanas_del_paquete(version_id)


def al_actualizar_territorio(evento: EventoDominio) -> None:
    refrescar_lectura()


def al_actualizar_electoral(evento: EventoDominio) -> None:
    """Cómputos nuevos en oro: se recalculan los resultados por territorio de todas las elecciones."""
    actualizar_resultados(repo=RepositorioElectoralOrm())
    # C-25: los indicadores de «Electoral y político» salen de esos resultados.
    derivar_indicadores_electorales(RepositorioIndicadoresElectoralesOrm())
    # E4: los segmentos y escenarios leen esos resultados; se recalculan después.
    recalcular_campanas_del_paquete(int(evento.carga["version_id"]))


def al_actualizar_marco(evento: EventoDominio) -> None:
    refrescar_lectura(["lectura.geometria_electoral"])
