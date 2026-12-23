"""Piezas reales del caso de uso «importar los hallazgos del paquete a una campaña» y su punto de entrada.

Junta lo que vive en otros módulos por sus capas de aplicación: la lectura del paquete (ingesta), el catálogo
de actores (plataforma), los temas y la evidencia (entorno y gira), la bitácora y el contexto de seguridad de
la campaña. Lo usa el comando `importar_hallazgos`; no hay suscriptor del outbox porque la campaña la elige
el operador (los hallazgos son privados de ella, RF-G-02).
"""

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from django.conf import settings
from django.db import transaction

from veta.entorno.aplicacion import evidencia as evidencia_entorno
from veta.entorno.aplicacion.importar_discurso import CONJUNTO_DISCURSO
from veta.entorno.aplicacion.importar_discurso import VERSION_REGLAS as REGLAS_DISCURSO
from veta.gira.aplicacion import lectura as lectura_gira
from veta.gira.aplicacion.importar_eventos import VERSION_REGLAS as REGLAS_EVENTOS
from veta.hallazgos.aplicacion.importar_hallazgos import Piezas, ResultadoImportacion, importar_hallazgos
from veta.hallazgos.dominio.importacion import Ubicada
from veta.ingesta.aplicacion import cargas_externas, paquetes
from veta.plataforma.aplicacion import catalogo_actores, operacion, seguridad

from ..orm.repositorio_hallazgos import RepositorioHallazgosOrm


def hechos_importados(version_id: int) -> bool:
    """El discurso y los eventos de esa versión ya están en oro (y ninguna de las dos cargas se detuvo)."""
    for regla in (REGLAS_DISCURSO, REGLAS_EVENTOS):
        carga = cargas_externas.carga_existente(version_id, regla)
        if carga is None or carga.estado == "detenida":
            return False
    return True


def ubicar_evidencia(ids: Collection[str]) -> Mapping[str, Sequence[Ubicada]]:
    """Dónde está cada id de evidencia: primero las tablas de `entorno` y luego los eventos de `gira`."""
    salida: dict[str, list[Ubicada]] = {}
    for clave, en_entorno in evidencia_entorno.ubicar_evidencia(ids).items():
        salida.setdefault(clave, []).extend(Ubicada(u.tipo, u.referencia_id, u.clave) for u in en_entorno)
    for clave, en_gira in lectura_gira.ubicar_evidencia(ids).items():
        salida.setdefault(clave, []).extend(Ubicada(u.tipo, u.referencia_id, u.clave) for u in en_gira)
    return salida


def piezas_reales(usuario_id: int | None = None) -> Piezas:
    def bitacora(accion: str, **datos: Any) -> None:
        operacion.registrar_en_bitacora(accion, usuario_id=usuario_id, **datos)

    return Piezas(
        hechos_importados=hechos_importados,
        leer_paquete=paquetes.leer_paquete,
        actores=catalogo_actores.catalogo,
        temas=evidencia_entorno.temas_de_discurso,
        ubicar=ubicar_evidencia,
        bitacora=bitacora,
        repo=RepositorioHallazgosOrm(),
    )


def version_del_paquete() -> int | None:
    """La versión procesada más reciente del conjunto de discurso, o None si todavía no hay ninguna."""
    fuente, conjunto = CONJUNTO_DISCURSO
    return paquetes.ultima_version_procesada(fuente, conjunto)


def importar(campana_id: int, version_id: int, *, usuario_id: int | None = None) -> ResultadoImportacion:
    """Importa a esa campaña, dentro de su contexto de seguridad, los hallazgos de esa versión del paquete."""
    with seguridad.con_contexto(usuario_id, [campana_id]):
        return importar_hallazgos(
            campana_id,
            version_id,
            entidades=tuple(settings.VETA_ENTIDADES),
            piezas=piezas_reales(usuario_id),
            transaccion=transaction.atomic,
        )
