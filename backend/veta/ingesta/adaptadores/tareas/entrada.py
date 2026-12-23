"""Tarea de Django-Q2: revisa la carpeta de entrada de M-08 (`VETA_ENTRADA_DIR`, en WSL `~/veta-entrada`).

Cada archivo con su ficha al lado (`<archivo>.ficha.json`) se registra. Lo registrado (o que ya existía)
pasa con su ficha a `procesados/`; lo rechazado, a `rechazados/` con un `<archivo>.motivo.txt` que dice
qué reglas lo detuvieron (sin contenido). Lo que no tiene ficha se queda: el operador la escribe desde el
panel. Un archivo modificado hace menos de un minuto se deja para la siguiente vuelta (puede seguir
copiándose). Se programa con `programar_tareas`.
"""

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction

from veta.ingesta.aplicacion.registrar_version import ResultadoRegistro, registrar_version
from veta.ingesta.dominio.entrada import (
    SUFIJO_MOTIVO,
    TipoEntrada,
    clasificar_entrada,
    esta_estable,
    nombre_ficha,
)

from ..archivos.almacen import AlmacenEnDisco
from ..archivos.encabezados import LectorEncabezadosArchivo
from ..orm.repositorio import RepositorioBronceOrm

PROCESADOS = "procesados"
RECHAZADOS = "rechazados"


@dataclass(frozen=True)
class ResumenEntrada:
    registrados: int = 0
    existentes: int = 0
    rechazados: int = 0
    sin_ficha: int = 0
    en_copia: int = 0


def _apartar(entrada: Path, archivo: Path, ficha: Path, carpeta: str) -> None:
    destino = entrada / carpeta
    destino.mkdir(exist_ok=True)
    for ruta in (archivo, ficha):
        shutil.move(str(ruta), str(destino / ruta.name))


def _motivo(resultado: ResultadoRegistro) -> str:
    return "\n".join(f"{i.regla}: {i.detalle}" for i in resultado.incidencias) + "\n"


def _leer_ficha(ruta: Path) -> dict[str, object]:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def revisar_entrada(espera: int = 60) -> ResumenEntrada:
    entrada = Path(settings.VETA_ENTRADA_DIR)
    if not entrada.is_dir():
        return ResumenEntrada()
    conteo = {"registrados": 0, "existentes": 0, "rechazados": 0, "sin_ficha": 0, "en_copia": 0}
    ahora = time.time()
    almacen = AlmacenEnDisco(Path(settings.VETA_BRONCE_DIR))
    for archivo in sorted(p for p in entrada.iterdir() if p.is_file()):
        if clasificar_entrada(archivo.name) is not TipoEntrada.ARCHIVO:
            continue
        ficha = entrada / nombre_ficha(archivo.name)
        if not ficha.exists():
            conteo["sin_ficha"] += 1
            continue
        if not all(
            esta_estable(modificado=p.stat().st_mtime, ahora=ahora, espera=espera) for p in (archivo, ficha)
        ):
            conteo["en_copia"] += 1
            continue
        datos = _leer_ficha(ficha)
        obtenido_por = str(datos.pop("obtenido_por", "") or "sistema")
        resultado = registrar_version(
            archivo,
            datos,
            obtenido_por=obtenido_por,
            repo=RepositorioBronceOrm(),
            almacen=almacen,
            lector=LectorEncabezadosArchivo(),
            transaccion=transaction.atomic,
        )
        if resultado.estado == "rechazada":
            (entrada / RECHAZADOS).mkdir(exist_ok=True)
            (entrada / RECHAZADOS / (archivo.name + SUFIJO_MOTIVO)).write_text(
                _motivo(resultado), encoding="utf-8"
            )
            _apartar(entrada, archivo, ficha, RECHAZADOS)
            conteo["rechazados"] += 1
        else:
            _apartar(entrada, archivo, ficha, PROCESADOS)
            conteo["registrados" if resultado.estado == "registrada" else "existentes"] += 1
    return ResumenEntrada(**conteo)
