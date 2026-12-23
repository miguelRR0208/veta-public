"""Catálogos cerrados (ADR-037): una tabla por dominio en `oro`, dueño plataforma.

E0: los que usa plataforma. E1: los de ingesta (bronce y plata) y los de territorial (indicadores).
E3: los electorales (tipo de opción de la boleta y tipo de casilla).
Los demás dominios se agregan en la etapa que los necesita.
"""

from .base import Catalogo


class DomCargo(Catalogo):
    """D-22: cargo en elección."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_cargo'
        verbose_name = "cargo (D-22)"
        verbose_name_plural = "cargos (D-22)"


class DomRolUsuario(Catalogo):
    """D-27, parte usuario: operador, analista, administrador."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_rol_usuario'
        verbose_name = "rol de usuario (D-27)"
        verbose_name_plural = "roles de usuario (D-27)"


class DomRolActor(Catalogo):
    """D-27, parte actor: candidato, rival, referente (se usa desde E2 en campana_actor)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_rol_actor'
        verbose_name = "rol de actor (D-27)"
        verbose_name_plural = "roles de actor (D-27)"


class DomEtapaCampana(Catalogo):
    """Etapa de la campaña: precampaña, campaña (diccionario, campana.campana)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_etapa_campana'
        verbose_name = "etapa de campaña"
        verbose_name_plural = "etapas de campaña"


class DomEstadoCampana(Catalogo):
    """Estado de la campaña: activa, cerrada, borrada (diccionario, campana.campana)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_campana'
        verbose_name = "estado de campaña"
        verbose_name_plural = "estados de campaña"


class DomAccionBitacora(Catalogo):
    """Acción de la bitácora (diccionario, operacion.bitacora)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_accion_bitacora'
        verbose_name = "acción de bitácora"
        verbose_name_plural = "acciones de bitácora"


class DomTipoAviso(Catalogo):
    """Tipo de aviso al operador (IC-18; diccionario, operacion.aviso)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_aviso'
        verbose_name = "tipo de aviso"
        verbose_name_plural = "tipos de aviso"


class DomEstadoAviso(Catalogo):
    """Estado de un aviso: nuevo, visto, resuelto."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_aviso'
        verbose_name = "estado de aviso"
        verbose_name_plural = "estados de aviso"


class DomResultadoTarea(Catalogo):
    """Resultado de una tarea programada: ok, fallo, parcial."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_resultado_tarea'
        verbose_name = "resultado de tarea"
        verbose_name_plural = "resultados de tarea"


class DomDecisionIA(Catalogo):
    """Decisión humana sobre un uso de IA (RT-12): aceptado, corregido, rechazado."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_decision_ia'
        verbose_name = "decisión sobre uso de IA"
        verbose_name_plural = "decisiones sobre usos de IA"


# --------------------------------------------------------------------- E1: ingesta (bronce y plata)


class DomMecanismo(Catalogo):
    """D-01: mecanismo de obtención (M-01 a M-08)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_mecanismo'
        verbose_name = "mecanismo de obtención (D-01)"
        verbose_name_plural = "mecanismos de obtención (D-01)"


class DomRitmo(Catalogo):
    """D-02: ritmo de revisión de una fuente o de una tarea."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_ritmo'
        verbose_name = "ritmo (D-02)"
        verbose_name_plural = "ritmos (D-02)"


class DomEstadoVersion(Catalogo):
    """D-03: estado de una versión de bronce."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_version'
        verbose_name = "estado de versión (D-03)"
        verbose_name_plural = "estados de versión (D-03)"


class DomReglaValidacion(Catalogo):
    """D-04: regla de validación de RT-18."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_regla_validacion'
        verbose_name = "regla de validación (D-04)"
        verbose_name_plural = "reglas de validación (D-04)"


class DomAccionValidacion(Catalogo):
    """D-05, acción: qué hace una regla al fallar (detener, marcar, avisar)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_accion_validacion'
        verbose_name = "acción de validación (D-05)"
        verbose_name_plural = "acciones de validación (D-05)"


class DomAlcanceValidacion(Catalogo):
    """D-05, alcance: a qué afecta una regla (valor, registro, archivo)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_alcance_validacion'
        verbose_name = "alcance de validación (D-05)"
        verbose_name_plural = "alcances de validación (D-05)"


class DomFormatoArchivo(Catalogo):
    """D-40: formato del archivo original de un conjunto."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_formato_archivo'
        verbose_name = "formato de archivo (D-40)"
        verbose_name_plural = "formatos de archivo (D-40)"


class DomNivelFuente(Catalogo):
    """D-41: orden de gobierno o tipo de emisor de una fuente."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_nivel_fuente'
        verbose_name = "nivel de fuente (D-41)"
        verbose_name_plural = "niveles de fuente (D-41)"


class DomEstadoCarga(Catalogo):
    """D-42: estado de una corrida de procesamiento (plata.carga)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_carga'
        verbose_name = "estado de carga (D-42)"
        verbose_name_plural = "estados de carga (D-42)"


class DomEstadoCuarentena(Catalogo):
    """D-43: estado de un registro detenido (plata.cuarentena)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_cuarentena'
        verbose_name = "estado de cuarentena (D-43)"
        verbose_name_plural = "estados de cuarentena (D-43)"


class DomTipoMarca(Catalogo):
    """D-38: marca de calidad que acompaña a un valor hasta la pantalla (RF-M1-09)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_marca'
        verbose_name = "tipo de marca de calidad (D-38)"
        verbose_name_plural = "tipos de marca de calidad (D-38)"


# --------------------------------------------------------------- E1: territorial (indicadores)


class DomConfianza(Catalogo):
    """D-21: confianza o confiabilidad (alta, media, baja)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_confianza'
        verbose_name = "confianza (D-21)"
        verbose_name_plural = "niveles de confianza (D-21)"


class DomNivelTerritorial(Catalogo):
    """D-28: nivel territorial (entidad, municipio, localidad, sección)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_nivel_territorial'
        verbose_name = "nivel territorial (D-28)"
        verbose_name_plural = "niveles territoriales (D-28)"


class DomSentidoIndicador(Catalogo):
    """D-29: sentido del indicador, para decidir qué destaca (RF-M1-04)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_sentido_indicador'
        verbose_name = "sentido del indicador (D-29)"
        verbose_name_plural = "sentidos del indicador (D-29)"


class DomOrigenValor(Catalogo):
    """D-30: origen del valor (publicado por la fuente o calculado por VETA)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_origen_valor'
        verbose_name = "origen del valor (D-30)"
        verbose_name_plural = "orígenes del valor (D-30)"


class DomUnidadIndicador(Catalogo):
    """D-39: unidad en que se expresa un indicador."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_unidad_indicador'
        verbose_name = "unidad del indicador (D-39)"
        verbose_name_plural = "unidades del indicador (D-39)"


class DomAmbitoLocalidad(Catalogo):
    """D-44: ámbito de una localidad (urbana, rural), tomado del Marco Geoestadístico."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_ambito_localidad'
        verbose_name = "ámbito de localidad (D-44)"
        verbose_name_plural = "ámbitos de localidad (D-44)"


# ------------------------------------------------------------------ E2: discurso (entorno, gira, hallazgos)


class DomEstadoVerificacion(Catalogo):
    """D-06: Estado de verificación de un dato del discurso."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_verificacion'
        verbose_name = "estado de verificación (D-06)"
        verbose_name_plural = "estados de verificación (D-06)"


class DomTipoAfirmacion(Catalogo):
    """D-07: Tipo de una afirmación de un actor."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_afirmacion'
        verbose_name = "tipo de afirmación (D-07)"
        verbose_name_plural = "tipos de afirmación (D-07)"


class DomConcrecion(Catalogo):
    """D-08: Qué tan concreta es una afirmación o propuesta."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_concrecion'
        verbose_name = "concreción (D-08)"
        verbose_name_plural = "concreciones (D-08)"


class DomFormaAfirmacion(Catalogo):
    """D-09: Cita directa o paráfrasis."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_forma_afirmacion'
        verbose_name = "forma de la afirmación (D-09)"
        verbose_name_plural = "formas de la afirmación (D-09)"


class DomConfianzaHablante(Catalogo):
    """D-10: Confianza en la atribución del hablante (video); en prensa no aplica."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_confianza_hablante'
        verbose_name = "confianza del hablante (D-10)"
        verbose_name_plural = "confianzas del hablante (D-10)"


class DomTipoActor(Catalogo):
    """D-11: Los cuatro tipos de actor del contrato de datos 1.1."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_actor'
        verbose_name = "tipo de actor (D-11)"
        verbose_name_plural = "tipos de actor (D-11)"


class DomTipoDocumento(Catalogo):
    """D-12: Tipo de documento de evidencia."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_documento'
        verbose_name = "tipo de documento (D-12)"
        verbose_name_plural = "tipos de documento (D-12)"


class DomFormatoDocumento(Catalogo):
    """D-13: Formato de un documento; en una columna el dicho llega por un tercero."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_formato_documento'
        verbose_name = "formato de documento (D-13)"
        verbose_name_plural = "formatos de documento (D-13)"


class DomEstadoCifra(Catalogo):
    """D-14: Resultado de comparar una cifra citada con la oficial."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_cifra'
        verbose_name = "estado de cifra citada (D-14)"
        verbose_name_plural = "estados de cifra citada (D-14)"


class DomMetodoEncuesta(Catalogo):
    """D-15: Método de levantamiento de una encuesta."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_metodo_encuesta'
        verbose_name = "método de encuesta (D-15)"
        verbose_name_plural = "métodos de encuesta (D-15)"


class DomMetricaEncuesta(Catalogo):
    """D-16: qué mide un resultado de encuesta. El saldo se calcula; solo se guarda si la casa no desglosa."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_metrica_encuesta'
        verbose_name = "métrica de encuesta (D-16)"
        verbose_name_plural = "métricas de encuesta (D-16)"


class DomTipoEvento(Catalogo):
    """D-17: Tipo de evento o aparición pública de un actor."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_evento'
        verbose_name = "tipo de evento (D-17)"
        verbose_name_plural = "tipos de evento (D-17)"


class DomTipoTrayectoria(Catalogo):
    """D-18: Tipo de registro oficial de la trayectoria de un actor."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_trayectoria'
        verbose_name = "tipo de registro de trayectoria (D-18)"
        verbose_name_plural = "tipos de registro de trayectoria (D-18)"


class DomTipoHallazgo(Catalogo):
    """D-19: Tipo de hallazgo del motor RF-G-10."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_hallazgo'
        verbose_name = "tipo de hallazgo (D-19)"
        verbose_name_plural = "tipos de hallazgo (D-19)"


class DomEstadoRevision(Catalogo):
    """D-20: Estado de revisión de un hallazgo."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_revision'
        verbose_name = "estado de revisión (D-20)"
        verbose_name_plural = "estados de revisión (D-20)"


class DomRegistradaAnte(Catalogo):
    """D-45: Ante qué autoridad electoral está registrada una encuesta."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_registrada_ante'
        verbose_name = "registro de la encuesta (D-45)"
        verbose_name_plural = "registros de la encuesta (D-45)"


class DomAutoria(Catalogo):
    """D-46: Autoría de una iniciativa según la Gaceta (no el SITL)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_autoria'
        verbose_name = "autoría (D-46)"
        verbose_name_plural = "autorías (D-46)"


class DomSentidoVoto(Catalogo):
    """D-47: Sentido de un voto en una votación nominal."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_sentido_voto'
        verbose_name = "sentido del voto (D-47)"
        verbose_name_plural = "sentidos del voto (D-47)"


class DomTipoEvidencia(Catalogo):
    """D-48: Tabla a la que apunta la evidencia de un hallazgo; suma «encuesta» (hueco 8 del plan)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_evidencia'
        verbose_name = "tipo de evidencia (D-48)"
        verbose_name_plural = "tipos de evidencia (D-48)"


class DomTipoBlanco(Catalogo):
    """D-49: A qué clase de destinatario va un ataque o una defensa."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_blanco'
        verbose_name = "tipo de blanco (D-49)"
        verbose_name_plural = "tipos de blanco (D-49)"


class DomMetodoMedio(Catalogo):
    """D-50: Cómo se obtiene el texto de un medio."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_metodo_medio'
        verbose_name = "método de lectura del medio (D-50)"
        verbose_name_plural = "métodos de lectura del medio (D-50)"


class DomOrigenRegistro(Catalogo):
    """D-51: quién produjo un registro: una regla, una persona o una importación del prototipo (R7)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_origen_registro'
        verbose_name = "origen del registro (D-51)"
        verbose_name_plural = "orígenes del registro (D-51)"


class DomTipoVinculo(Catalogo):
    """D-52: Cómo se relaciona un actor con un partido o coalición (alianzas editables)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_vinculo'
        verbose_name = "tipo de vínculo (D-52)"
        verbose_name_plural = "tipos de vínculo (D-52)"


class DomTipoOpcionBoleta(Catalogo):
    """D-23: tipo de cada columna del acta (partido, combinación, independiente, no registrado, nulo)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_opcion_boleta'
        verbose_name = "tipo de opción de boleta (D-23)"
        verbose_name_plural = "tipos de opción de boleta (D-23)"


class DomTipoCasilla(Catalogo):
    """D-24: tipo de casilla, normalizado desde lo que publica el IEEZ («B», «C », «Contigua 1»…)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_casilla'
        verbose_name = "tipo de casilla (D-24)"
        verbose_name_plural = "tipos de casilla (D-24)"


class DomSegmento(Catalogo):
    """D-25: segmento electoral de un territorio desde el punto de vista de la campaña (RF-M1-07)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_segmento'
        verbose_name = "segmento electoral (D-25)"
        verbose_name_plural = "segmentos electorales (D-25)"


class DomCobertura(Catalogo):
    """D-26: cobertura del municipio por visitas y menciones del candidato (RF-M2-02, RF-M3-15)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_cobertura'
        verbose_name = "cobertura del municipio (D-26)"
        verbose_name_plural = "coberturas del municipio (D-26)"


class DomEstadoFuente(Catalogo):
    """D-53 (E6): estado de la revisión automática de un conjunto (UI-11, IC-18)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_fuente'
        verbose_name = "estado de la fuente (D-53)"
        verbose_name_plural = "estados de la fuente (D-53)"


class DomResultadoRevision(Catalogo):
    """D-54 (E6): resultado de una revisión de un conjunto (`bronce.revision`)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_resultado_revision'
        verbose_name = "resultado de revisión (D-54)"
        verbose_name_plural = "resultados de revisión (D-54)"


class DomEstadoDescarga(Catalogo):
    """D-55 (E6, sesión 3): estado de una descarga asistida (`bronce.descarga_asistida`, M-03)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_descarga'
        verbose_name = "estado de descarga asistida (D-55)"
        verbose_name_plural = "estados de descarga asistida (D-55)"


class DomEstadoSolicitud(Catalogo):
    """D-56 (E6, sesión 3): estado de una solicitud de transparencia (`bronce.solicitud_transparencia`)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_solicitud'
        verbose_name = "estado de solicitud de transparencia (D-56)"
        verbose_name_plural = "estados de solicitud de transparencia (D-56)"


class DomEstadoTablaPdf(Catalogo):
    """D-57 (E6, sesión 3): estado de revisión de una tabla extraída de un PDF (`bronce.tabla_pdf`, R7)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_tabla_pdf'
        verbose_name = "estado de tabla de PDF (D-57)"
        verbose_name_plural = "estados de tabla de PDF (D-57)"


class DomMecanismoDiscurso(Catalogo):
    """D-58 (E10): `bronce.documento_crudo`, `bronce.busqueda_discurso`; IC-09 a IC-11.

    Valores nuevos (por ejemplo, una red social por API oficial, IC-13) se agregan sin migrar."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_mecanismo_discurso'
        verbose_name = "mecanismo de recolección del discurso (D-58)"
        verbose_name_plural = "mecanismos de recolección del discurso (D-58)"


class DomEstadoTexto(Catalogo):
    """D-59 (E10): `bronce.documento_crudo.estado_texto`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_texto'
        verbose_name = "estado del texto de una pieza (D-59)"
        verbose_name_plural = "estados del texto de una pieza (D-59)"


class DomOrigenTexto(Catalogo):
    """D-60 (E10): `bronce.documento_crudo.origen_texto`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_origen_texto'
        verbose_name = "origen del texto (D-60)"
        verbose_name_plural = "orígenes del texto (D-60)"


class DomTipoPieza(Catalogo):
    """D-61 (E10): `plata.documento_texto.tipo_pieza` (reglas del prototipo)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_pieza'
        verbose_name = "tipo de pieza de prensa (D-61)"
        verbose_name_plural = "tipos de pieza de prensa (D-61)"


class DomRelevancia(Catalogo):
    """D-62 (E10): `plata.documento_texto.relevancia` (jsonb por actor)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_relevancia'
        verbose_name = "relevancia por actor (D-62)"
        verbose_name_plural = "relevancias por actor (D-62)"


class DomTipoLote(Catalogo):
    """D-63 (E10): `plata.lote_captura.tipo`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_lote'
        verbose_name = "tipo de lote de captura (D-63)"
        verbose_name_plural = "tipos de lote de captura (D-63)"


class DomEstadoLote(Catalogo):
    """D-64 (E10): `plata.lote_captura.estado`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_lote'
        verbose_name = "estado de lote de captura (D-64)"
        verbose_name_plural = "estados de lote de captura (D-64)"


class DomEstadoLecturaManual(Catalogo):
    """D-65 (E10): `bronce.lectura_manual.estado`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_lectura_manual'
        verbose_name = "estado de lectura manual (D-65)"
        verbose_name_plural = "estados de lectura manual (D-65)"


class DomEstadoVideo(Catalogo):
    """D-66 (E10): `bronce.video_cola.estado`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_video'
        verbose_name = "estado de video en cola (D-66)"
        verbose_name_plural = "estados de video en cola (D-66)"


class DomTipoVideo(Catalogo):
    """D-67 (E10): `bronce.video_cola.tipo` y la ficha de archivos propios."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_video'
        verbose_name = "tipo de video o archivo (D-67)"
        verbose_name_plural = "tipos de video o archivo (D-67)"


class DomTipoBusqueda(Catalogo):
    """D-68 (E10): `bronce.busqueda_discurso.tipo`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_busqueda'
        verbose_name = "tipo de búsqueda (D-68)"
        verbose_name_plural = "tipos de búsqueda (D-68)"


class DomTipoSenal(Catalogo):
    """D-69 (E10): `oro.demanda_ciudadana.tipo` (RF-M2-04)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_senal'
        verbose_name = "tipo de señal ciudadana (D-69)"
        verbose_name_plural = "tipos de señal ciudadana (D-69)"


class DomFormulaSenal(Catalogo):
    """D-70 (E10): `oro.demanda_ciudadana.formulada_por`; nunca el nombre (R5)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_formula_senal'
        verbose_name = "quién formula la señal (D-70)"
        verbose_name_plural = "quiénes formulan la señal (D-70)"


class DomPrioridad(Catalogo):
    """D-71 (E10): `bronce.video_cola.prioridad`."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_prioridad'
        verbose_name = "prioridad (D-71)"
        verbose_name_plural = "prioridades (D-71)"


class DomEstadoDocumentoLote(Catalogo):
    """D-72 (E10, sesión 2): `plata.lote_documento.estado` (avance de la captura por documento)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_documento_lote'
        verbose_name = "estado de documento en lote (D-72)"
        verbose_name_plural = "estados de documento en lote (D-72)"


class DomEstadoValorPropuesto(Catalogo):
    """D-73 (E10, sesión 2): `plata.valor_propuesto.estado` (RF-G-05)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_valor_propuesto'
        verbose_name = "estado de valor propuesto (D-73)"
        verbose_name_plural = "estados de valor propuesto (D-73)"


class DomMotivoLecturaManual(Catalogo):
    """D-74 (E10, sesión 3): motivo para descartar una nota de la cola de lectura manual o marcarla como no
    recuperable."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_motivo_lectura_manual'
        verbose_name = "motivo de lectura manual (D-74)"
        verbose_name_plural = "motivos de lectura manual (D-74)"


class DomMotivoDescarteVideo(Catalogo):
    """D-75 (E10, sesión 4): motivo para descartar un video de la bandeja."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_motivo_descarte_video'
        verbose_name = "motivo de descarte de video (D-75)"
        verbose_name_plural = "motivos de descarte de video (D-75)"


class DomProcedenciaArchivo(Catalogo):
    """D-76 (E10, sesión 4): de quién se recibió un archivo propio, sin nombres (R4, R9)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_procedencia_archivo'
        verbose_name = "procedencia de archivo propio (D-76)"
        verbose_name_plural = "procedencias de archivo propio (D-76)"


class DomEstadoArchivo(Catalogo):
    """D-77 (E10, sesión 4): estado de un archivo propio (los documentos pasan directo a `listo`)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_archivo'
        verbose_name = "estado de archivo propio (D-77)"
        verbose_name_plural = "estados de archivo propio (D-77)"


# ------------------------------------------------------------------ E8: encuestas y cifras (entorno)


class DomCoincidenciaMedio(Catalogo):
    """D-78 (E8): Si lo que publicó el medio coincide con la fuente primaria de la encuesta (RF-M3-08)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_coincidencia_medio'
        verbose_name = "coincidencia del medio con la fuente primaria (D-78)"
        verbose_name_plural = "coincidencias del medio con la fuente primaria (D-78)"


class DomGrupoMetrica(Catalogo):
    """D-79 (E8): Grupo de una métrica en la tendencia: candidato, partido, opinión u otra (fuera de
    la tendencia)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_grupo_metrica'
        verbose_name = "grupo de métrica de encuesta (D-79)"
        verbose_name_plural = "grupos de métrica de encuesta (D-79)"


class DomRelacionTrayectoria(Catalogo):
    """D-80 (E8): Qué dice el registro oficial de una afirmación: la respalda, la contradice o se
    relaciona."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_relacion_trayectoria'
        verbose_name = "relación afirmación-trayectoria (D-80)"
        verbose_name_plural = "relaciones afirmación-trayectoria (D-80)"


class DomMotivoNoComparable(Catalogo):
    """D-81 (E8): Por qué una cifra citada no se compara con un valor oficial (R11)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_motivo_no_comparable'
        verbose_name = "motivo de cifra no comparable (D-81)"
        verbose_name_plural = "motivos de cifra no comparable (D-81)"


class DomOrigenEstadoCifra(Catalogo):
    """D-82 (E8): Quién fijó el estado de una cifra citada: el paquete, el cálculo de VETA o una persona."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_origen_estado_cifra'
        verbose_name = "origen del estado de una cifra (D-82)"
        verbose_name_plural = "orígenes del estado de una cifra (D-82)"


class DomAgregacionCifra(Catalogo):
    """D-83 (E8): Cómo se arma el valor oficial comparable: un valor, una suma de periodos o una
    diferencia entre cierres."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_agregacion_cifra'
        verbose_name = "agregación del valor oficial (D-83)"
        verbose_name_plural = "agregaciones del valor oficial (D-83)"


class DomTipoMarcaRevision(Catalogo):
    """D-84 (E9): Qué señala una marca de revisión del Módulo 3: posible desinformación o posible actividad
    coordinada. Solo marca para revisión humana; nunca responde ni interactúa (R6, R7, RF-M3-05)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_tipo_marca_revision'
        verbose_name = "tipo de marca de revisión (D-84)"
        verbose_name_plural = "tipos de marca de revisión (D-84)"


class DomMotivoMarcaRevision(Catalogo):
    """D-85 (E9): Por qué se marca algo para revisión (RF-M3-05); el detalle va en la nota, sin datos de
    personas (R2, R4)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_motivo_marca_revision'
        verbose_name = "motivo de marca de revisión (D-85)"
        verbose_name_plural = "motivos de marca de revisión (D-85)"


class DomEstadoMarcaRevision(Catalogo):
    """D-86 (E9): Estado de una marca de revisión: marcada o descartada tras revisarla. VETA no califica nada
    como desinformación."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_estado_marca_revision'
        verbose_name = "estado de marca de revisión (D-86)"
        verbose_name_plural = "estados de marca de revisión (D-86)"


class DomPlataformaAnuncio(Catalogo):
    """D-87 (E9): Plataforma donde corrió un anuncio político de la Biblioteca de Anuncios de Meta
    (RF-M3-11, ADR-028)."""

    class Meta(Catalogo.Meta):
        db_table = 'oro"."dom_plataforma_anuncio'
        verbose_name = "plataforma de anuncio (D-87)"
        verbose_name_plural = "plataformas de anuncio (D-87)"
