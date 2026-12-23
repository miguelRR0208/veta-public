"""OCR con Tesseract (E8, sesión 6): páginas escaneadas de un estudio en PDF e imágenes de encuestas.

Usa el binario `tesseract` de la imagen (con el idioma español) por medio de `pytesseract`. Si el binario no
está, `disponible()` lo dice y el caso de uso avisa en vez de fallar. Lo leído solo alimenta propuestas que el
operador revisa (R7); no se guarda.
"""

import importlib.util
import io
import shutil
from collections.abc import Sequence

import pdfplumber
from django.conf import settings
from PIL import Image

MAX_PIXELES = 40_000_000  # defensa contra imágenes infladas


class OcrTesseract:
    def __init__(self, idioma: str | None = None, resolucion: int | None = None) -> None:
        self.idioma = idioma or getattr(settings, "VETA_OCR_IDIOMA", "spa")
        self.resolucion = resolucion or int(getattr(settings, "VETA_OCR_RESOLUCION", 300))

    def disponible(self) -> bool:
        # El paquete se importa al usarlo: una imagen sin él (o sin el binario) solo deja el OCR apagado.
        return shutil.which("tesseract") is not None and importlib.util.find_spec("pytesseract") is not None

    def _leer(self, imagen: Image.Image) -> str:
        import pytesseract

        return str(pytesseract.image_to_string(imagen, lang=self.idioma))

    def paginas(self, contenido: bytes, numeros: Sequence[int]) -> dict[int, str]:
        textos: dict[int, str] = {}
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            for n in numeros:
                if not 1 <= n <= len(pdf.pages):
                    continue
                pagina = pdf.pages[n - 1]
                textos[n] = self._leer(pagina.to_image(resolution=self.resolucion).original)
                pagina.close()
        return textos

    def imagen(self, contenido: bytes) -> str:
        Image.MAX_IMAGE_PIXELS = MAX_PIXELES
        with Image.open(io.BytesIO(contenido)) as imagen:
            return self._leer(imagen.convert("RGB"))
