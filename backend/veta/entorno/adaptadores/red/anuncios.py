"""IC-12 sin conectar (ADR-028): en la fase 1 la Biblioteca de Anuncios de Meta se captura a mano."""

from datetime import date

from veta.entorno.puertos.anuncios import AnuncioEncontrado, FuenteNoConectada


class AnunciosNoConectados:
    def buscar(
        self, actor_id: str, terminos: tuple[str, ...], desde: date, hasta: date
    ) -> list[AnuncioEncontrado]:
        raise FuenteNoConectada(
            "La Biblioteca de Anuncios de Meta no está conectada: en la fase 1 se captura a mano (ADR-028)"
        )
