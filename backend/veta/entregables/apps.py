from django.apps import AppConfig


class EntregablesConfig(AppConfig):
    name = "veta.entregables"
    label = "entregables"
    verbose_name = "entregables"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from veta.ingesta.aplicacion.retiro import EVENTO_FUENTE_RETIRADA, contadores
        from veta.plataforma.aplicacion.eventos import suscriptores

        from .adaptadores.tareas import retiro

        # E6, sesión 3: una exportación con datos de una fuente retirada se borra (RT-16).
        suscriptores.registrar(EVENTO_FUENTE_RETIRADA, "entregables.retirar", retiro.al_retirar_fuente)
        contadores.registrar("entregables", retiro.contar_por_version)
