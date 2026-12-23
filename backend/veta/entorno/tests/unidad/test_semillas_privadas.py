"""Cierre de E8: las semillas de la carpeta privada se usan encima de las plantillas del repositorio."""

from pathlib import Path
from typing import Any

from veta.entorno.adaptadores import semillas


def test_sin_carpeta_privada_se_usa_la_plantilla(settings: Any) -> None:
    settings.VETA_PRIVADO_DIR = None
    assert semillas.ruta("actores.csv") == semillas.carpeta() / "actores.csv"


def test_la_privada_gana_archivo_por_archivo(settings: Any, tmp_path: Path) -> None:
    privada = tmp_path / "semillas" / "discurso"
    privada.mkdir(parents=True)
    (privada / "actores.csv").write_text("actor,nombre,rol,partido,patrones,tipo\n", encoding="utf-8")
    settings.VETA_PRIVADO_DIR = tmp_path
    assert semillas.ruta("actores.csv") == privada / "actores.csv"
    assert semillas.leer_csv("actores.csv") == []
    # Lo que la carpeta privada no trae sale del repositorio.
    assert semillas.ruta("temas.csv") == semillas.carpeta() / "temas.csv"
    # Con `base` explícita no se mezcla nada.
    assert semillas.ruta("actores.csv", tmp_path) == tmp_path / "actores.csv"
