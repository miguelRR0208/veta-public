"""Validación de afirmaciones capturadas en VETA (UI-11, RF-G-05, RT-18; E10 sesión 5).

- **Valores propuestos** (`plata.valor_propuesto`): el operador acepta el valor como nuevo en el catálogo
  (tema o blanco) o lo asigna a uno existente (tema, blanco o actor mencionado), o lo rechaza (blanco o actor
  mencionado; un tema siempre se asigna, porque la afirmación quedaría «por clasificar»). Un actor nuevo se da
  de alta en el catálogo de actores (plataforma) y luego se asigna: aquí no se crean personas (R5).
- **Verificación**: el operador marca el estado de verificación de afirmaciones capturadas en VETA (por
  ejemplo, «verificado» tras escuchar el audio o leer la fuente). Las del paquete no se tocan: se corrigen en
  el origen.
Cada cambio queda en la bitácora y publica `discurso.afirmacion_aprobada` (refresca la lectura de entorno).
El llamador abre la transacción.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from veta.compartido.eventos import EventoDominio
from veta.entorno.aplicacion.captura import EVENTO_AFIRMACION_APROBADA
from veta.entorno.dominio.semillas import clave_de_medio
from veta.entorno.puertos.validacion import RepositorioValidacion
from veta.plataforma.aplicacion import operacion

NUEVO, EXISTENTE, RECHAZAR = "nuevo", "existente", "rechazar"
ESTADOS_VERIFICACION = ("verificado", "por_verificar_audio", "por_verificar_fuente", "contradicho")
TIPOS_BLANCO = ("actor", "partido", "gobierno", "legislativo", "otro")


class ErrorValidacion(ValueError):
    pass


@dataclass(frozen=True)
class Decision:
    accion: str  # nuevo | existente | rechazar
    clave: str = ""  # existente: clave del catálogo; nuevo: clave propuesta (vacía = se deriva del valor)
    descripcion: str = ""
    ambito: str = ""  # tema nuevo
    tipo_blanco: str = ""  # blanco nuevo


def _publicar(afirmacion_ids: Sequence[str], usuario_id: int | None, paso: str) -> None:
    for a in afirmacion_ids:
        operacion.publicar(
            EventoDominio(
                EVENTO_AFIRMACION_APROBADA,
                {"afirmacion_id": a, "usuario_id": usuario_id, "validacion": paso},
                f"{EVENTO_AFIRMACION_APROBADA}:{a}:{paso}:{uuid.uuid4().hex[:12]}",
            )
        )


def resolver_valor(
    repo: RepositorioValidacion, pk: int, decision: Decision, *, usuario_id: int | None
) -> str:
    """Devuelve el estado final del valor (D-73)."""
    v = repo.valor(pk)
    if v is None:
        raise ErrorValidacion("No existe ese valor propuesto")
    if v.estado != "pendiente":
        raise ErrorValidacion("Ese valor ya se resolvió")
    if not v.afirmacion_vigente:
        raise ErrorValidacion("La afirmación ya no está vigente")
    if decision.accion == NUEVO:
        if v.campo == "actor_mencionado":
            raise ErrorValidacion("Un actor nuevo se da de alta en el catálogo de actores; después se asigna")
        clave = clave_de_medio(decision.clave or v.valor)
        if not clave:
            raise ErrorValidacion("La clave no puede ir vacía")
        if repo.existe(v.campo, clave):
            raise ErrorValidacion(f"Ya existe «{clave}» en el catálogo: asígnalo como existente")
        descripcion = decision.descripcion.strip() or v.valor
        if v.campo == "tema":
            repo.crear_tema(clave, descripcion, decision.ambito.strip() or None)
        else:
            if decision.tipo_blanco not in TIPOS_BLANCO:
                raise ErrorValidacion("Elige el tipo del blanco")
            repo.crear_blanco(clave, decision.tipo_blanco, descripcion)
        repo.asignar(v.afirmacion_id, v.campo, clave)
        estado = "aceptado"
    elif decision.accion == EXISTENTE:
        if not repo.existe(v.campo, decision.clave):
            raise ErrorValidacion("Elige un valor del catálogo")
        repo.asignar(v.afirmacion_id, v.campo, decision.clave)
        estado = "rechazado"
    elif decision.accion == RECHAZAR:
        if v.campo == "tema":
            raise ErrorValidacion("Un tema propuesto se acepta o se asigna a uno existente")
        estado = "rechazado"
    else:
        raise ErrorValidacion("Acción desconocida")
    repo.resolver(pk, estado, usuario_id)
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo="plata.valor_propuesto",
        objeto_id=pk,
        usuario_id=usuario_id,
        detalle={
            "paso": "valor_propuesto_resuelto",
            "campo": v.campo,
            "accion": decision.accion,
            "estado": estado,
            "afirmacion_id": v.afirmacion_id,
        },
    )
    _publicar([v.afirmacion_id], usuario_id, "valor_propuesto")
    return estado


def marcar_verificacion(
    repo: RepositorioValidacion, afirmacion_ids: Sequence[str], estado: str, *, usuario_id: int | None
) -> tuple[int, int]:
    """(cambiadas, omitidas): solo cambian las capturadas en VETA y vigentes."""
    if estado not in ESTADOS_VERIFICACION:
        raise ErrorValidacion("Estado de verificación desconocido")
    propias = repo.de_veta(afirmacion_ids)
    cambiadas = repo.fijar_verificacion(propias, estado, usuario_id) if propias else 0
    if propias:
        operacion.registrar_en_bitacora(
            "cambio",
            objeto_tipo="afirmacion",
            objeto_id=None,
            usuario_id=usuario_id,
            detalle={"paso": "verificacion_afirmacion", "estado": estado, "afirmaciones": propias[:200]},
        )
        _publicar(propias, usuario_id, f"verificacion_{estado}")
    return cambiadas, len(afirmacion_ids) - len(propias)
