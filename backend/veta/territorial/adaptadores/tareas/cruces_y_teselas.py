"""Tareas de los cruces espaciales y las teselas (E7, Sesión 3, RT-14, IC-15, ADR-004, RT-16).

Corren en el trabajador, como el resto de la consolidación: `al_validar_plata` las llama cuando
se valida la plata de un conjunto, y cada una revisa si la versión es de su conjunto. Sin
unidades espaciales no hay cruces que calcular; sin fuente de cobertura móvil o de red
carretera no hay tesela que generar (P-20): esas se generan con el comando `generar_teselas`
cuando la fuente se cargue. Las teselas se publican en el volumen `tiles`, que ya sirve el
mapa base por rangos.
"""

from pathlib import Path

from django.conf import settings

from veta.ingesta.aplicacion import linaje
from veta.ingesta.aplicacion.consultas import LectorConfigurado
from veta.territorial.aplicacion.calcular_cruces import ResultadoCruces, calcular_cruces_marco
from veta.territorial.aplicacion.generar_teselas import CapaGenerada, generar_teselas

from ..mapa_base.herramientas import HerramientasSistema
from ..orm.repositorio_cruces import RepositorioCrucesOrm, RepositorioTeselasOrm


def recalcular_cruces(version_id: int) -> ResultadoCruces | None:
    """Recalcula los cruces de todas las unidades con una versión del Marco; si no es Marco, nada."""
    return calcular_cruces_marco(
        version_id, repo=RepositorioCrucesOrm(), registrar_linaje=linaje.registrar_linaje
    )


def generar_teselas_de_version(version_id: int) -> CapaGenerada | None:
    """Genera la tesela de la capa que trae una versión; si no trae ninguna, nada.

    Hoy solo el ITER 2020 trae capa (localidades). La cobertura móvil y la red carretera no
    tienen conjunto cargado todavía: se generan con el comando cuando su fuente se cargue.
    """
    if not LectorConfigurado().es_iter2020(version_id):
        return None
    return generar_teselas(
        "localidades",
        version_id,
        repo=RepositorioTeselasOrm(),
        herramientas=HerramientasSistema(),
        salida=Path(settings.VETA_TILES_DIR),
        trabajo=Path(settings.VETA_TILES_DIR) / ".trabajo",
        registrar_linaje=linaje.registrar_linaje,
    )
