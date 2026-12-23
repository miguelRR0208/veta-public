from django.apps import AppConfig


class TerritorialConfig(AppConfig):
    name = "veta.territorial"
    label = "territorial"
    verbose_name = "territorial"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from veta.ingesta.aplicacion.linaje import EVENTO_LINAJE_SOLICITADO
        from veta.ingesta.aplicacion.retiro import EVENTO_FUENTE_RETIRADA, contadores
        from veta.plataforma.aplicacion.eventos import suscriptores

        from .adaptadores.tareas import linaje_y_retiro
        from .adaptadores.tareas.consolidacion import al_validar_plata
        from .adaptadores.tareas.lectura import (
            al_actualizar_electoral,
            al_actualizar_indicadores,
            al_actualizar_marco,
            al_actualizar_territorio,
        )
        from .adaptadores.tareas.recalculo import (
            al_actualizar_cobertura,
            al_actualizar_lista_nominal,
            al_cambiar_configuracion,
        )

        # Oro se consolida cuando la plata de un conjunto queda validada (Marco, ITER, EIC).
        suscriptores.registrar(
            "plata.conjunto_validado", "territorial.consolidar_territorio", al_validar_plata
        )
        # Las vistas de lectura se refrescan cuando cambia oro (ADR-014).
        suscriptores.registrar(
            "oro.indicadores_actualizados", "territorial.refrescar_lectura", al_actualizar_indicadores
        )
        suscriptores.registrar(
            "oro.territorio_actualizado", "territorial.refrescar_lectura", al_actualizar_territorio
        )
        # E3: resultados por territorio y geometría de secciones y distritos.
        suscriptores.registrar(
            "oro.electoral_actualizado", "territorial.resultados_lectura", al_actualizar_electoral
        )
        suscriptores.registrar(
            "oro.marco_electoral_actualizado", "territorial.geometria_electoral", al_actualizar_marco
        )
        # E4: recálculo por campaña de segmentos, prioridad y escenarios (los datos públicos recalculan en
        # los suscriptores de arriba, después de refrescar su lectura).
        suscriptores.registrar(
            "campana.configuracion_cambiada", "territorial.recalcular_campana", al_cambiar_configuracion
        )
        suscriptores.registrar(
            "gira.cobertura_actualizada", "territorial.recalcular_campana", al_actualizar_cobertura
        )
        suscriptores.registrar(
            "oro.lista_nominal_actualizada", "territorial.recalcular_campana", al_actualizar_lista_nominal
        )
        # E6, sesión 3: linaje de lo calculado (datos citables) y retiro de fuentes removibles (RT-16).
        suscriptores.registrar(EVENTO_LINAJE_SOLICITADO, "territorial.linaje", linaje_y_retiro.llenar_linaje)
        suscriptores.registrar(
            EVENTO_FUENTE_RETIRADA, "territorial.retirar", linaje_y_retiro.al_retirar_fuente
        )
        contadores.registrar("territorial", linaje_y_retiro.contar_por_version)
        from .aplicacion import versiones

        versiones.configurar(linaje_y_retiro.LectorVersionesOrm())

        # E10, sesión 2: los nombres de los municipios para la captura del discurso (entorno).
        from .adaptadores.orm.consultas_electorales import LectorElectoralOrm
        from .aplicacion import municipios

        municipios.configurar(LectorElectoralOrm())

        # E8, sesión 2: los valores oficiales para el verificador de cifras (entorno).
        from .adaptadores.orm.valores_oficiales import LectorValoresOficialesOrm
        from .aplicacion import valores_oficiales

        valores_oficiales.configurar(LectorValoresOficialesOrm())

        # E7, arreglo hexagonal: las remesas se procesan en ingesta, pero el mapa serie → municipio
        # vive en oro.equivalencia_clave, que es de territorial. Territorial solo registra aquí el
        # proveedor perezoso del mapa (nada se lee de la base al arrancar); ingesta registra el
        # procesador en su propio ready() y lo resuelve desde compartido al procesar. Ningún módulo
        # importa adaptadores del otro (contrato de módulos, regla 2).
        from veta.compartido.equivalencias import registrar_proveedor_equivalencias

        from .adaptadores.orm.territorio import EquivalenciaClave

        def _equivalencias_banxico() -> dict[str, str]:
            return dict(
                EquivalenciaClave.objects.filter(sistema="banxico").values_list(
                    "clave_externa", "territorio__cvegeo"
                )
            )

        registrar_proveedor_equivalencias(_equivalencias_banxico)
