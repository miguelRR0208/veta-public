"""Suscriptor de `gira.eventos_importados`: los hallazgos del paquete entran solos a las campañas que lo
piden.

Cierra la cadena del paquete (ADR-015) sin que el operador salga de la aplicación: `fuente.version_cargada` →
`entorno` → `gira` → aquí. Los hallazgos son una interpretación y pertenecen a una campaña (RF-G-02), así que
solo llegan a las campañas del **usuario que subió el paquete** que activaron la opción «recibir los hallazgos
del paquete». Un paquete que trajo el sistema (carpeta de entrada) no tiene usuario y no manda nada: el
botón del panel sirve para ese caso. Entran en borrador y quedan avisados; repetir el evento no duplica nada
ni repite el aviso.
"""

from veta.compartido.eventos import EventoDominio
from veta.hallazgos.aplicacion.importar_hallazgos import DiscursoSinImportar, ResultadoImportacion
from veta.ingesta.aplicacion import paquetes
from veta.plataforma.aplicacion import destinos, operacion, seguridad

from .importacion import importar

TIPO_AVISO = "hallazgos_importados"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def mensaje(r: ResultadoImportacion) -> str:
    texto = f"Del paquete entraron {_plural(r.creados, 'hallazgo', 'hallazgos')} en borrador"
    if r.detenidos:
        texto += (
            f"; {_plural(r.detenidos, 'no entró', 'no entraron')} por falta de evidencia o datos inválidos"
        )
    return texto + "."


def al_importar_eventos(evento: EventoDominio) -> None:
    version_id = int(evento.carga["version_id"])
    if evento.carga.get("estado") == "detenida":
        return
    usuario = paquetes.usuario_que_registro(version_id)
    if usuario is None:
        return
    for campana_id in destinos.campanas_que_reciben_hallazgos(usuario):
        try:
            r = importar(campana_id, version_id, usuario_id=usuario)
        except DiscursoSinImportar:
            return  # el discurso del paquete se detuvo: no hay a qué ligar la evidencia
        # Solo la primera vez: un evento repetido encuentra todo ya creado y no vuelve a avisar.
        if r.creados or (r.detenidos and not r.ya_existentes):
            with seguridad.con_contexto(usuario, [campana_id]):
                operacion.emitir_aviso(
                    TIPO_AVISO,
                    mensaje(r),
                    campana_id=campana_id,
                    referencia_tipo="bronce.version",
                    referencia_id=version_id,
                )
