from collections.abc import Mapping

from django.apps import AppConfig


class IngestaConfig(AppConfig):
    name = "veta.ingesta"
    label = "ingesta"
    verbose_name = "ingesta"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from veta.plataforma.aplicacion.eventos import suscriptores

        from .adaptadores.conjuntos.banxico import CONJUNTO_REMESAS, ProcesadorBanxico
        from .adaptadores.conjuntos.derfe import CONJUNTO_LISTA_NOMINAL, ProcesadorListaNominal
        from .adaptadores.conjuntos.eic2025 import CONJUNTO_EIC2025, ProcesadorEic2025
        from .adaptadores.conjuntos.estado import (
            CONJUNTO_CENTROS,
            CONJUNTO_CLUES,
            CONJUNTO_EFIPEM,
            CONJUNTO_ENCIG,
            CONJUNTO_ENCIG_CORRUPCION,
            CONJUNTO_ENOE,
            CONJUNTO_ENVE,
            CONJUNTO_ENVIPE,
            CONJUNTO_INCIDENCIA,
            CONJUNTO_POBREZA,
            ProcesadorCentrosTrabajo,
            ProcesadorClues,
            ProcesadorEfipem,
            ProcesadorEncig,
            ProcesadorEncigCorrupcion,
            ProcesadorEnoe,
            ProcesadorEnve,
            ProcesadorEnvipe,
            ProcesadorIncidenciaEstatal,
            ProcesadorPobreza,
        )
        from .adaptadores.conjuntos.estatales import (
            CONJUNTO_IMSS,
            CONJUNTO_PIBE,
            ProcesadorImss,
            ProcesadorPibe,
        )
        from .adaptadores.conjuntos.ieez import (
            CONJUNTO_IEEZ_2021,
            CONJUNTO_IEEZ_2024,
            ProcesadorComputos2021,
            ProcesadorComputos2024,
        )
        from .adaptadores.conjuntos.iter2020 import CONJUNTO_ITER2020, ProcesadorIter2020
        from .adaptadores.conjuntos.mg2025 import CONJUNTO_MG2025, ProcesadorMarcoGeoestadistico
        from .adaptadores.conjuntos.mgs_ine import CONJUNTO_MGS_SECCION, ProcesadorSeccionesIne
        from .adaptadores.conjuntos.tabular import fabrica_tabular
        from .adaptadores.orm.consultas import LectorTerritorioPlataOrm
        from .adaptadores.orm.paquetes import LectorPaquetesOrm
        from .adaptadores.orm.repositorio_linaje import RepositorioLinajeOrm
        from .adaptadores.orm.repositorio_plata import RepositorioPlataOrm
        from .adaptadores.red.revisores import (
            RevisorApi,
            RevisorCatalogoAsistido,
            RevisorPaginaAdjuntos,
            RevisorPdf,
            RevisorUrlFija,
        )
        from .adaptadores.tareas import seguimiento
        from .adaptadores.tareas.procesamiento import al_cargar_version
        from .aplicacion import cargas_externas, consultas, linaje, paquetes
        from .aplicacion.procesar_version import procesadores
        from .aplicacion.revisar_conjuntos import revisores

        # Cada versión nueva de bronce se procesa a plata (ADR-015); el suscriptor es idempotente.
        suscriptores.registrar("fuente.version_cargada", "ingesta.procesar_version", al_cargar_version)
        # E6, sesión 3: la versión cierra lo que la esperaba (M-03, M-07) y un PDF de M-05 se extrae (R7).
        suscriptores.registrar("fuente.version_cargada", "ingesta.seguimiento", seguimiento.al_cargar_version)
        # Procesadores de los conjuntos de E1.
        procesadores.registrar(CONJUNTO_MG2025, ProcesadorMarcoGeoestadistico())
        procesadores.registrar(CONJUNTO_ITER2020, ProcesadorIter2020())
        procesadores.registrar(CONJUNTO_EIC2025, ProcesadorEic2025())
        # Procesadores de los conjuntos de E3.
        procesadores.registrar(CONJUNTO_MGS_SECCION, ProcesadorSeccionesIne())
        procesadores.registrar(CONJUNTO_IEEZ_2021, ProcesadorComputos2021())
        procesadores.registrar(CONJUNTO_IEEZ_2024, ProcesadorComputos2024())
        procesadores.registrar(CONJUNTO_LISTA_NOMINAL, ProcesadorListaNominal())
        # E7: las remesas (Banxico) se procesan aquí, pero el mapa serie → municipio vive en
        # territorial y llega por el registro de compartido; sin proveedor registrado el
        # procesador detiene la versión en voz alta. Ingesta nunca importa territorial.
        from veta.compartido.equivalencias import proveedor_equivalencias

        def _equivalencias_banxico() -> Mapping[str, str]:
            proveedor = proveedor_equivalencias()
            if proveedor is None:
                raise RuntimeError(
                    "sin proveedor de equivalencias: territorial debe registrar el mapa serie → municipio"
                )
            return proveedor()

        procesadores.registrar(CONJUNTO_REMESAS, ProcesadorBanxico(equivalencias=_equivalencias_banxico))
        # E8, sesión 3: fuentes solo estatales (peso de la minería y empleo formal).
        procesadores.registrar(CONJUNTO_PIBE, ProcesadorPibe())
        procesadores.registrar(CONJUNTO_IMSS, ProcesadorImss())
        # E13, sesión 4: fuentes estatales de «Mi estado» (finanzas, victimización de empresas, pobreza e
        # incidencia delictiva).
        procesadores.registrar(CONJUNTO_EFIPEM, ProcesadorEfipem())
        procesadores.registrar(CONJUNTO_ENVE, ProcesadorEnve())
        procesadores.registrar(CONJUNTO_POBREZA, ProcesadorPobreza())
        procesadores.registrar(CONJUNTO_INCIDENCIA, ProcesadorIncidenciaEstatal())
        # E13, sesión 4 (segunda tanda): extractos agregados de CLUES (salud) y de los centros de trabajo de
        # la SEP (educación); el original de cada uno nunca entra a VETA.
        procesadores.registrar(CONJUNTO_CLUES, ProcesadorClues())
        procesadores.registrar(CONJUNTO_CENTROS, ProcesadorCentrosTrabajo())
        # E13, sesión 5: encuestas por tabulados del INEGI, con precisión y cifra nacional.
        procesadores.registrar(CONJUNTO_ENCIG, ProcesadorEncig())
        procesadores.registrar(CONJUNTO_ENCIG_CORRUPCION, ProcesadorEncigCorrupcion())
        procesadores.registrar(CONJUNTO_ENVIPE, ProcesadorEnvipe())
        procesadores.registrar(CONJUNTO_ENOE, ProcesadorEnoe())
        # E6, sesión 3: los conjuntos sin procesador propio usan el genérico si su esquema lo pide.
        procesadores.registrar_fabrica(fabrica_tabular)
        # Consultas de plata para los demás módulos (patrón de ADR-039).
        consultas.configurar(LectorTerritorioPlataOrm())
        # Paquetes con reglas de otro módulo (el discurso): lectura segura y registro de su carga.
        paquetes.configurar(LectorPaquetesOrm())
        cargas_externas.configurar(RepositorioPlataOrm)
        # E6, sesión 3: servicio de linaje (operacion.linaje) para todos los módulos.
        linaje.configurar(RepositorioLinajeOrm())
        # Revisores de fuentes (E6): M-01 a M-05. M-06, M-07 y M-08 nunca se revisan solos.
        revisores_e6 = (
            RevisorUrlFija(),
            RevisorApi(),
            RevisorCatalogoAsistido(),
            RevisorPaginaAdjuntos(),
            RevisorPdf(),
        )
        for revisor in revisores_e6:
            revisores.registrar(revisor.mecanismo, revisor)
        # E10, sesión 3: el cliente HTTP común y el almacén de bronce para la recolección del discurso
        # (entorno), por la capa de aplicación (patrón de ADR-039).
        from pathlib import Path

        from django.conf import settings

        from .adaptadores.archivos.almacen import CopiasEnDisco, guardar_contenido
        from .adaptadores.orm.corridas import RegistroCorridasOrm
        from .adaptadores.red.revisores import cliente_general
        from .aplicacion import red

        red.configurar(
            cliente_general,
            lambda nombre, contenido: guardar_contenido(Path(settings.VETA_BRONCE_DIR), nombre, contenido),
            RegistroCorridasOrm(),
            CopiasEnDisco(lambda: Path(settings.VETA_BRONCE_DIR)),
        )
