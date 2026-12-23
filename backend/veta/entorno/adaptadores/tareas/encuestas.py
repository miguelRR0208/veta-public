"""Detección de posibles encuestas (E8, sesión 4): la corre cada recolección de prensa y el comando
`detectar_encuestas`. Idempotente: un texto pasa por el detector una sola vez."""

from django.db import transaction

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.repositorio_encuestas import RepositorioEncuestasOrm
from veta.entorno.aplicacion import captura_encuestas


def detectar() -> int:
    with transaction.atomic():
        return captura_encuestas.detectar_posibles(RepositorioEncuestasOrm(), semillas.reglas_deteccion())
