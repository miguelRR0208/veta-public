from django.apps import AppConfig


class PlataformaConfig(AppConfig):
    name = "veta.plataforma"
    label = "plataforma"
    verbose_name = "plataforma"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from django.db import transaction

        from .adaptadores.orm import destinos as destinos_orm
        from .adaptadores.orm.actores_repo import RepositorioActoresOrm
        from .adaptadores.orm.alianzas import integrantes_vigentes
        from .adaptadores.orm.configuracion import RepositorioParametrosOrm
        from .adaptadores.orm.operacion_repos import AvisosRepo, BitacoraRepo, OutboxRepo, TareasRepo
        from .adaptadores.orm.repositorio_uso_ia import UsosIAOrm
        from .adaptadores.orm.seguridad import contexto_seguridad
        from .adaptadores.web import accesos
        from .aplicacion import (
            alianzas,
            catalogo_actores,
            configuracion,
            destinos,
            operacion,
            seguridad,
            tareas,
            uso_ia,
        )

        accesos.conectar()
        # RT-12: los módulos registran cada uso de IA por la capa de aplicación.
        uso_ia.configurar(UsosIAOrm())
        # Comandos y tareas de otros módulos abren el contexto de una campaña por la capa de aplicación.
        seguridad.configurar(contexto_seguridad)
        # A qué campañas entran solos los hallazgos de un paquete.
        destinos.configurar(
            destinos_orm.campanas_que_reciben_hallazgos,
            destinos_orm.campanas_activas_de,
            destinos_orm.usuarios_activos,
        )
        # Catálogo de actores para los demás módulos (sembrar un paquete y consultar quién existe).
        catalogo_actores.configurar(RepositorioActoresOrm, BitacoraRepo, transaction.atomic)
        # Punto de composición: los demás módulos usan bitácora, eventos y avisos por la capa de aplicación.
        operacion.configurar(outbox=OutboxRepo(), bitacora=BitacoraRepo(), avisos=AvisosRepo())
        tareas.configurar(TareasRepo())
        # Parámetros de cálculo por campaña (E4): territorial y gira los leen por la capa de aplicación.
        configuracion.configurar(RepositorioParametrosOrm())
        alianzas.configurar(integrantes_vigentes)
