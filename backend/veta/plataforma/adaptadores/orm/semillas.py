"""Carga idempotente de catálogos cerrados desde backend/catalogos/dominios.csv.

Cada fila es (catalogo, clave, nombre, orden). Correrla dos veces no cambia nada. Un valor que ya no está en
el CSV no se borra (podría estar en uso): se marca como inactivo.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction

from .base import Catalogo
from .catalogos import (
    DomAccionBitacora,
    DomAccionValidacion,
    DomAgregacionCifra,
    DomAlcanceValidacion,
    DomAmbitoLocalidad,
    DomAutoria,
    DomCargo,
    DomCobertura,
    DomCoincidenciaMedio,
    DomConcrecion,
    DomConfianza,
    DomConfianzaHablante,
    DomDecisionIA,
    DomEstadoArchivo,
    DomEstadoAviso,
    DomEstadoCampana,
    DomEstadoCarga,
    DomEstadoCifra,
    DomEstadoCuarentena,
    DomEstadoDescarga,
    DomEstadoDocumentoLote,
    DomEstadoFuente,
    DomEstadoLecturaManual,
    DomEstadoLote,
    DomEstadoMarcaRevision,
    DomEstadoRevision,
    DomEstadoSolicitud,
    DomEstadoTablaPdf,
    DomEstadoTexto,
    DomEstadoValorPropuesto,
    DomEstadoVerificacion,
    DomEstadoVersion,
    DomEstadoVideo,
    DomEtapaCampana,
    DomFormaAfirmacion,
    DomFormatoArchivo,
    DomFormatoDocumento,
    DomFormulaSenal,
    DomGrupoMetrica,
    DomMecanismo,
    DomMecanismoDiscurso,
    DomMetodoEncuesta,
    DomMetodoMedio,
    DomMetricaEncuesta,
    DomMotivoDescarteVideo,
    DomMotivoLecturaManual,
    DomMotivoMarcaRevision,
    DomMotivoNoComparable,
    DomNivelFuente,
    DomNivelTerritorial,
    DomOrigenEstadoCifra,
    DomOrigenRegistro,
    DomOrigenTexto,
    DomOrigenValor,
    DomPlataformaAnuncio,
    DomPrioridad,
    DomProcedenciaArchivo,
    DomRegistradaAnte,
    DomReglaValidacion,
    DomRelacionTrayectoria,
    DomRelevancia,
    DomResultadoRevision,
    DomResultadoTarea,
    DomRitmo,
    DomRolActor,
    DomRolUsuario,
    DomSegmento,
    DomSentidoIndicador,
    DomSentidoVoto,
    DomTipoActor,
    DomTipoAfirmacion,
    DomTipoAviso,
    DomTipoBlanco,
    DomTipoBusqueda,
    DomTipoCasilla,
    DomTipoDocumento,
    DomTipoEvento,
    DomTipoEvidencia,
    DomTipoHallazgo,
    DomTipoLote,
    DomTipoMarca,
    DomTipoMarcaRevision,
    DomTipoOpcionBoleta,
    DomTipoPieza,
    DomTipoSenal,
    DomTipoTrayectoria,
    DomTipoVideo,
    DomTipoVinculo,
    DomUnidadIndicador,
)

CATALOGOS: dict[str, type[Catalogo]] = {
    # E0: plataforma
    "dom_cargo": DomCargo,
    "dom_rol_usuario": DomRolUsuario,
    "dom_rol_actor": DomRolActor,
    "dom_etapa_campana": DomEtapaCampana,
    "dom_estado_campana": DomEstadoCampana,
    "dom_accion_bitacora": DomAccionBitacora,
    "dom_tipo_aviso": DomTipoAviso,
    "dom_estado_aviso": DomEstadoAviso,
    "dom_resultado_tarea": DomResultadoTarea,
    "dom_decision_ia": DomDecisionIA,
    # E1: ingesta
    "dom_mecanismo": DomMecanismo,
    "dom_ritmo": DomRitmo,
    "dom_estado_version": DomEstadoVersion,
    "dom_regla_validacion": DomReglaValidacion,
    "dom_accion_validacion": DomAccionValidacion,
    "dom_alcance_validacion": DomAlcanceValidacion,
    "dom_formato_archivo": DomFormatoArchivo,
    "dom_nivel_fuente": DomNivelFuente,
    "dom_estado_carga": DomEstadoCarga,
    "dom_estado_cuarentena": DomEstadoCuarentena,
    "dom_tipo_marca": DomTipoMarca,
    # E1: territorial
    "dom_confianza": DomConfianza,
    "dom_nivel_territorial": DomNivelTerritorial,
    "dom_sentido_indicador": DomSentidoIndicador,
    "dom_origen_valor": DomOrigenValor,
    "dom_unidad_indicador": DomUnidadIndicador,
    "dom_ambito_localidad": DomAmbitoLocalidad,
    # E2: discurso
    "dom_estado_verificacion": DomEstadoVerificacion,
    "dom_tipo_afirmacion": DomTipoAfirmacion,
    "dom_concrecion": DomConcrecion,
    "dom_forma_afirmacion": DomFormaAfirmacion,
    "dom_confianza_hablante": DomConfianzaHablante,
    "dom_tipo_actor": DomTipoActor,
    "dom_tipo_documento": DomTipoDocumento,
    "dom_formato_documento": DomFormatoDocumento,
    "dom_estado_cifra": DomEstadoCifra,
    "dom_metodo_encuesta": DomMetodoEncuesta,
    "dom_metrica_encuesta": DomMetricaEncuesta,
    "dom_tipo_evento": DomTipoEvento,
    "dom_tipo_trayectoria": DomTipoTrayectoria,
    "dom_tipo_hallazgo": DomTipoHallazgo,
    "dom_estado_revision": DomEstadoRevision,
    "dom_registrada_ante": DomRegistradaAnte,
    "dom_autoria": DomAutoria,
    "dom_sentido_voto": DomSentidoVoto,
    "dom_tipo_evidencia": DomTipoEvidencia,
    "dom_tipo_blanco": DomTipoBlanco,
    "dom_metodo_medio": DomMetodoMedio,
    "dom_origen_registro": DomOrigenRegistro,
    "dom_tipo_vinculo": DomTipoVinculo,
    "dom_tipo_opcion_boleta": DomTipoOpcionBoleta,
    "dom_tipo_casilla": DomTipoCasilla,
    # E4: territorial y gira
    "dom_segmento": DomSegmento,
    "dom_cobertura": DomCobertura,
    # E6: revisión automática de fuentes
    "dom_estado_fuente": DomEstadoFuente,
    "dom_resultado_revision": DomResultadoRevision,
    # E6, sesión 3: mecanismos asistidos
    "dom_estado_descarga": DomEstadoDescarga,
    "dom_estado_solicitud": DomEstadoSolicitud,
    "dom_estado_tabla_pdf": DomEstadoTablaPdf,
    # E10: recolección y captura del discurso
    "dom_mecanismo_discurso": DomMecanismoDiscurso,
    "dom_estado_texto": DomEstadoTexto,
    "dom_origen_texto": DomOrigenTexto,
    "dom_tipo_pieza": DomTipoPieza,
    "dom_relevancia": DomRelevancia,
    "dom_tipo_lote": DomTipoLote,
    "dom_estado_lote": DomEstadoLote,
    "dom_estado_lectura_manual": DomEstadoLecturaManual,
    "dom_estado_video": DomEstadoVideo,
    "dom_tipo_video": DomTipoVideo,
    "dom_tipo_busqueda": DomTipoBusqueda,
    "dom_tipo_senal": DomTipoSenal,
    "dom_formula_senal": DomFormulaSenal,
    "dom_prioridad": DomPrioridad,
    "dom_estado_documento_lote": DomEstadoDocumentoLote,
    "dom_estado_valor_propuesto": DomEstadoValorPropuesto,
    "dom_motivo_lectura_manual": DomMotivoLecturaManual,
    "dom_motivo_descarte_video": DomMotivoDescarteVideo,
    "dom_procedencia_archivo": DomProcedenciaArchivo,
    "dom_estado_archivo": DomEstadoArchivo,
    # E8
    "dom_agregacion_cifra": DomAgregacionCifra,
    "dom_coincidencia_medio": DomCoincidenciaMedio,
    "dom_grupo_metrica": DomGrupoMetrica,
    "dom_motivo_no_comparable": DomMotivoNoComparable,
    "dom_origen_estado_cifra": DomOrigenEstadoCifra,
    "dom_relacion_trayectoria": DomRelacionTrayectoria,
    # E9
    "dom_tipo_marca_revision": DomTipoMarcaRevision,
    "dom_motivo_marca_revision": DomMotivoMarcaRevision,
    "dom_estado_marca_revision": DomEstadoMarcaRevision,
    "dom_plataforma_anuncio": DomPlataformaAnuncio,
}

RUTA_DOMINIOS = Path(settings.BASE_DIR) / "catalogos" / "dominios.csv"


@dataclass(frozen=True)
class ResultadoCarga:
    creados: int
    actualizados: int
    desactivados: int


def cargar_dominios(ruta: Path = RUTA_DOMINIOS) -> ResultadoCarga:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        filas = list(csv.DictReader(archivo))

    desconocidos = {f["catalogo"] for f in filas} - set(CATALOGOS)
    if desconocidos:
        raise ValueError(f"Catálogos sin modelo en semillas.CATALOGOS: {sorted(desconocidos)}")

    creados = actualizados = desactivados = 0
    with transaction.atomic():
        for nombre, modelo in CATALOGOS.items():
            propias = [f for f in filas if f["catalogo"] == nombre]
            claves = {f["clave"] for f in propias}
            if len(claves) != len(propias):
                raise ValueError(f"Claves repetidas en {nombre}")
            for fila in propias:
                valores = {"nombre": fila["nombre"], "orden": int(fila["orden"]), "activo": True}
                objeto, creado = modelo._default_manager.get_or_create(clave=fila["clave"], defaults=valores)
                if creado:
                    creados += 1
                elif any(getattr(objeto, k) != v for k, v in valores.items()):
                    modelo._default_manager.filter(pk=objeto.pk).update(**valores)
                    actualizados += 1
            desactivados += (
                modelo._default_manager.exclude(clave__in=claves).filter(activo=True).update(activo=False)
            )
    return ResultadoCarga(creados, actualizados, desactivados)
