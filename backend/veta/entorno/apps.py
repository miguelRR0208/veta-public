from django.apps import AppConfig


class EntornoConfig(AppConfig):
    name = "veta.entorno"
    label = "entorno"
    verbose_name = "entorno"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from veta.plataforma.aplicacion.eventos import suscriptores

        from .adaptadores.orm.lector import LectorEntornoOrm
        from .adaptadores.orm.repositorio_captura import LectorDemandaOrm
        from .adaptadores.tareas.importacion import al_cargar_version
        from .adaptadores.tareas.lectura import al_importar_documentos
        from .adaptadores.tareas.verificacion import al_cambiar_datos
        from .aplicacion import demanda, evidencia

        # El paquete de discurso se importa solo cuando llega (ADR-026); el suscriptor es idempotente.
        suscriptores.registrar("fuente.version_cargada", "entorno.importar_discurso", al_cargar_version)
        # La lectura por municipio se refresca al terminar de importar (ADR-014).
        suscriptores.registrar(
            "discurso.documentos_importados", "entorno.refrescar_lectura", al_importar_documentos
        )
        # E10, sesión 2: lo capturado en VETA también refresca la lectura (la ficha lo ve sin esperar).
        suscriptores.registrar(
            "discurso.afirmacion_aprobada", "entorno.refrescar_lectura", al_importar_documentos
        )
        suscriptores.registrar(
            "discurso.demanda_registrada", "entorno.refrescar_lectura", al_importar_documentos
        )
        # E8, sesión 4: una encuesta capturada, corregida, retirada o anotada en VETA refresca la serie.
        suscriptores.registrar(
            "discurso.encuestas_actualizadas", "entorno.refrescar_lectura", al_importar_documentos
        )
        # E9, sesión 2: una propuesta consolidada o retirada en VETA refresca la lectura.
        suscriptores.registrar(
            "discurso.propuesta_consolidada", "entorno.refrescar_lectura", al_importar_documentos
        )
        # E8, sesión 2: las cifras citadas se cotejan contra lo oficial al llegar un paquete y al cambiar oro.
        suscriptores.registrar("discurso.documentos_importados", "entorno.cotejar_cifras", al_cambiar_datos)
        suscriptores.registrar("oro.indicadores_actualizados", "entorno.cotejar_cifras", al_cambiar_datos)
        # Lo que hallazgos y la API leen de entorno (patrón de ADR-039).
        evidencia.configurar(LectorEntornoOrm())
        # E8, sesión 3: candidato contra partido para el motor de hallazgos.
        from .adaptadores.orm.lector_verificacion import LectorVerificacionOrm
        from .aplicacion import consultas_verificacion

        consultas_verificacion.configurar(LectorVerificacionOrm())
        demanda.configurar(LectorDemandaOrm())
        # E9, sesión 2: conversación del Módulo 3 (menciones, narrativas, alertas, temas, rivales).
        from .adaptadores.orm.lector_conversacion import LectorConversacionOrm
        from .aplicacion import conversacion

        conversacion.configurar(LectorConversacionOrm())
