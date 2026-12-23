"""Arma los servicios de las propuestas de números con sus adaptadores reales (E8, sesión 6)."""

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.ia_propuestas import asistente
from veta.entorno.adaptadores.ocr import OcrTesseract
from veta.entorno.adaptadores.orm.repositorio_propuestas import FuentesPropuestasOrm
from veta.entorno.adaptadores.texto_archivos import LectorPdfplumber
from veta.entorno.aplicacion.propuestas_encuesta import Servicios
from veta.ingesta.aplicacion import red


def servicios() -> Servicios:
    return Servicios(
        fuentes=FuentesPropuestasOrm(),
        lector=LectorPdfplumber(),
        ocr=OcrTesseract(),
        ia=asistente(),
        leer=red.leer_original,
        semilla=semillas.reglas_propuestas(),
    )
