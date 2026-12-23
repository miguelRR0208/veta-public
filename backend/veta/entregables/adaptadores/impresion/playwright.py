"""Impresor con Playwright y Chromium sin interfaz (ADR-007; E5, sesión 3).

Abre la vista de impresión de la SPA compilada (`imprimir.html`) **sin red**: cada petición del navegador se
contesta desde la carpeta de la SPA (`VETA_SPA_DIR`) y todo lo demás se aborta. Los datos de la vista se
inyectan antes de cargarla (`window.__VETA_IMPRESION__`): no hace falta sesión y la página no puede pedir
otra cosa. Las tipografías (DM Sans y Manrope, con acentos) vienen dentro de la compilación (@fontsource).

- **PDF:** tamaño carta, con la marca de uso interno en el encabezado y en el pie de cada página (RT-08).
- **PNG:** vertical, 390 px de ancho a 3× (1170 px), para leerse en un teléfono sin acercar.
"""

import json
from collections.abc import Mapping
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.conf import settings
from playwright.sync_api import Route, sync_playwright

ORIGEN = "http://impresion.veta"
RUTA_SPA = "/static/spa/"
ANCHO_TELEFONO = 390
ESCALA_PNG = 3
ESPERA_MS = 30_000


class SinVistaDeImpresion(RuntimeError):
    pass


def _plantilla(izquierda: str, derecha: str) -> str:
    return (
        '<div style="width:100%;margin:0 14mm;font-size:8px;color:#1A222D;font-family:sans-serif;'
        'display:flex;justify-content:space-between;gap:8px">'
        f"<span><strong>{izquierda}</strong></span><span>{derecha}</span></div>"
    )


class ImpresorPlaywright:
    def __init__(self, spa: Path | str | None = None) -> None:
        self.spa = Path(spa or settings.VETA_SPA_DIR).resolve()

    def _servir(self, route: Route) -> None:
        url = urlparse(route.request.url)
        if f"{url.scheme}://{url.netloc}" != ORIGEN or not url.path.startswith(RUTA_SPA):
            route.abort()
            return
        archivo = (self.spa / unquote(url.path.removeprefix(RUTA_SPA))).resolve()
        if not archivo.is_relative_to(self.spa) or not archivo.is_file():
            route.fulfill(status=404, body="")
            return
        route.fulfill(path=archivo)

    def imprimir(self, datos: Mapping[str, object], formato: str) -> bytes:
        if not (self.spa / "imprimir.html").is_file():
            raise SinVistaDeImpresion(
                f"Falta la vista de impresión en {self.spa}: "
                "compila la SPA (pnpm build) o reconstruye la imagen"
            )
        png = formato == "png"
        encabezado = datos.get("encabezado")
        assert isinstance(encabezado, Mapping)  # noqa: S101  lo arma la capa de aplicación
        with sync_playwright() as p:
            navegador = p.chromium.launch()
            try:
                contexto = navegador.new_context(
                    viewport={"width": ANCHO_TELEFONO if png else 816, "height": 844 if png else 1056},
                    device_scale_factor=ESCALA_PNG if png else 1,
                    locale="es-MX",
                    timezone_id="America/Mexico_City",
                )
                contexto.route("**/*", self._servir)
                pagina = contexto.new_page()
                pagina.add_init_script(
                    script=f"window.__VETA_IMPRESION__ = {json.dumps(dict(datos), ensure_ascii=True)};"
                )
                pagina.goto(f"{ORIGEN}{RUTA_SPA}imprimir.html", wait_until="load", timeout=ESPERA_MS)
                pagina.wait_for_selector("body[data-listo='si']", state="attached", timeout=ESPERA_MS)
                if png:
                    return pagina.screenshot(full_page=True, type="png")
                pagina.emulate_media(media="print")
                marca = escape(str(encabezado["marca"]))
                return pagina.pdf(
                    format="Letter",
                    print_background=True,
                    margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"},
                    display_header_footer=True,
                    header_template=_plantilla(marca, f"Para: {escape(str(encabezado['destinatario']))}"),
                    footer_template=_plantilla(
                        marca, 'Página <span class="pageNumber"></span> de <span class="totalPages"></span>'
                    ),
                )
            finally:
                navegador.close()
