"""Bloques de una transcripción de video (portado de `recoleccion/2_videos/v4_compactar.py`).

Los segmentos de Whisper se juntan en bloques `[hh:mm:ss]`: se corta en una pausa de `pausa_bloque_seg` o
más, tras una pregunta (el segmento anterior termina en «?») o cuando el bloque pasaría de `max_bloque_seg`.
Un segmento con `avg_logprob` por debajo de `umbral_dudoso` se marca con ⟨?⟩ (tramo dudoso: se verifica
escuchando el audio).

Diferencia con el prototipo: si dos bloques empiezan en el mismo segundo (una pregunta muy corta seguida de
la respuesta), el localizador se repetiría; VETA los junta en un solo fragmento, porque cada localizador es
único en su documento.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from veta.entorno.dominio.fragmentos import DUDOSO, Fragmento
from veta.entorno.dominio.parametros import ParametrosRecoleccion


@dataclass(frozen=True)
class Segmento:
    inicio: float
    fin: float
    texto: str
    avg_logprob: float


def hms(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def segundos(marca: str) -> int:
    h, m, s = (int(x) for x in marca.split(":"))
    return h * 3600 + m * 60 + s


def bloques(segmentos: Sequence[Segmento], p: ParametrosRecoleccion) -> list[list[Segmento]]:
    actual: list[Segmento] = []
    salida: list[list[Segmento]] = []
    for s in segmentos:
        if actual:
            previo = actual[-1]
            if (
                s.inicio - previo.fin >= p.pausa_bloque_seg
                or previo.texto.rstrip().endswith("?")
                or s.fin - actual[0].inicio > p.max_bloque_seg
            ):
                salida.append(actual)
                actual = []
        actual.append(s)
    if actual:
        salida.append(actual)
    return salida


def texto_bloque(bloque: Sequence[Segmento], p: ParametrosRecoleccion) -> str:
    return " ".join((f"{DUDOSO} " if s.avg_logprob < p.umbral_dudoso else "") + s.texto for s in bloque)


def fragmentos_de_video(segmentos: Sequence[Segmento], p: ParametrosRecoleccion) -> list[Fragmento]:
    juntos: dict[str, str] = {}
    for b in bloques(segmentos, p):
        marca = hms(b[0].inicio)
        texto = texto_bloque(b, p)
        juntos[marca] = f"{juntos[marca]} {texto}" if marca in juntos else texto
    return [
        Fragmento(marca, texto.strip(), i, DUDOSO in texto)
        for i, (marca, texto) in enumerate(juntos.items(), 1)
    ]
