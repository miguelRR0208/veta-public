"""Punto de entrada de Django: registra el panel de adaptadores/admin."""

from .adaptadores.admin import (  # noqa: F401
    panel,
    panel_anuncios,
    panel_lectura,
    panel_marcas,
    panel_propuestas,
    panel_recoleccion,
    panel_registros,
    panel_validacion,
    panel_verificacion,
    panel_videos,
)
