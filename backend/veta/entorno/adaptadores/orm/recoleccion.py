"""Tablas de la recolección y la captura del discurso dentro de VETA (E10).

Todas son de `entorno` y públicas (sin `campana_id`, RF-G-03): lo que se recolecta son hechos públicos. Siguen
el precedente de E6, que puso en `bronce` los flujos de trabajo sobre originales (descargas asistidas,
solicitudes): búsquedas, piezas encontradas, cola de lectura manual y cola de videos van en `bronce`; el lote
de captura en `plata`; las señales de demanda ciudadana en `oro`.

R5: ninguna tabla guarda nombres, usuarios ni perfiles de personas del público. Las búsquedas y los
mecanismos admiten valores nuevos sin migrar (dominios en tabla), para conectar después redes sociales por
API oficial (IC-13) con el mismo esquema: solo publicaciones de actores públicos, nunca comentarios ni
seguidores (R5, R6).
"""

from datetime import time
from typing import Any

from django.db import models

from veta.entorno.adaptadores.orm.base import Auditado


def _fk(modelo: str, **kwargs: object) -> Any:
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(modelo, on_delete=models.PROTECT, **kwargs)  # type: ignore[arg-type]


_HEX64 = r"^[0-9a-f]{64}$"


class BusquedaDiscurso(Auditado):
    """bronce.busqueda_discurso: catálogo público de búsquedas (por actor, por municipio y tema, o un término
    en un sitio con API de WordPress). Se siembra de `recoleccion/config/` y se edita en el panel."""

    tipo = _fk("plataforma.DomTipoBusqueda", db_column="tipo")
    mecanismo = _fk("plataforma.DomMecanismoDiscurso", db_column="mecanismo")
    consulta = models.TextField()
    # Sitio de WordPress (dominio) cuando el mecanismo es `wordpress`.
    sitio = models.TextField(null=True, blank=True)  # noqa: DJ001
    actor = _fk("plataforma.Actor", null=True, blank=True)
    cvegeo = models.TextField(null=True, blank=True)  # noqa: DJ001
    tema = _fk("entorno.TemaDiscurso", null=True, blank=True)
    activa = models.BooleanField(default=True)
    notas = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'bronce"."busqueda_discurso'
        ordering = ["tipo", "consulta"]
        constraints = [
            models.UniqueConstraint(
                fields=["mecanismo", "sitio", "consulta"],
                name="busqueda_discurso_unica",
                nulls_distinct=False,
            ),
            models.CheckConstraint(
                condition=~models.Q(tipo="actor") | models.Q(actor__isnull=False),
                name="busqueda_actor_con_actor",
            ),
            models.CheckConstraint(
                condition=~models.Q(tipo="municipio_tema")
                | (models.Q(cvegeo__isnull=False) & models.Q(tema__isnull=False)),
                name="busqueda_municipio_tema_completa",
            ),
            models.CheckConstraint(
                condition=~models.Q(mecanismo="wordpress") | models.Q(sitio__isnull=False),
                name="busqueda_wordpress_con_sitio",
            ),
            models.CheckConstraint(condition=~models.Q(consulta=""), name="busqueda_con_consulta"),
        ]

    def __str__(self) -> str:
        return self.consulta


class DocumentoCrudo(Auditado):
    """bronce.documento_crudo: una pieza encontrada (nota, video, archivo propio o registro legislativo) y su
    original. El original (HTML, texto pegado, transcripción) se guarda en el almacén de bronce por su huella
    y no se muestra ni sale por la API: lo que se lee está anonimizado en plata (ADR-033)."""

    doc_id = models.TextField(unique=True)
    mecanismo = _fk("plataforma.DomMecanismoDiscurso", db_column="mecanismo")
    url = models.TextField(blank=True, default="")
    url_canonica = models.TextField(blank=True, default="", db_index=True)
    # Enlace del agregador (Google News) cuando aún no se resuelve la URL del medio.
    enlace_agregador = models.TextField(blank=True, default="")
    medio = _fk("entorno.Medio", null=True, blank=True)
    titulo = models.TextField()
    # Fecha de publicación (R11: se rotula como tal; no es la fecha del hecho).
    fecha_publicacion = models.DateTimeField(null=True, blank=True)
    estado_texto = _fk("plataforma.DomEstadoTexto", db_column="estado_texto", default="pendiente")
    nota_estado = models.TextField(blank=True, default="")
    intentos = models.IntegerField(default=0)
    # Resultado de revisar robots.txt (solo avisa: decisión del 6 nov, E6, aplicada a la prensa el 9 nov).
    robots_permitido = models.BooleanField(null=True, blank=True)
    origen_texto = _fk("plataforma.DomOrigenTexto", db_column="origen_texto", null=True, blank=True)
    sha256 = models.TextField(null=True, blank=True)  # noqa: DJ001  nulo = aún sin original
    texto_ruta = models.TextField(null=True, blank=True)  # noqa: DJ001
    fecha_obtencion = models.DateTimeField(null=True, blank=True)
    # Corrida de recolección que lo trajo (linaje, RT-02).
    version = _fk("ingesta.Version", null=True, blank=True)
    busquedas: "models.ManyToManyField[BusquedaDiscurso, DocumentoCrudoBusqueda]" = models.ManyToManyField(
        BusquedaDiscurso, through="DocumentoCrudoBusqueda", related_name="documentos"
    )

    class Meta:
        db_table = 'bronce"."documento_crudo'
        ordering = ["-fecha_publicacion", "doc_id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(sha256__isnull=True) | models.Q(sha256__regex=_HEX64),
                name="documento_crudo_sha256_hex",
            ),
            models.CheckConstraint(
                condition=models.Q(sha256__isnull=True, texto_ruta__isnull=True)
                | models.Q(sha256__isnull=False, texto_ruta__isnull=False),
                name="documento_crudo_original_completo",
            ),
            models.CheckConstraint(condition=models.Q(intentos__gte=0), name="documento_crudo_intentos"),
        ]

    def __str__(self) -> str:
        return self.doc_id


class DocumentoCrudoBusqueda(Auditado):
    """Qué búsquedas trajeron cada pieza (el actor o el municipio y tema que la encontró)."""

    documento_crudo = models.ForeignKey(DocumentoCrudo, on_delete=models.CASCADE, related_name="+")
    busqueda = models.ForeignKey(BusquedaDiscurso, on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = 'bronce"."documento_crudo_busqueda'
        constraints = [
            models.UniqueConstraint(
                fields=["documento_crudo", "busqueda"], name="documento_crudo_busqueda_unica"
            )
        ]


class LecturaManual(Auditado):
    """bronce.lectura_manual: cola de notas que no se pudieron leer solas (bloqueadas, sin URL, texto corto o
    error). Nunca se evade un bloqueo: el operador abre la URL y pega el cuerpo."""

    documento_crudo = models.OneToOneField(
        DocumentoCrudo, on_delete=models.PROTECT, related_name="lectura_manual"
    )
    estado = _fk("plataforma.DomEstadoLecturaManual", db_column="estado", default="pendiente")
    # D-74 (sesión 3): obligatorio al descartar o marcar no recuperable; `motivo` es una nota corta opcional.
    motivo_tipo = _fk("plataforma.DomMotivoLecturaManual", db_column="motivo_tipo", null=True, blank=True)
    motivo = models.TextField(blank=True, default="")
    atendida_por = models.BigIntegerField(null=True, blank=True)
    atendida_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'bronce"."lectura_manual'
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(estado__in=["descartada", "no_recuperable"])
                | models.Q(motivo_tipo__isnull=False),
                name="lectura_manual_motivo",
            )
        ]


class VideoCola(Auditado):
    """bronce.video_cola: bandeja de videos (URLs sueltas de YouTube) y su cola nocturna de transcripción.
    Solo se descarga el audio y se borra al terminar, falle o se cancele (ADR-034, L-15)."""

    video_id = models.TextField(unique=True)
    url = models.TextField()
    titulo = models.TextField(blank=True, default="")
    canal = models.TextField(blank=True, default="")
    fecha_publicacion = models.DateField(null=True, blank=True)
    duracion_seg = models.IntegerField(null=True, blank=True)
    tipo = _fk("plataforma.DomTipoVideo", db_column="tipo")
    prioridad = _fk("plataforma.DomPrioridad", db_column="prioridad", default="media")
    estado = _fk("plataforma.DomEstadoVideo", db_column="estado", default="pendiente")
    medio = _fk("entorno.Medio", null=True, blank=True)
    actor_principal = _fk("plataforma.Actor", null=True, blank=True)
    intentos = models.IntegerField(default=0)
    error = models.TextField(blank=True, default="")
    # Punto de reanudación: segundo del audio hasta el que ya hay segmentos transcritos.
    reanudar_desde_seg = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    modelo = models.TextField(blank=True, default="")
    # Subtítulos automáticos (solo triaje, nunca fuente del texto): nulo = no se intentó.
    subtitulos_triaje = models.BooleanField(null=True, blank=True)
    descarte_motivo = models.TextField(blank=True, default="")
    # E10, sesión 4
    descarte_texto = models.TextField(blank=True, default="")
    subtitulos_ruta = models.TextField(null=True, blank=True)  # noqa: DJ001  solo triaje
    audio_bajado_en = models.DateTimeField(null=True, blank=True)  # espaciado de descargas (ADR-034)
    segmentos_parciales = models.JSONField(default=list, blank=True)  # avance para reanudar (texto)
    agregado_por = models.BigIntegerField(null=True, blank=True)
    documento_crudo = models.OneToOneField(
        DocumentoCrudo, on_delete=models.PROTECT, null=True, blank=True, related_name="video"
    )

    class Meta:
        db_table = 'bronce"."video_cola'
        ordering = ["estado", "prioridad", "creado_en"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(estado="descartado") | ~models.Q(descarte_motivo=""),
                name="video_cola_motivo_descarte",
            ),
            models.CheckConstraint(condition=models.Q(intentos__gte=0), name="video_cola_intentos"),
            models.CheckConstraint(
                condition=models.Q(duracion_seg__isnull=True) | models.Q(duracion_seg__gte=0),
                name="video_cola_duracion",
            ),
        ]

    def __str__(self) -> str:
        return self.video_id


class ArchivoPropio(Auditado):
    """bronce.archivo_propio (E10, sesión 4): audio, video o documento que sube el operador, con ficha.

    El audio va a la cola de transcripción y su copia (`ruta_audio`) se borra al terminar, fallar o
    cancelarse. El documento pasa directo a texto y se guarda en bronce; del binario, su huella."""

    doc_id = models.TextField(unique=True)
    clase = models.TextField()  # audio | documento
    formato = models.TextField()
    sha256 = models.TextField(unique=True)
    medio = _fk("entorno.Medio")
    fecha = models.DateField()
    tipo = _fk("plataforma.DomTipoVideo", db_column="tipo")
    actor_principal = _fk("plataforma.Actor")
    url = models.TextField(blank=True, default="")
    procedencia = _fk("plataforma.DomProcedenciaArchivo", db_column="procedencia")
    titulo = models.TextField()
    estado = _fk("plataforma.DomEstadoArchivo", db_column="estado", default="pendiente")
    prioridad = _fk("plataforma.DomPrioridad", db_column="prioridad", default="media")
    ruta_audio = models.TextField(null=True, blank=True)  # noqa: DJ001
    modelo = models.TextField(blank=True, default="")
    intentos = models.IntegerField(default=0)
    error = models.TextField(blank=True, default="")
    duracion_seg = models.IntegerField(null=True, blank=True)
    reanudar_desde_seg = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    segmentos_parciales = models.JSONField(default=list, blank=True)
    subido_por = models.BigIntegerField(null=True, blank=True)
    documento_crudo = models.OneToOneField(
        DocumentoCrudo, on_delete=models.PROTECT, null=True, blank=True, related_name="archivo_propio"
    )

    class Meta:
        db_table = 'bronce"."archivo_propio'
        ordering = ["-creado_en"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(clase__in=["audio", "documento"]), name="archivo_propio_clase"
            ),
            models.CheckConstraint(
                condition=models.Q(clase="audio") | models.Q(ruta_audio__isnull=True),
                name="archivo_propio_copia_solo_audio",
            ),
            models.CheckConstraint(condition=models.Q(intentos__gte=0), name="archivo_propio_intentos"),
        ]

    def __str__(self) -> str:
        return self.doc_id


class LoteCaptura(Auditado):
    """plata.lote_captura: documentos completos para capturar (unas 9,000 palabras). Ids de VETA
    `<tipo>-<año>-<nnnn>`; los del prototipo (`prensa_001`) siguen como texto en `oro.afirmacion.lote_id`."""

    lote_id = models.TextField(unique=True)
    tipo = _fk("plataforma.DomTipoLote", db_column="tipo")
    palabras = models.IntegerField()
    asignado_a = models.BigIntegerField(null=True, blank=True)
    estado = _fk("plataforma.DomEstadoLote", db_column="estado", default="pendiente")
    notas = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'plata"."lote_captura'
        ordering = ["lote_id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(palabras__gte=0), name="lote_captura_palabras"),
            models.CheckConstraint(
                condition=models.Q(lote_id__regex=r"^[a-z]+-\d{4}-\d{4}$"), name="lote_captura_id_veta"
            ),
        ]

    def __str__(self) -> str:
        return self.lote_id


class LoteDocumento(Auditado):
    """plata.lote_documento: qué documento quedó en qué lote. Un documento con texto se lee una sola vez; un
    titular sin texto vuelve a entrar cuando ya tiene texto."""

    lote = models.ForeignKey(LoteCaptura, on_delete=models.PROTECT, related_name="documentos")
    documento_texto = models.ForeignKey(
        "entorno.DocumentoTexto", on_delete=models.PROTECT, related_name="lotes"
    )
    orden = models.IntegerField()
    palabras = models.IntegerField()
    solo_titular = models.BooleanField(default=False)
    # Avance de la captura (E10, sesión 2): pendiente, capturado o leído sin afirmaciones (D-72).
    estado = _fk("plataforma.DomEstadoDocumentoLote", db_column="estado", default="pendiente")

    class Meta:
        db_table = 'plata"."lote_documento'
        ordering = ["lote", "orden"]
        constraints = [
            models.UniqueConstraint(
                fields=["documento_texto"],
                condition=models.Q(solo_titular=False),
                name="lote_documento_leido_una_vez",
            ),
            models.UniqueConstraint(
                fields=["documento_texto"],
                condition=models.Q(solo_titular=True),
                name="lote_documento_titular_una_vez",
            ),
            models.UniqueConstraint(fields=["lote", "orden"], name="lote_documento_orden"),
            models.CheckConstraint(
                condition=~models.Q(solo_titular=True) | models.Q(palabras=0),
                name="lote_documento_titular_sin_palabras",
            ),
        ]


class ValorPropuesto(Auditado):
    """plata.valor_propuesto: un valor fuera de catálogo que el operador escribió al capturar (RF-G-05). La
    afirmación se guarda igual, «por clasificar»; el valor espera a que el operador lo acepte (entra al
    catálogo) o lo rechace. Nunca guarda nombres de personas del público: los actores mencionados se eligen
    del catálogo y lo propuesto se revisa (R5)."""

    CAMPOS = ("tema", "blanco", "actor_mencionado")

    campo = models.TextField()
    valor = models.TextField()
    afirmacion = models.ForeignKey(
        "entorno.Afirmacion", on_delete=models.CASCADE, related_name="valores_propuestos"
    )
    estado = _fk("plataforma.DomEstadoValorPropuesto", db_column="estado", default="pendiente")
    propuesto_por = models.BigIntegerField(null=True, blank=True)
    resuelto_por = models.BigIntegerField(null=True, blank=True)
    resuelto_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'plata"."valor_propuesto'
        ordering = ["estado", "campo", "valor"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(campo__in=("tema", "blanco", "actor_mencionado")),
                name="valor_propuesto_campo",
            ),
            models.CheckConstraint(condition=~models.Q(valor=""), name="valor_propuesto_con_valor"),
            models.UniqueConstraint(fields=["afirmacion", "campo", "valor"], name="valor_propuesto_unico"),
        ]


class DemandaCiudadana(Auditado):
    """oro.demanda_ciudadana: una señal de queja, petición o problema reportado en un fragmento público
    (RF-M2-04). Se muestra solo agregada por municipio, tema y periodo, con el número de documentos y cuántos
    son de medio propio; es señal de quien publica, nunca encuesta (R10, R11). Sin nombres (R5)."""

    documento = _fk("entorno.Documento")
    fragmento = _fk("entorno.Fragmento", null=True, blank=True)
    tipo = _fk("plataforma.DomTipoSenal", db_column="tipo")
    tema = _fk("entorno.TemaDiscurso")
    cvegeo = models.TextField()
    formulada_por = _fk("plataforma.DomFormulaSenal", db_column="formulada_por", default="no_se_sabe")
    # Fecha de publicación del documento (para agregar por periodo; R11).
    fecha = models.DateField()
    lote = _fk("entorno.LoteCaptura", null=True, blank=True)
    origen_registro = _fk("plataforma.DomOrigenRegistro", db_column="origen_registro", default="persona")
    capturado_por = models.BigIntegerField(null=True, blank=True)
    vigente = models.BooleanField(default=True)
    notas = models.TextField(blank=True, default="")
    # Contrato 1.2 (2 dic 2026): de qué se queja la gente, en sus palabras (lista viva, no catálogo).
    asunto = models.TextField(blank=True, default="")
    # Contrato 1.2: el `senal_id` estable del paquete; nulo en lo capturado a mano (el importador no lo toca).
    clave_paquete = models.TextField(null=True, blank=True, unique=True)
    # Contrato 1.3: la cita textual del paquete, ya anonimizada (ADR-033), y si coincide al 90 % con su
    # párrafo. Vacía en lo capturado a mano (ahí se cita el párrafo entero).
    cita = models.TextField(blank=True, default="")
    cita_coincide = models.BooleanField(default=False)

    class Meta:
        db_table = 'oro"."demanda_ciudadana'
        ordering = ["-fecha", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cvegeo__regex=r"^\d{5}$"), name="demanda_cvegeo_municipal"
            ),
        ]


TONOS_PERCEPCION = ("favorable", "desfavorable", "mixto")
QUIEN_PERCEPCION = ("ciudadania", "organizacion", "politico", "columnista", "medio", "partido_propio")


class Percepcion(Auditado):
    """oro.percepcion (contrato 1.3, 3 dic 2026): lo que se dice en un fragmento público de un actor, un
    partido o un gobierno, con su tono y quién lo dice por categoría. Se muestra solo agregada; es lo que se
    publica, nunca encuesta (R10, R11). Sin personas del público (R5): `sobre` es una clave del catálogo de
    actores o de blancos, y la cita y las notas se anonimizan al importar. `cvegeo` nulo = estatal.

    `tono` y `quien` son valores cerrados del prototipo con restricción en la base (no un catálogo en tabla:
    nadie los edita en el panel); `asunto` es texto libre (lista viva)."""

    documento = _fk("entorno.Documento")
    fragmento = _fk("entorno.Fragmento", null=True, blank=True)
    cvegeo = models.TextField(null=True, blank=True)  # noqa: DJ001
    sobre = models.TextField()
    tono = models.TextField()
    quien = models.TextField()
    tema = _fk("entorno.TemaDiscurso")
    asunto = models.TextField()
    cita = models.TextField(blank=True, default="")
    cita_coincide = models.BooleanField(default=False)
    notas = models.TextField(blank=True, default="")
    # Fecha de publicación del documento (para agregar por periodo; R11).
    fecha = models.DateField()
    lote = _fk("entorno.LoteCaptura", null=True, blank=True)
    origen_registro = _fk("plataforma.DomOrigenRegistro", db_column="origen_registro", default="persona")
    vigente = models.BooleanField(default=True)
    # El `percepcion_id` estable del paquete; nulo en lo capturado a mano (el importador no lo toca).
    clave_paquete = models.TextField(null=True, blank=True, unique=True)

    class Meta:
        db_table = 'oro"."percepcion'
        ordering = ["-fecha", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cvegeo__isnull=True) | models.Q(cvegeo__regex=r"^\d{5}$"),
                name="percepcion_cvegeo_municipal_o_estatal",
            ),
            models.CheckConstraint(condition=models.Q(tono__in=TONOS_PERCEPCION), name="percepcion_tono"),
            models.CheckConstraint(condition=models.Q(quien__in=QUIEN_PERCEPCION), name="percepcion_quien"),
            models.CheckConstraint(condition=~models.Q(sobre=""), name="percepcion_con_sobre"),
            models.CheckConstraint(condition=~models.Q(asunto=""), name="percepcion_con_asunto"),
        ]


class RecoleccionCampana(Auditado):
    """campana.recoleccion (sesión 3): ritmo de la recolección del discurso de cada campaña (semanal por
    omisión, lunes 5:00). Las búsquedas son públicas; lo que es de la campaña es cuándo corre. Seguridad por
    fila como toda tabla de campaña (ADR-025)."""

    campana = models.OneToOneField("plataforma.Campana", on_delete=models.CASCADE, related_name="+")
    activa = models.BooleanField(default=True)
    dia_semana = models.SmallIntegerField(default=0, help_text="0 = lunes … 6 = domingo")
    hora = models.TimeField(default=time(5, 0))
    traslape_dias = models.SmallIntegerField(
        default=2, help_text="Días que repite de la corrida anterior (Google News indexa tarde)"
    )
    ultima_corrida = models.DateTimeField(null=True, blank=True)
    ultima_hasta = models.DateField(null=True, blank=True)
    ultima_version = models.ForeignKey(
        "ingesta.Version", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    ultimo_resultado = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'campana"."recoleccion'
        verbose_name = "recolección de discurso (por campaña)"
        verbose_name_plural = "recolección de discurso (por campaña)"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(dia_semana__gte=0, dia_semana__lte=6), name="recoleccion_dia_semana"
            ),
            models.CheckConstraint(
                condition=models.Q(traslape_dias__gte=0, traslape_dias__lte=30), name="recoleccion_traslape"
            ),
        ]
