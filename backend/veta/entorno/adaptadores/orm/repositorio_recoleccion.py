"""Repositorio ORM de las semillas de la recolección (E10)."""

from django.db.models import Q

from veta.entorno.dominio.semillas import SemillaBusqueda, SemillaMedio, SemillaSector, SemillaTema

from .discurso import Medio, TemaDiscurso
from .recoleccion import BusquedaDiscurso


class RepositorioSemillasOrm:
    def asegurar_busqueda(self, semilla: SemillaBusqueda, actor_id: int | None, activa: bool) -> bool:
        tema = TemaDiscurso.objects.filter(clave=semilla.tema).first() if semilla.tema else None
        if semilla.tema and tema is None:
            return False  # el tema aún no está en el catálogo
        _, creada = BusquedaDiscurso.objects.get_or_create(
            mecanismo_id=semilla.mecanismo,
            sitio=semilla.sitio,
            consulta=semilla.consulta,
            defaults={
                "tipo_id": semilla.tipo,
                "actor_id": actor_id,
                "activa": activa,
                "cvegeo": semilla.cvegeo,
                "tema": tema,
            },
        )
        return creada

    def asegurar_medio(self, semilla: SemillaMedio, propio_de_id: int | None) -> bool:
        mismo = Q(clave=semilla.clave)
        if semilla.dominio:
            mismo |= Q(dominio=semilla.dominio)
        if Medio.objects.filter(mismo).exists():
            return False
        Medio.objects.create(
            clave=semilla.clave,
            nombre=semilla.nombre,
            dominio=semilla.dominio or None,
            metodo_id=semilla.metodo,
            lectura_automatica=semilla.lectura_automatica,
            es_propio=semilla.es_propio,
            propio_de_id=propio_de_id,
            version=None,
            primera_version=None,
            vigente=True,
        )
        return True

    def asegurar_sector(self, semilla: SemillaSector) -> bool:
        from .conversacion import Sector

        _, creado = Sector.objects.get_or_create(
            clave=semilla.clave,
            defaults={"nombre": semilla.nombre, "descripcion": semilla.descripcion, "vigente": True},
        )
        return creado

    def asegurar_tema(self, semilla: SemillaTema) -> bool:
        _, creado = TemaDiscurso.objects.get_or_create(
            clave=semilla.clave,
            defaults={
                "descripcion": semilla.descripcion,
                "ambito": semilla.ambito or None,
                "version": None,
                "primera_version": None,
                "vigente": True,
            },
        )
        return creado
