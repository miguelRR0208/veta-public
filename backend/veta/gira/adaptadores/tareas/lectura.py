"""Suscriptor que refresca la lectura de visitas cuando cambian los eventos (ADR-014).

Corre cuando `gira` termina de importar los eventos y cuando el operador registra o retira una visita en VETA
(E11). Refrescar dos veces da lo mismo, así que un evento entregado dos veces no daña nada.
"""

from veta.compartido.eventos import EventoDominio

from ..orm.lectura import refrescar_lectura


def al_importar_eventos(evento: EventoDominio) -> None:
    refrescar_lectura()


def al_registrar_visita(evento: EventoDominio) -> None:
    refrescar_lectura()
