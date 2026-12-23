"""Suscriptor de `fuente.version_cargada`: importa el paquete de discurso de su conjunto.

Corre dentro del despachador del outbox (ADR-015) y es idempotente: una versión ya importada con estas
reglas no se repite, así que un evento entregado dos veces no hace nada. Un evento de otro conjunto se
ignora.
"""

from collections.abc import Callable

from django.conf import settings
from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.entorno.aplicacion import recolectar
from veta.entorno.aplicacion.importar_discurso import Piezas, ResultadoImportacion, importar_discurso
from veta.entorno.dominio.anonimizacion import (
    DiccionarioPublico,
    ReglasAnonimizacion,
    ResultadoAnonimizacion,
    anonimizar,
)
from veta.ingesta.aplicacion import cargas_externas, paquetes
from veta.ingesta.aplicacion.consultas import LectorConfigurado
from veta.plataforma.aplicacion import catalogo_actores, operacion

from ..orm.repositorio_discurso import RepositorioDiscursoOrm
from .recoleccion import configuracion


def _es_del_conjunto(version_id: int, conjunto: tuple[str, str]) -> bool:
    lector = LectorConfigurado()
    id_conjunto = lector.id_conjunto(*conjunto)
    return id_conjunto is not None and lector.conjunto_de_version(version_id) == id_conjunto


def _anonimizador() -> Callable[[str], ResultadoAnonimizacion]:
    """El anonimizador de la recolección (mismas reglas y diccionario público, ADR-033). Se arma en el primer
    uso, que es después de sembrar los actores del paquete: así sus nombres ya cuentan como públicos."""
    armado: list[tuple[DiccionarioPublico, ReglasAnonimizacion]] = []

    def anonimizar_texto(texto: str) -> ResultadoAnonimizacion:
        if not armado:
            config = configuracion()
            armado.append((recolectar.diccionario_publico(config), config.reglas_anonimizacion))
        diccionario, reglas = armado[0]
        return anonimizar(texto, diccionario, reglas)

    return anonimizar_texto


def piezas_reales() -> Piezas:
    return Piezas(
        es_del_conjunto=_es_del_conjunto,
        carga_existente=cargas_externas.carga_existente,
        leer_paquete=paquetes.leer_paquete,
        sembrar=catalogo_actores.sembrar,
        catalogo=catalogo_actores.catalogo,
        registrar_carga=lambda version_id, regla, **datos: cargas_externas.registrar_carga_externa(
            version_id, regla, transaccion=transaction.atomic, **datos
        ),
        publicar=operacion.publicar,
        repo=RepositorioDiscursoOrm(),
        anonimizar=_anonimizador(),
    )


def importar(version_id: int) -> ResultadoImportacion | None:
    return importar_discurso(
        version_id,
        entidades=tuple(settings.VETA_ENTIDADES),
        piezas=piezas_reales(),
        transaccion=transaction.atomic,
    )


def al_cargar_version(evento: EventoDominio) -> None:
    importar(int(evento.carga["version_id"]))
