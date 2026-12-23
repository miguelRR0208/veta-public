"""Anuncios capturados a mano con el ORM (implementa `RepositorioAnuncios`; E9, sesión 2)."""

from django.apps import apps
from django.db import transaction

from veta.entorno.dominio.captura_anuncios import CatalogosAnuncio, EntradaAnuncio

from .conversacion import AnuncioPlataforma, AnuncioPolitico
from .discurso import TemaDiscurso


class RepositorioAnunciosOrm:
    def catalogos(self) -> CatalogosAnuncio:
        actores = apps.get_model("plataforma", "Actor").objects.filter(activo=True)
        plataformas = apps.get_model("plataforma", "DomPlataformaAnuncio").objects.filter(activo=True)
        return CatalogosAnuncio(
            actores=frozenset(actores.values_list("clave", flat=True)),
            temas=frozenset(TemaDiscurso.objects.filter(vigente=True).values_list("clave", flat=True)),
            plataformas=frozenset(plataformas.values_list("clave", flat=True)),
        )

    def guardar(self, e: EntradaAnuncio, version_id: int, usuario_id: int | None) -> tuple[int, bool]:
        actor = apps.get_model("plataforma", "Actor").objects.get(clave=e.actor)
        tema = TemaDiscurso.objects.get(clave=e.tema) if e.tema else None
        with transaction.atomic():
            anuncio, creado = AnuncioPolitico.objects.update_or_create(
                anuncio_id=e.anuncio_id,
                defaults={
                    "actor": actor,
                    "anunciante": e.anunciante,
                    "pagado_por": e.pagado_por,
                    "fecha_inicio": e.fecha_inicio,
                    "fecha_fin": e.fecha_fin,
                    "gasto_minimo": e.gasto_minimo,
                    "gasto_maximo": e.gasto_maximo,
                    "moneda": e.moneda,
                    "tema": tema,
                    "resumen": e.resumen,
                    "url_biblioteca": e.url_biblioteca,
                    "capturado_en": e.capturado_en,
                    "version_id": version_id,
                    "capturado_por": usuario_id,
                    "vigente": True,
                    "notas": e.notas,
                },
            )
            AnuncioPlataforma.objects.filter(anuncio=anuncio).delete()
            AnuncioPlataforma.objects.bulk_create(
                AnuncioPlataforma(anuncio=anuncio, plataforma_id=p, creado_por=usuario_id)
                for p in e.plataformas
            )
        return int(anuncio.pk), creado

    def retirar(self, anuncio_id: str) -> int | None:
        anuncio = AnuncioPolitico.objects.filter(anuncio_id=anuncio_id).first()
        if anuncio is None:
            return None
        AnuncioPolitico.objects.filter(pk=anuncio.pk).update(vigente=False)
        return int(anuncio.pk)
