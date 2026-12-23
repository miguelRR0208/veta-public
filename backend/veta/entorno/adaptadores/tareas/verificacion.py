"""Verificador de cifras (E8, sesión 2): siembra de su configuración y cotejo contra lo oficial.

El cotejo corre al terminar de importar un paquete (`discurso.documentos_importados`), cuando cambian los
valores oficiales (`oro.indicadores_actualizados`) y a mano (`cotejar_cifras`). Es idempotente: un evento
entregado dos veces no cambia nada.
"""

from pathlib import Path

from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.entorno.adaptadores import semillas
from veta.entorno.aplicacion.cotejar_cifras import ResultadoCotejo, cotejar_cifras
from veta.entorno.aplicacion.sembrar_verificacion import ResultadoSiembraVerificacion, sembrar
from veta.plataforma.aplicacion import catalogo_actores, operacion
from veta.territorial.aplicacion import valores_oficiales

from ..orm.repositorio_verificacion import RepositorioConfiguracionVerificacionOrm, RepositorioCotejoOrm


def sembrar_verificacion(base: Path | None = None) -> ResultadoSiembraVerificacion:
    return sembrar(
        semillas.semillas_verificacion(base),
        repo=RepositorioConfiguracionVerificacionOrm(),
        sembrar_vinculos=catalogo_actores.sembrar_vinculos,
        transaccion=transaction.atomic,
    )


def cotejar() -> ResultadoCotejo:
    return cotejar_cifras(
        repo=RepositorioCotejoOrm(),
        valores_de=valores_oficiales.valores_de,
        no_declarados=semillas.periodos_no_declarados(),
        publicar=operacion.publicar,
        transaccion=transaction.atomic,
    )


def al_cambiar_datos(evento: EventoDominio) -> None:
    cotejar()
