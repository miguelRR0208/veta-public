"""Suscriptor de `plata.conjunto_validado`: consolida en oro el territorio (Marco), las localidades
(ITER) y su ámbito urbano/rural (capa `00l`, E7), los valores de indicadores (EIC, tabulares
genéricos y DENUE, E7), el marco electoral con sus secciones (INE, E3) y los cómputos por casilla
del IEEZ (E3). Con el Marco validado recalcula los cruces espaciales (E7, Sesión 3) y con el ITER
genera la tesela de localidades.

El catálogo territorial solo con cargas completas: a medias rompería el universo estatal (RT-03). Los
cómputos también con cargas parciales: una casilla detenida en plata (repetida, sin total) no impide cargar
las demás, y su ausencia queda en el reporte (Plan, «E3 en curso»).
"""

from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.plataforma.aplicacion import operacion
from veta.territorial.aplicacion.consolidar_electoral import consolidar_computos
from veta.territorial.aplicacion.consolidar_lista_nominal import consolidar_lista_nominal
from veta.territorial.aplicacion.consolidar_localidades import consolidar_localidades
from veta.territorial.aplicacion.consolidar_marco import consolidar_marco_electoral
from veta.territorial.aplicacion.consolidar_tabular import consolidar_denue, consolidar_tabular
from veta.territorial.aplicacion.consolidar_territorio import consolidar_territorio
from veta.territorial.aplicacion.consolidar_valores import consolidar_valores_eic
from veta.territorial.aplicacion.generar_teselas import TeselasImposibles
from veta.territorial.aplicacion.llenar_ambito import LlenadoImposible, llenar_ambito

from ..mapa_base.herramientas import OrdenFallida
from ..orm.repositorio import RepositorioTerritorioOrm
from ..orm.repositorio_electoral import RepositorioElectoralOrm, RepositorioMarcoOrm
from ..orm.repositorio_valores import RepositorioValoresOrm
from .cruces_y_teselas import generar_teselas_de_version, recalcular_cruces


def al_validar_plata(evento: EventoDominio) -> None:
    estado = evento.carga.get("estado")
    version_id = int(evento.carga["version_id"])
    if estado in {"completa", "parcial"}:
        consolidar_computos(version_id, repo=RepositorioElectoralOrm(), transaccion=transaction.atomic)
        consolidar_lista_nominal(version_id, repo=RepositorioElectoralOrm(), transaccion=transaction.atomic)
    if estado != "completa":
        return
    repo = RepositorioTerritorioOrm()
    # Cada caso de uso revisa si la versión es de su conjunto (Marco o ITER) y si no, no hace nada.
    consolidar_territorio(version_id, repo=repo, transaccion=transaction.atomic)
    consolidar_localidades(version_id, repo=repo, transaccion=transaction.atomic)
    try:
        llenar_ambito(version_id, repo=repo, transaccion=transaction.atomic)
    except LlenadoImposible as error:
        # El ámbito se llena al reprocesar el Marco, cuando las localidades ya están en oro (el
        # ITER llega después del Marco): el llenado no aborta la entrega, que es una sola
        # transacción; el aviso le dice a la operadora qué quedó pendiente y por qué.
        operacion.emitir_aviso(
            "ambito_sin_llenar",
            f"La versión {version_id} del Marco no llenó el ámbito de sus localidades: {error}. "
            "Se llenará al reprocesar el Marco.",
            referencia_tipo="bronce.version",
            referencia_id=version_id,
        )
    valores = RepositorioValoresOrm()
    consolidar_valores_eic(version_id, repo=valores, transaccion=transaction.atomic)
    consolidar_tabular(version_id, repo=valores, referencias=valores, transaccion=transaction.atomic)
    consolidar_denue(version_id, repo=valores, transaccion=transaction.atomic)
    consolidar_marco_electoral(version_id, repo=RepositorioMarcoOrm(), transaccion=transaction.atomic)
    # E7, Sesión 3: con el Marco validado se recalculan los cruces de todas las unidades; con
    # el ITER validado se genera la tesela de localidades. Cada una revisa si la versión es de
    # su conjunto y si no, no hace nada.
    recalcular_cruces(version_id)
    try:
        generar_teselas_de_version(version_id)
    except (TeselasImposibles, OrdenFallida, OSError) as error:
        # La tesela se genera en el trabajador (volumen `tiles` con escritura y Tippecanoe); si no
        # se puede generar aquí no aborta la entrega, que es una sola transacción: el aviso le dice
        # a la operadora qué quedó pendiente y por qué. Se regenera con el comando `generar_teselas`
        # en el trabajador.
        operacion.emitir_aviso(
            "tesela_sin_generar",
            f"La versión {version_id} no generó su tesela: {error}. "
            "Se genera con `generar_teselas` en el trabajador.",
            referencia_tipo="bronce.version",
            referencia_id=version_id,
        )
