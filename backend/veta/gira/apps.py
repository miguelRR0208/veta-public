from django.apps import AppConfig


class GiraConfig(AppConfig):
    name = "veta.gira"
    label = "gira"
    verbose_name = "gira"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from veta.plataforma.aplicacion.eventos import suscriptores

        from .adaptadores.orm.consultas import LectorConsultasGiraOrm
        from .adaptadores.orm.lector import LectorGiraOrm
        from .adaptadores.tareas.cobertura import al_actuar_un_usuario, al_cambiar_configuracion
        from .adaptadores.tareas.cobertura import al_importar_eventos as cobertura_al_importar
        from .adaptadores.tareas.importacion import al_importar_documentos
        from .adaptadores.tareas.lectura import al_importar_eventos, al_registrar_visita
        from .aplicacion import consultas, lectura
        from .aplicacion.registrar_visita import EVENTO as VISITA_REGISTRADA

        # Los eventos se importan cuando entorno ya dejó los documentos en oro (cadena de ADR-015).
        suscriptores.registrar(
            "discurso.documentos_importados", "gira.importar_eventos", al_importar_documentos
        )
        # La lectura de visitas se refresca al terminar de importar los eventos (ADR-014).
        suscriptores.registrar("gira.eventos_importados", "gira.refrescar_lectura", al_importar_eventos)
        # Cobertura por campaña (ADR-030): con eventos nuevos y con cada versión de la configuración.
        suscriptores.registrar("gira.eventos_importados", "gira.cobertura", cobertura_al_importar)
        suscriptores.registrar("campana.configuracion_cambiada", "gira.cobertura", al_cambiar_configuracion)
        # E11: una visita registrada en VETA refresca la lectura (primero) y rehace la cobertura; también la
        # rehacen la captura del discurso (cada afirmación aprobada y cada lote terminado).
        suscriptores.registrar(VISITA_REGISTRADA, "gira.refrescar_lectura", al_registrar_visita)
        for evento in (VISITA_REGISTRADA, "discurso.afirmacion_aprobada", "discurso.lote_terminado"):
            suscriptores.registrar(evento, "gira.cobertura", al_actuar_un_usuario)
        # Lo que hallazgos y la API leen de gira (patrón de ADR-039).
        lectura.configurar(LectorGiraOrm())
        consultas.configurar(LectorConsultasGiraOrm())
