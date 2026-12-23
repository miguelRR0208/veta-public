"""Suscriptor que refresca la lectura del discurso cuando `entorno` termina de importar un paquete (ADR-014).

Refrescar dos veces da lo mismo, así que un evento entregado dos veces no daña nada.
"""

from veta.compartido.eventos import EventoDominio

from ..orm.lectura import refrescar_lectura


def al_importar_documentos(evento: EventoDominio) -> None:
    refrescar_lectura()
