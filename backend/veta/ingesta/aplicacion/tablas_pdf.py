"""Casos de uso de las tablas de un PDF (M-05, IC-05; R7: ningún número de un PDF pasa a plata sin revisión).

- `extraer_tablas`: al registrarse un PDF de un conjunto M-05 se extraen sus tablas con su página y su número
  en la página. Todas nacen `pendiente`; la que trae una columna de dato personal absoluto en el encabezado se
  descarta sola (RT-13) con su motivo. Un aviso pide revisarlas. Idempotente: si ya se extrajeron, no repite.
- `revisar_tabla`: una persona aprueba o descarta cada tabla (y dice cuántas filas son encabezado). Cuando no
  queda ninguna pendiente y hay al menos una aprobada, la versión está lista para procesarse.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from veta.ingesta.dominio.pdf import (
    ESTADO_APROBADA,
    ESTADO_DESCARTADA,
    ESTADO_PENDIENTE,
    columnas_personales,
    encabezado_y_filas,
)
from veta.ingesta.puertos.seguimiento import ExtractorPdf, RepositorioTablasPdf
from veta.plataforma.aplicacion import operacion as servicios

AVISO = "tablas_pdf_por_revisar"


class Operacion:
    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        servicios.registrar_en_bitacora(accion, **datos)

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        servicios.emitir_aviso(tipo, mensaje, **datos)


def extraer_tablas(
    version_id: int,
    *,
    repo: RepositorioTablasPdf,
    extractor: ExtractorPdf,
    raiz_bronce: Path,
    operacion: Operacion | None = None,
) -> str:
    """Resultado: no_aplica, existente o extraida."""
    operacion = operacion or Operacion()
    ruta = repo.ruta_si_es_pdf_m05(version_id)
    if ruta is None:
        return "no_aplica"
    if repo.tiene_tablas(version_id):
        return "existente"
    extraidas = extractor.extraer(raiz_bronce / ruta)
    guardar = []
    for tabla in extraidas:
        encabezado, _ = encabezado_y_filas(tabla.celdas, 1)
        personales = columnas_personales(encabezado)
        if personales:
            nota = f"Descartada sola: el encabezado trae datos personales ({', '.join(personales)}) (RT-13)"
            guardar.append((tabla, ESTADO_DESCARTADA, nota))
        else:
            guardar.append((tabla, ESTADO_PENDIENTE, ""))
    repo.guardar_tablas(version_id, guardar)
    pendientes = sum(1 for _, estado, _ in guardar if estado == ESTADO_PENDIENTE)
    if pendientes:
        mensaje = f"La versión {version_id} (PDF) trae {pendientes} tablas por revisar antes de pasar a plata"
    else:
        mensaje = (
            f"La versión {version_id} (PDF) no trae tablas que se puedan revisar ({len(extraidas)} extraídas)"
        )
    operacion.emitir_aviso(AVISO, mensaje, referencia_tipo="bronce.version", referencia_id=version_id)
    return "extraida"


@dataclass(frozen=True)
class Revisada:
    version_id: int
    lista: bool  # sin pendientes y con al menos una aprobada: ya se puede procesar


class RevisionInvalida(ValueError):
    pass


def revisar_tabla(
    tabla_id: int,
    *,
    aprobar: bool,
    usuario_id: int | None,
    momento: datetime,
    repo: RepositorioTablasPdf,
    filas_encabezado: int | None = None,
    nota: str = "",
    operacion: Operacion | None = None,
) -> Revisada:
    operacion = operacion or Operacion()
    tabla = repo.tabla(tabla_id)
    if tabla is None:
        raise RevisionInvalida(f"No existe la tabla {tabla_id}")
    if aprobar and usuario_id is None:
        raise RevisionInvalida("Solo una persona aprueba una tabla de un PDF (R7)")
    encabezado = filas_encabezado or tabla.filas_encabezado
    if not 1 <= encabezado < len(tabla.celdas):
        raise RevisionInvalida("Las filas de encabezado deben dejar al menos una fila de datos")
    if aprobar:
        cabeza, _ = encabezado_y_filas(tabla.celdas, encabezado)
        if columnas_personales(cabeza):
            raise RevisionInvalida(
                "El encabezado trae datos personales: la tabla no se puede aprobar (RT-13)"
            )
    estado = ESTADO_APROBADA if aprobar else ESTADO_DESCARTADA
    repo.decidir(tabla_id, estado, usuario_id, momento, encabezado, nota)
    operacion.registrar_en_bitacora(
        "revision",
        objeto_tipo="bronce.tabla_pdf",
        objeto_id=tabla_id,
        usuario_id=usuario_id,
        detalle={"estado": estado, "filas_encabezado": encabezado},
    )
    estados = [t.estado for t in repo.tablas(tabla.version_id)]
    lista = ESTADO_PENDIENTE not in estados and ESTADO_APROBADA in estados
    return Revisada(tabla.version_id, lista)
