"""IC-09: Google News y la API de WordPress por el cliente HTTP común de E6 (sesión 3 de E10).

Toda petición pasa por `ingesta.aplicacion.red.cliente_web()`: certificados verificados, dominios bloqueados
(se detiene antes de abrir la conexión), espera entre peticiones al mismo sitio y `Crawl-delay`; `robots.txt`
solo deja una nota y se guarda en el documento. VETA siempre se identifica con su agente: no se finge un
navegador (el prototipo lo hacía para resolver los enlaces de Google News; si Google deja de responder sin
ese agente, la nota queda `sin_url` y va a la cola de lectura manual). Nunca se evade un bloqueo.
"""

from datetime import date

import trafilatura

from veta.entorno.dominio import prensa as reglas
from veta.entorno.dominio.prensa import Descarga, PiezaEncontrada, PrensaBloqueada
from veta.ingesta.aplicacion.red import ClienteWeb, ErrorRed


class FuentePrensaWeb:
    def __init__(self, cliente: ClienteWeb) -> None:
        self.cliente = cliente

    def _cuerpo(self, url: str) -> bytes:
        respuesta = self.cliente.obtener(url)
        if respuesta.codigo != 200:
            raise ErrorRed(f"{respuesta.url}: respondió {respuesta.codigo}", respuesta.codigo)
        return respuesta.cuerpo or b""

    def buscar_google_news(self, consulta: str, desde: date, hasta: date) -> list[PiezaEncontrada]:
        return reglas.leer_rss_gn(self._cuerpo(reglas.url_busqueda_gn(consulta, desde, hasta)))

    def resolver_google_news(self, enlace: str) -> str:
        articulo = reglas.id_articulo_gn(enlace)
        if not articulo:
            return ""
        pagina = self.cliente.obtener(reglas.GN_ARTICULO.format(art=articulo))
        if pagina.codigo != 200:
            return ""
        datos = reglas.peticion_resolver_gn((pagina.cuerpo or b"").decode("utf-8", "replace"), articulo)
        if datos is None:
            return ""
        respuesta = self.cliente.enviar(
            reglas.GN_BATCH, datos, encabezados={"Content-Type": reglas.GN_CONTENIDO_BATCH}
        )
        if respuesta.codigo != 200:
            return ""
        return reglas.leer_resolucion_gn(respuesta.cuerpo or b"")

    def buscar_wordpress(
        self, sitio: str, medio: str, termino: str, desde: date, hasta: date
    ) -> list[PiezaEncontrada]:
        piezas: list[PiezaEncontrada] = []
        pagina, total = 1, 1
        while pagina <= total:
            respuesta = self.cliente.obtener(reglas.url_busqueda_wp(sitio, termino, desde, hasta, pagina))
            cuerpo = respuesta.cuerpo or b""
            if reglas.es_bloqueo(respuesta.codigo, cuerpo):
                raise PrensaBloqueada(f"{sitio}: HTTP {respuesta.codigo}")
            if respuesta.codigo != 200:
                raise ErrorRed(f"{respuesta.url}: respondió {respuesta.codigo}", respuesta.codigo)
            total = reglas.total_paginas_wp(respuesta.encabezado("x-wp-totalpages"))
            piezas.extend(reglas.leer_wp(cuerpo, medio))
            pagina += 1
        return piezas

    def descargar(self, url: str) -> Descarga:
        permitido = self.cliente.permitido_por_robots(url)
        respuesta = self.cliente.obtener(url)
        return Descarga(respuesta.codigo, respuesta.url, respuesta.cuerpo or b"", permitido)

    def extraer(self, html: bytes | str, url: str) -> str:
        texto = trafilatura.extract(
            html,
            url=url or None,
            favor_precision=True,
            include_comments=False,
            include_tables=True,
            deduplicate=True,
        )
        return texto or ""
