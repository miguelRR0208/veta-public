"""Casos de uso de la exportación (E5, sesión 3; RF-G-08, RT-08, IC-17, ADR-007).

- **Solicitar:** valida lo pedido contra los datos de la campaña (municipio o escenario que existen, solo
  hallazgos revisados y vigentes, veda de encuestas), registra la exportación como `encolada` y la encola. Lo
  inválido no se registra.
- **Generar** (en el trabajador, de una en una): vuelve a armar el contenido (la veda pudo empezar entre la
  solicitud y la generación), imprime o tabula, guarda el archivo con su huella y deja la bitácora
  `exportacion`. Si ya no se puede, la exportación queda `fallida` con su motivo y sin archivo. Lo que no está
  `encolado` no se repite (idempotente).
- **Vista previa:** el mismo contenido, sin archivo ni registro (UI-12, sesión 4).

Todo corre en el contexto de seguridad de la campaña (RT-05). La bitácora lleva el tipo, el formato y la
huella; el destinatario queda en la fila de la exportación.
"""

from datetime import date, datetime
from typing import Any

from veta.entregables.dominio.entregable import (
    IMPRESOS,
    MARCA,
    EntregableInvalido,
    NoEncontrado,
    Solicitud,
    huella,
    nombre_archivo,
)
from veta.entregables.puertos.entregables import (
    Ajustes,
    Almacen,
    Cola,
    ExportacionLeida,
    Impresor,
    LectorEntregables,
    RepositorioExportaciones,
    Tabulador,
)
from veta.plataforma.aplicacion import configuracion, operacion

from .contenido import Contenido, armar

OBJETO = "exportacion"


def ajustes_de_campana(campana_id: int) -> Ajustes:
    """Veda y pesos de la configuración vigente de la campaña (plataforma, ADR-024)."""
    vigente = configuracion.vigentes(campana_id)
    p = vigente.parametros
    return Ajustes(
        fecha_jornada=p.fecha_jornada,
        dias_veda=p.dias_veda,
        pesos={
            "oportunidad": p.peso_oportunidad,
            "peso_electoral": p.peso_electoral,
            "necesidad": p.peso_necesidad,
            "deficit_atencion": p.peso_atencion,
            "quejas": p.peso_quejas,
        },
        version_parametros=vigente.id,
    )


def vista_previa(
    campana_id: int, solicitud: Solicitud, *, hoy: date, ajustes: Ajustes, lector: LectorEntregables
) -> dict[str, Any]:
    return armar(campana_id, solicitud, hoy=hoy, ajustes=ajustes, lector=lector).datos


def solicitar(
    campana_id: int,
    solicitud: Solicitud,
    *,
    usuario_id: int | None,
    hoy: date,
    ajustes: Ajustes,
    lector: LectorEntregables,
    repo: RepositorioExportaciones,
    cola: Cola,
) -> int:
    armar(campana_id, solicitud, hoy=hoy, ajustes=ajustes, lector=lector)
    exportacion_id = repo.crear(campana_id, solicitud, usuario_id)
    cola.encolar(exportacion_id, campana_id, usuario_id)
    return exportacion_id


def _encabezado(contenido: Contenido) -> tuple[str, ...]:
    e = contenido.datos["encabezado"]
    return (e["marca"], f"Para: {e['destinatario']}", "Fuentes: " + "; ".join(contenido.fuentes))


def _acerca(contenido: Contenido) -> dict[str, str]:
    e = contenido.datos["encabezado"]
    return {
        "Entregable": contenido.datos["titulo"],
        "Campaña": e["campana"],
        "Fecha": e["fecha_texto"],
        "Destinatario": e["destinatario"],
        "Marca": e["marca"],
        "Uso": f"{MARCA}: no se difunde fuera del equipo de campaña",
        "Fuentes": "; ".join(contenido.fuentes),
        "Estimado": "Lleva datos estimados" if contenido.datos["estimado"] else "Sin datos estimados",
    }


def generar(
    campana_id: int,
    exportacion_id: int,
    *,
    hoy: date,
    ahora: datetime,
    ajustes: Ajustes,
    lector: LectorEntregables,
    repo: RepositorioExportaciones,
    impresor: Impresor,
    tabulador: Tabulador,
    almacen: Almacen,
) -> ExportacionLeida | None:
    """Genera el archivo de una exportación encolada; devuelve cómo quedó (vacío si no había qué hacer)."""
    pedida = repo.leer(campana_id, exportacion_id)
    if pedida is None or pedida.estado != "encolada":
        return None
    s = pedida.solicitud
    try:
        contenido = armar(campana_id, s, hoy=hoy, ajustes=ajustes, lector=lector)
    except (EntregableInvalido, NoEncontrado) as error:
        repo.fallar(exportacion_id, str(error), ahora)
        return repo.leer(campana_id, exportacion_id)
    if s.formato in IMPRESOS:
        archivo = impresor.imprimir(contenido.datos, s.formato)
    else:
        assert contenido.tabla is not None  # noqa: S101  los formatos de tabla solo existen con tabla
        archivo = tabulador.tabular(
            contenido.tabla, formato=s.formato, encabezado=_encabezado(contenido), acerca=_acerca(contenido)
        )
    ruta = almacen.guardar(campana_id, nombre_archivo(s.tipo, s.formato, ahora, s.clave), archivo)
    sha = huella(archivo)
    try:
        repo.terminar(
            exportacion_id,
            ruta=ruta,
            sha256=sha,
            bytes_=len(archivo),
            fuentes=contenido.fuentes,
            ahora=ahora,
            versiones=contenido.versiones,
        )
        operacion.registrar_en_bitacora(
            "exportacion",
            objeto_tipo=OBJETO,
            objeto_id=exportacion_id,
            campana_id=campana_id,
            usuario_id=pedida.solicitado_por,
            detalle={"tipo": s.tipo, "formato": s.formato, "sha256": sha},
        )
    except Exception:
        almacen.borrar(ruta)  # sin registro no queda archivo suelto
        raise
    return repo.leer(campana_id, exportacion_id)
