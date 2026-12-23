from django.apps import AppConfig


class HallazgosConfig(AppConfig):
    name = "veta.hallazgos"
    label = "hallazgos"
    verbose_name = "hallazgos"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from veta.plataforma.aplicacion.eventos import suscriptores
        from veta.territorial.aplicacion.datos_citables import EVENTO_CITABLES

        from .adaptadores.tareas.automatica import al_importar_eventos
        from .adaptadores.tareas.motor import (
            al_actualizar_citables,
            al_actualizar_indicadores,
            al_actualizar_prioridad,
            al_cotejar_cifras,
            al_importar_discurso,
            al_terminar_lote,
        )

        # Cierra la cadena del paquete: los hallazgos entran solos a las campañas que lo piden (ADR-015).
        suscriptores.registrar(
            "gira.eventos_importados", "hallazgos.importar_a_campanas", al_importar_eventos
        )
        # E5: las reglas corren con los datos nuevos. Se registra después de territorial (orden de
        # INSTALLED_APPS), que refresca antes la vista de indicadores en el mismo despacho.
        suscriptores.registrar(
            "oro.indicadores_actualizados", "hallazgos.reglas_de_datos", al_actualizar_indicadores
        )
        suscriptores.registrar(
            "discurso.documentos_importados", "hallazgos.reglas_del_discurso", al_importar_discurso
        )
        # E10, sesión 2: un lote de captura terminado dentro de VETA corre las reglas del discurso.
        suscriptores.registrar("discurso.lote_terminado", "hallazgos.reglas_del_discurso", al_terminar_lote)
        # E8, sesión 3: el cotejo de cifras cambia estados que lee la regla `inconsistencia`.
        suscriptores.registrar(
            "discurso.cifras_cotejadas", "hallazgos.reglas_del_discurso", al_cotejar_cifras
        )
        # E8, sesión 4: una encuesta capturada en VETA corre las reglas del discurso (candidato contra
        # partido).
        suscriptores.registrar(
            "discurso.encuestas_actualizadas", "hallazgos.reglas_del_discurso", al_cotejar_cifras
        )
        # E8, sesión 5: una inconsistencia marcada en el panel de entorno llega como evento (ADR-015).
        from .adaptadores.orm.repositorio_marcas import RepositorioMarcasOrm
        from .aplicacion import marcas

        marcas.configurar(RepositorioMarcasOrm())
        # E9, sesión 3: bandeja de posibles contrastes; el asistente de IA queda apagado (None).
        from .adaptadores.orm.repositorio_contrastes import RepositorioContrastesOrm
        from .aplicacion import contrastes

        contrastes.configurar(RepositorioContrastesOrm())
        from .adaptadores.tareas.marcas import al_marcar_inconsistencia

        suscriptores.registrar(
            "discurso.inconsistencia_marcada", "hallazgos.inconsistencia_marcada", al_marcar_inconsistencia
        )
        # E11, sesión 3: la prioridad recalculada corre las reglas de gira (prioritarios sin atención y
        # coincidencias de demanda; decisión 7).
        suscriptores.registrar(
            "territorial.prioridad_actualizada", "hallazgos.reglas_de_gira", al_actualizar_prioridad
        )
        # E5, sesión 2: un dato citable revisado o retirado da o quita su cifra titular.
        suscriptores.registrar(EVENTO_CITABLES, "hallazgos.cifras_titulares", al_actualizar_citables)
        # E6, sesión 3: linaje de los hallazgos y retiro de fuentes removibles (RT-16).
        from veta.ingesta.aplicacion.linaje import EVENTO_LINAJE_SOLICITADO
        from veta.ingesta.aplicacion.retiro import EVENTO_FUENTE_RETIRADA, contadores

        from .adaptadores.tareas import linaje_y_retiro

        suscriptores.registrar(EVENTO_LINAJE_SOLICITADO, "hallazgos.linaje", linaje_y_retiro.llenar_linaje)
        suscriptores.registrar(EVENTO_FUENTE_RETIRADA, "hallazgos.retirar", linaje_y_retiro.al_retirar_fuente)
        contadores.registrar("hallazgos", linaje_y_retiro.contar_por_version)
