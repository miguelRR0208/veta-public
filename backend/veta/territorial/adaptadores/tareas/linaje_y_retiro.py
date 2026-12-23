"""Linaje y retiro de fuentes en territorial (E6, sesión 3; RT-02, RT-16).

- Linaje de lo calculado: cada dato citable depende de las versiones de su valor y de su valor anterior. Se
  escribe al crearlo y se llena hacia atrás con `ingesta.linaje_solicitado` (idempotente: reemplaza).
- Conteo por versión (para listar lo que depende de una fuente antes de retirarla) y borrado al recibir
  `fuente.retirada`: primero los datos citables de esas versiones y después las tablas de oro con llave a la
  versión, en el orden que permiten sus llaves (varias pasadas). Las unidades espaciales se van con sus
  cruces (CASCADE, E7 Sesión 3) y las teselas de esas versiones se borran del volumen `tiles` con su
  manifiesto y su linaje. Al final se refrescan las vistas de lectura.
"""

from collections.abc import Sequence
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.db import models, transaction
from django.db.models import ProtectedError, Q

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import linaje
from veta.territorial.aplicacion.generar_teselas import retirar_tesela

from ..orm.destacados import DatoCitable
from ..orm.lectura import refrescar_lectura

DESTINO_CITABLE = "oro.dato_citable"
MAX_PASADAS = 10


def registrar_linaje_citable(dato: DatoCitable) -> None:
    versiones = {dato.indicador_valor.version_id}
    if dato.indicador_valor_anterior is not None:
        versiones.add(dato.indicador_valor_anterior.version_id)
    linaje.registrar_linaje(DESTINO_CITABLE, int(dato.pk), versiones)


def llenar_linaje(evento: EventoDominio) -> None:
    with transaction.atomic():
        for dato in DatoCitable.objects.select_related("indicador_valor", "indicador_valor_anterior"):
            registrar_linaje_citable(dato)


def _tablas_por_version() -> list[type[models.Model]]:
    salida = []
    for modelo in apps.get_app_config("territorial").get_models():
        campo = next((f for f in modelo._meta.fields if f.name == "version"), None)
        relacionado = getattr(campo, "related_model", None)
        if relacionado is not None and relacionado._meta.label == "ingesta.Version":
            salida.append(modelo)
    return salida


def _nombre(modelo: type[models.Model]) -> str:
    return modelo._meta.db_table.replace('"', "")


def contar_por_version(version_ids: Sequence[int]) -> dict[str, int]:
    conteo = {
        _nombre(m): m._default_manager.filter(version_id__in=version_ids).count()
        for m in _tablas_por_version()
    }
    conteo[DESTINO_CITABLE] = _citables(version_ids).count()
    return conteo


def _citables(version_ids: Sequence[int]) -> models.QuerySet[DatoCitable]:
    return DatoCitable.objects.filter(
        Q(indicador_valor__version_id__in=version_ids)
        | Q(indicador_valor_anterior__version_id__in=version_ids)
    )


def al_retirar_fuente(evento: EventoDominio) -> None:
    version_ids = [int(v) for v in evento.carga["version_ids"]]
    if not version_ids:
        return
    with transaction.atomic():
        citables = list(_citables(version_ids).values_list("pk", flat=True))
        DatoCitable.objects.filter(pk__in=citables).delete()
        linaje.quitar_linaje(DESTINO_CITABLE, citables)
        pendientes = _tablas_por_version()
        for _ in range(MAX_PASADAS):
            siguientes = []
            for modelo in pendientes:
                try:
                    with transaction.atomic():
                        modelo._default_manager.filter(version_id__in=version_ids).delete()
                except ProtectedError:
                    siguientes.append(modelo)  # otra tabla de esa versión depende de esta: va después
            if not siguientes:
                break
            pendientes = siguientes
        else:
            raise RuntimeError(f"No se pudieron borrar: {', '.join(_nombre(m) for m in pendientes)}")
    # E7, Sesión 3: las teselas de las versiones retiradas se borran del volumen con su
    # manifiesto y su linaje; si una tesela ya no está, no se detiene el retiro.
    for tipo, ids in linaje.destinos_de_versiones(version_ids).items():
        if not tipo.startswith("tiles."):
            continue
        for version_id in ids:
            if version_id in version_ids:
                retirar_tesela(
                    tipo.removeprefix("tiles."),
                    version_id,
                    salida=Path(settings.VETA_TILES_DIR),
                    quitar_linaje=linaje.quitar_linaje,
                )
    refrescar_lectura()


class LectorVersionesOrm:
    def de_valores(self, valor_ids: Sequence[int]) -> dict[int, int]:
        from ..orm.valores import IndicadorValor

        return dict(IndicadorValor.objects.filter(pk__in=valor_ids).values_list("pk", "version_id"))
