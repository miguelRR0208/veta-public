"""Cola de lectura manual (E10, sesión 3; plan de E10, «Cola de lectura manual»).

El operador abre la nota en su navegador, copia solo el cuerpo y lo pega (o sube un PDF o un texto). VETA
guarda lo pegado como original en bronce con su huella y origen «manual», y la nota sale de la cola; en el
siguiente procesamiento se limpia con las reglas del medio, se anonimiza y entra a un lote. El medio no
cambia: si es medio propio, lo sigue siendo (R8). Nunca se evade un bloqueo: VETA no abre la página.

Relectura (decisión del 9 nov, opción b): si la nota ya estaba en un lote con texto corto, el texto nuevo la
saca de ese lote solo si el lote sigue abierto y la nota no tiene capturas; si no, el texto se guarda y queda
un aviso (el texto leído se conserva).
"""

from dataclasses import dataclass

from veta.entorno.puertos.recoleccion import NotaEnCola, RepositorioLecturaManual
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

PENDIENTE, PEGADA, DESCARTADA, NO_RECUPERABLE = "pendiente", "pegada", "descartada", "no_recuperable"
_CIERRES = (DESCARTADA, NO_RECUPERABLE)
MAX_MOTIVO = 300


class LecturaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class ResultadoPegado:
    doc_id: str
    aviso: str | None


def _nota(repo: RepositorioLecturaManual, lectura_id: int) -> NotaEnCola:
    nota = repo.nota(lectura_id)
    if nota is None:
        raise LecturaInvalida("La nota no está en la cola de lectura manual")
    if nota.estado != PENDIENTE:
        raise LecturaInvalida(f"La nota ya está «{nota.estado}»: no admite cambios")
    return nota


def pegar(
    repo: RepositorioLecturaManual, lectura_id: int, texto: str, *, usuario_id: int | None
) -> ResultadoPegado:
    nota = _nota(repo, lectura_id)
    cuerpo = texto.replace("\r\n", "\n").strip()
    if not cuerpo:
        raise LecturaInvalida("Pega el cuerpo de la nota o sube un archivo con texto")
    original = red.guardar_original(f"{nota.doc_id}.txt", cuerpo.encode())
    aviso = None
    if nota.en_lote_abierto and nota.capturas == 0:
        repo.sacar_de_lote(lectura_id)
    elif nota.en_lote_abierto or nota.en_lote_cerrado:
        aviso = (
            f"{nota.doc_id} ya se leyó en un lote con capturas o terminado: el texto nuevo se guarda, "
            "pero se conserva el que se leyó"
        )
    repo.pegar(lectura_id, original, usuario_id)
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo="bronce.lectura_manual",
        objeto_id=lectura_id,
        usuario_id=usuario_id,
        detalle={"paso": "lectura_pegada", "doc_id": nota.doc_id, "sha256": original.sha256, "aviso": aviso},
    )
    return ResultadoPegado(nota.doc_id, aviso)


def cerrar(
    repo: RepositorioLecturaManual,
    lectura_id: int,
    estado: str,
    motivo_tipo: str,
    motivo: str = "",
    *,
    usuario_id: int | None,
) -> None:
    """Descarta la nota o la marca no recuperable, con motivo de D-74. No vuelve a la cola."""
    if estado not in _CIERRES:
        raise LecturaInvalida(f"Estado no válido: {estado}")
    if not motivo_tipo:
        raise LecturaInvalida("Elige un motivo")
    nota = _nota(repo, lectura_id)
    repo.cerrar(lectura_id, estado, motivo_tipo, motivo.strip()[:MAX_MOTIVO], usuario_id)
    operacion.registrar_en_bitacora(
        "cambio",
        objeto_tipo="bronce.lectura_manual",
        objeto_id=lectura_id,
        usuario_id=usuario_id,
        detalle={"paso": f"lectura_{estado}", "doc_id": nota.doc_id, "motivo": motivo_tipo},
    )
