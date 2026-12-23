"""Repositorio ORM del retiro de fuentes (RT-16): lo que ingesta guarda por versión, en orden de borrado."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from django.apps import apps
from django.conf import settings
from django.db import models

from veta.ingesta.aplicacion.retiro import FuenteRetirable

from .bronce import Fuente, Version
from .plata import Carga, Cuarentena, MarcaCalidad, Validacion
from .seguimiento import TablaPdf


def _tablas_por_version() -> list[type[models.Model]]:
    """Las tablas de plata de ingesta con llave a la versión (una por conjunto y la genérica)."""
    salida = []
    for modelo in apps.get_app_config("ingesta").get_models():
        tabla = modelo._meta.db_table
        if not tabla.startswith('plata"') or modelo is Carga:
            continue
        campo = next((f for f in modelo._meta.fields if f.name == "version"), None)
        if campo is not None and getattr(campo, "related_model", None) is Version:
            salida.append(modelo)
    return salida


def _gestor(modelo: type[models.Model]) -> Any:
    return modelo._default_manager


def _nombre(modelo: type[models.Model]) -> str:
    return modelo._meta.db_table.replace('"', "")


class RepositorioRetiroOrm:
    def fuente(self, clave: str) -> FuenteRetirable | None:
        f = Fuente.objects.filter(clave=clave).first()
        return FuenteRetirable(f.pk, f.clave, f.removible) if f else None

    def versiones(self, fuente_id: int) -> list[tuple[int, str]]:
        return list(
            Version.objects.filter(conjunto__fuente_id=fuente_id)
            .exclude(estado_id="retirada")
            .order_by("pk")
            .values_list("pk", "ruta")
        )

    def contar_plata(self, version_ids: Sequence[int]) -> dict[str, int]:
        conteo: dict[str, int] = {}
        for modelo in _tablas_por_version():
            conteo[_nombre(modelo)] = _gestor(modelo).filter(version_id__in=version_ids).count()
        conteo["plata.carga"] = Carga.objects.filter(version_id__in=version_ids).count()
        conteo["bronce.tabla_pdf"] = TablaPdf.objects.filter(version_id__in=version_ids).count()
        return {t: n for t, n in conteo.items() if n}

    def borrar_plata(self, version_ids: Sequence[int]) -> dict[str, int]:
        borrado: dict[str, int] = {}
        cargas = Carga.objects.filter(version_id__in=version_ids)
        borrado["plata.marca_calidad"] = MarcaCalidad.objects.filter(carga__in=cargas).delete()[0]
        borrado["plata.cuarentena"] = Cuarentena.objects.filter(validacion__carga__in=cargas).delete()[0]
        borrado["plata.validacion"] = Validacion.objects.filter(carga__in=cargas).delete()[0]
        for modelo in _tablas_por_version():
            borrado[_nombre(modelo)] = _gestor(modelo).filter(version_id__in=version_ids).delete()[0]
        borrado["plata.carga"] = cargas.delete()[0]
        borrado["bronce.tabla_pdf"] = TablaPdf.objects.filter(version_id__in=version_ids).delete()[0]
        return {t: n for t, n in borrado.items() if n}

    def marcar_retiradas(self, version_ids: Sequence[int]) -> None:
        Version.objects.filter(pk__in=version_ids).update(estado_id="retirada")


def borrar_de_bronce(ruta: str) -> None:
    """Borra el archivo de la versión (solo lectura en disco: se borra por su carpeta)."""
    archivo = Path(settings.VETA_BRONCE_DIR) / ruta
    archivo.unlink(missing_ok=True)
