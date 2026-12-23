"""Abrir una evidencia hasta su documento, su párrafo o su minuto (RF-G-10, ADR-014).

El visor de evidencia es el mismo para toda evidencia: hallazgos, ficha del municipio y, más adelante,
entregables. La evidencia vive en dos módulos: las afirmaciones, propuestas, cifras, encuestas y trayectoria,
en `entorno`; los eventos, en `gira`. `hallazgos` está por encima de los dos, así que compone la respuesta
sin que ellos se conozcan entre sí. Un evento no trae párrafo: abre el documento que lo respalda y nada más
(no se inventa un localizador).

E11, sesión 3 (decisión 18): la evidencia `demanda_ciudadana` de un hallazgo es la señal de entorno
(`senal_ciudadana`), pero se abre **sin el texto del fragmento**: tema, tipo, fecha y medio (R5). La
`percepcion` (9 dic 2026) se abre igual: tono, quién lo dice, tema y documento, sin la cita.
"""

from dataclasses import replace

from veta.entorno.aplicacion import evidencia as entorno
from veta.gira.aplicacion import lectura as gira

__all__ = ["ClaveNoValida", "NoEncontrado", "abrir_evidencia"]

NoEncontrado = (entorno.NoEncontrado, gira.NoEncontrado)
ClaveNoValida = (entorno.ClaveNoValida, gira.ClaveNoValida)
DEMANDA = "demanda_ciudadana"
SENAL = "senal_ciudadana"
PERCEPCION = "percepcion"


def abrir_evidencia(tipo: str, clave: str) -> entorno.EvidenciaLeida:
    """La evidencia lista para mostrar. Lanza `NoEncontrado` si el tipo no se abre aquí o no existe."""
    if tipo == DEMANDA:
        senal = entorno.leer_evidencia(SENAL, clave)
        return replace(senal, tipo=DEMANDA, localizador=None, contexto=())
    if tipo == PERCEPCION:
        p = entorno.leer_evidencia(PERCEPCION, clave)
        return replace(p, localizador=None, contexto=())
    if tipo != "evento":
        return entorno.leer_evidencia(tipo, clave)
    e = gira.leer_evento(clave)
    documento = entorno.leer_documento(e.doc_id)
    return entorno.EvidenciaLeida(
        tipo="evento",
        clave=e.evento_id,
        resumen=documento.titulo if documento else (e.notas or e.evento_id),
        vigente=e.vigente,
        fecha=e.fecha,
        actor=entorno.ActorLeido(e.actor.clave, e.actor.nombre, e.actor.tipo),
        datos=(
            ("tipo", e.tipo),
            ("fecha_es_publicacion", "si" if e.fecha_es_publicacion else "no"),
            ("municipio", e.cvegeo),
            ("localidad", e.localidad),
            ("con_quien", ", ".join(e.con_quien) or None),
        ),
        documento=documento,
    )
