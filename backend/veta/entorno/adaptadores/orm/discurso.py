"""Tablas del discurso (IC-16): hechos públicos en `oro` y el texto numerado en `plata`.

Capa pública compartida (sin `campana_id`, RF-G-03). Cada fila lleva la versión de bronce de la que salió
(`version`, RT-02, RT-16) y la primera que la trajo. Los hechos no se borran (modelo, convenciones): si un
paquete nuevo ya no trae un registro, queda `vigente = false`; si trae uno corregido, se actualiza por su id
estable y el valor anterior queda en `oro.discurso_cambio` (linaje de las dos versiones).

Las llaves a otros módulos van como llaves foráneas con nombre de modelo (`plataforma.Actor`,
`ingesta.Version`): no se importan sus modelos. El municipio de un hecho se guarda como `cvegeo`
(texto) y se une con el catálogo territorial por esa clave: un hecho puede nombrar un municipio fuera
del estado, que el catálogo no tiene.
"""

from typing import Any

from django.db import models

from veta.entorno.adaptadores.orm.base import Auditado


class Discurso(Auditado):
    """Columnas comunes de los hechos importados."""

    version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")
    primera_version = models.ForeignKey("ingesta.Version", on_delete=models.PROTECT, related_name="+")
    vigente = models.BooleanField(default=True)

    class Meta:
        abstract = True


class CatalogoDiscurso(Auditado):
    """Columnas comunes de los catálogos del discurso (temas, blancos, medios). E10: un valor dado de alta en
    VETA (semilla o panel) no tiene versión de bronce, y el paquete no lo cambia ni lo retira."""

    version = models.ForeignKey(
        "ingesta.Version", on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    primera_version = models.ForeignKey(
        "ingesta.Version", on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    vigente = models.BooleanField(default=True)

    class Meta:
        abstract = True


def _fk(modelo: str, **kwargs: object) -> Any:
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(modelo, on_delete=models.PROTECT, **kwargs)  # type: ignore[arg-type]


# --- catálogos


class TemaDiscurso(CatalogoDiscurso):
    clave = models.TextField(unique=True)
    descripcion = models.TextField()
    # Nombre del ámbito tal como lo trae el paquete (nulo = sin ámbito); se une con oro.ambito por nombre.
    ambito = models.TextField(null=True, blank=True)  # noqa: DJ001

    def __str__(self) -> str:
        return self.clave

    class Meta:
        db_table = 'oro"."tema_discurso'
        ordering = ["clave"]


class Blanco(CatalogoDiscurso):
    clave = models.TextField(unique=True)
    tipo = _fk("plataforma.DomTipoBlanco", db_column="tipo")
    descripcion = models.TextField(blank=True, default="")
    actor = _fk("plataforma.Actor", null=True, blank=True)

    def __str__(self) -> str:
        return self.clave

    class Meta:
        db_table = 'oro"."blanco'
        ordering = ["clave"]


class Medio(CatalogoDiscurso):
    clave = models.TextField(unique=True)
    nombre = models.TextField()
    dominio = models.TextField(null=True, blank=True)  # noqa: DJ001
    metodo = _fk("plataforma.DomMetodoMedio", db_column="metodo", null=True, blank=True)
    lectura_automatica = models.BooleanField(null=True, blank=True)
    # R8: un medio propio nunca cuenta como cobertura independiente.
    es_propio = models.BooleanField(default=False)
    propio_de = _fk("plataforma.Actor", null=True, blank=True)
    # E10: un medio que la recolección encuentra y no está en el catálogo entra «por clasificar» (sin marca
    # de propio) y se avisa; el operador decide en el panel (R8).
    por_clasificar = models.BooleanField(default=False)

    def __str__(self) -> str:
        marcas = ["medio propio"] if self.es_propio else []
        if self.por_clasificar:
            marcas.append("por clasificar")
        return f"{self.nombre} ({', '.join(marcas)})" if marcas else self.nombre

    class Meta:
        db_table = 'oro"."medio'
        ordering = ["clave"]


# --- tabla 1: documentos y su texto


class Documento(Discurso):
    doc_id = models.TextField(unique=True)
    tipo = _fk("plataforma.DomTipoDocumento", db_column="tipo")
    medio = _fk("entorno.Medio")
    formato = _fk("plataforma.DomFormatoDocumento", db_column="formato")
    fecha = models.DateField()
    titulo = models.TextField()
    url = models.TextField(blank=True, default="")
    actor_principal = _fk("plataforma.Actor", null=True, blank=True)
    fecha_dudosa = models.BooleanField(default=False)
    notas = models.TextField(blank=True, default="")
    # E10: el original del que sale (nulo en lo importado del paquete, que no trae su original).
    documento_crudo = models.OneToOneField(
        "entorno.DocumentoCrudo", on_delete=models.PROTECT, null=True, blank=True, related_name="documento"
    )

    class Meta:
        db_table = 'oro"."documento'
        ordering = ["doc_id"]


class DocumentoTexto(Auditado):
    """plata.documento_texto: el texto limpio y ya anonimizado de un documento.

    E2: llega en el paquete (miembro y huella) y apunta a `oro.documento`. E10: sale de la recolección,
    apunta a su original (`bronce.documento_crudo`) y sube a `oro.documento` al entrar a un lote; el ruido y
    las copias de un boletín se quedan aquí. Lleva lo que calculó la depuración (reglas del prototipo).
    """

    documento = models.OneToOneField(
        Documento, on_delete=models.PROTECT, related_name="texto", null=True, blank=True
    )
    documento_crudo = models.OneToOneField(
        "entorno.DocumentoCrudo", on_delete=models.PROTECT, null=True, blank=True, related_name="texto"
    )
    version = _fk("ingesta.Version")
    # Nulos = documento sin texto en el paquete (solo su titular).
    miembro = models.TextField(null=True, blank=True)  # noqa: DJ001
    sha256 = models.TextField(null=True, blank=True)  # noqa: DJ001
    palabras = models.IntegerField()
    # Depuración (E10). Vacíos en lo importado del paquete.
    tipo_pieza = _fk("plataforma.DomTipoPieza", db_column="tipo_pieza", null=True, blank=True)
    # {clave de actor: {"nivel": D-62, "menciones": n o null}}
    relevancia = models.JSONField(default=dict, blank=True)
    grupo_boletin = models.TextField(null=True, blank=True)  # noqa: DJ001
    es_representante = models.BooleanField(default=True)
    copias = models.IntegerField(default=1)
    medios_copia = models.JSONField(default=list, blank=True)
    derivada_de = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="derivadas"
    )
    contencion_derivada = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    lineas_plantilla = models.IntegerField(default=0)
    # Anonimización al ingresar (ADR-033): cuántas personas del público se reemplazaron y las posiciones
    # que el operador debe confirmar (nunca el nombre).
    personas_anonimizadas = models.IntegerField(default=0)
    por_revisar_anonimizacion = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = 'plata"."documento_texto'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(documento__isnull=False) | models.Q(documento_crudo__isnull=False),
                name="documento_texto_con_origen",
            ),
            models.CheckConstraint(condition=models.Q(copias__gte=1), name="documento_texto_copias"),
            models.CheckConstraint(
                condition=models.Q(personas_anonimizadas__gte=0), name="documento_texto_anonimizadas"
            ),
        ]


class Fragmento(Auditado):
    """plata.fragmento: un párrafo o bloque con su localizador; la unidad de la que se cita."""

    documento_texto = models.ForeignKey(DocumentoTexto, on_delete=models.CASCADE, related_name="fragmentos")
    localizador = models.TextField()
    orden = models.IntegerField()
    texto = models.TextField()
    dudoso = models.BooleanField(default=False)

    class Meta:
        db_table = 'plata"."fragmento'
        ordering = ["documento_texto", "orden"]
        constraints = [
            models.UniqueConstraint(
                fields=["documento_texto", "localizador"], name="fragmento_unico_por_documento"
            )
        ]


# --- tabla 2: afirmaciones


class Afirmacion(Discurso):
    afirmacion_id = models.TextField(unique=True)
    lote_id = models.TextField(null=True, blank=True)  # noqa: DJ001  del prototipo; sin llave (E10)
    documento = _fk("entorno.Documento")
    fragmento = _fk("entorno.Fragmento", null=True, blank=True)
    localizador = models.TextField()
    actor = _fk("plataforma.Actor")
    forma = _fk("plataforma.DomFormaAfirmacion", db_column="forma")
    hablante_confianza = _fk("plataforma.DomConfianzaHablante", db_column="hablante_confianza")
    texto = models.TextField()
    tema = _fk("entorno.TemaDiscurso")
    subtema = models.TextField(blank=True, default="")
    tipo = _fk("plataforma.DomTipoAfirmacion", db_column="tipo")
    concrecion = _fk("plataforma.DomConcrecion", db_column="concrecion")
    datos_citados = models.TextField(blank=True, default="")
    estado_verificacion = _fk("plataforma.DomEstadoVerificacion", db_column="estado_verificacion")
    notas = models.TextField(blank=True, default="")
    # R7: lo del asistente del prototipo se marca como importado; las capturas nuevas serán de una persona.
    origen_registro = _fk("plataforma.DomOrigenRegistro", db_column="origen_registro")
    capturado_por = models.BigIntegerField(null=True, blank=True)
    revisado_por = models.BigIntegerField(null=True, blank=True)
    # E10, sesión 2: lote de VETA en que se capturó (las importadas guardan el del prototipo en `lote_id`) y
    # coincidencia de la cita directa con su fragmento exacto (0 a 1; nula en paráfrasis e importadas).
    lote_captura = models.ForeignKey(
        "entorno.LoteCaptura", on_delete=models.PROTECT, null=True, blank=True, related_name="afirmaciones"
    )
    coincidencia_cita = models.DecimalField(max_digits=4, decimal_places=3, null=True, blank=True)

    class Meta:
        db_table = 'oro"."afirmacion'
        ordering = ["afirmacion_id"]


class AfirmacionMunicipio(Auditado):
    afirmacion = models.ForeignKey(Afirmacion, on_delete=models.CASCADE, related_name="municipios")
    cvegeo = models.TextField()

    class Meta:
        db_table = 'oro"."afirmacion_municipio'
        constraints = [
            models.UniqueConstraint(fields=["afirmacion", "cvegeo"], name="afirmacion_municipio_unico")
        ]
        indexes = [models.Index(fields=["cvegeo"], name="afirmacion_municipio_cvegeo")]


class AfirmacionActorMencionado(Auditado):
    afirmacion = models.ForeignKey(Afirmacion, on_delete=models.CASCADE, related_name="mencionados")
    actor = _fk("plataforma.Actor")

    class Meta:
        db_table = 'oro"."afirmacion_actor_mencionado'
        constraints = [
            models.UniqueConstraint(fields=["afirmacion", "actor"], name="afirmacion_mencion_unica")
        ]


class AfirmacionBlanco(Auditado):
    afirmacion = models.ForeignKey(Afirmacion, on_delete=models.CASCADE, related_name="blancos")
    blanco = _fk("entorno.Blanco")

    class Meta:
        db_table = 'oro"."afirmacion_blanco'
        constraints = [
            models.UniqueConstraint(fields=["afirmacion", "blanco"], name="afirmacion_blanco_unico")
        ]


# --- tabla 3: propuestas


class Propuesta(Discurso):
    propuesta_id = models.TextField(unique=True)
    actor = _fk("plataforma.Actor")
    tema = _fk("entorno.TemaDiscurso")
    descripcion_corta = models.TextField()
    concrecion = _fk("plataforma.DomConcrecion", db_column="concrecion")
    notas = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."propuesta'
        ordering = ["propuesta_id"]


class PropuestaAfirmacion(Auditado):
    propuesta = models.ForeignKey(Propuesta, on_delete=models.CASCADE, related_name="afirmaciones")
    afirmacion = models.ForeignKey(Afirmacion, on_delete=models.CASCADE, related_name="propuestas")

    class Meta:
        db_table = 'oro"."propuesta_afirmacion'
        constraints = [
            models.UniqueConstraint(fields=["propuesta", "afirmacion"], name="propuesta_afirmacion_unica")
        ]


class PropuestaMunicipio(Auditado):
    propuesta = models.ForeignKey(Propuesta, on_delete=models.CASCADE, related_name="municipios")
    cvegeo = models.TextField()

    class Meta:
        db_table = 'oro"."propuesta_municipio'
        constraints = [
            models.UniqueConstraint(fields=["propuesta", "cvegeo"], name="propuesta_municipio_unico")
        ]


# --- tabla 4: cifras citadas


class CifraCitada(Discurso):
    cifra_id = models.TextField(unique=True)
    afirmacion = _fk("entorno.Afirmacion")
    indicador_texto = models.TextField()
    valor = models.DecimalField(max_digits=24, decimal_places=6)
    # Rango «a-b» de la cifra: `valor` es el extremo bajo y `valor_maximo` el alto.
    valor_maximo = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    unidad = models.TextField()
    periodo_referido = models.TextField(null=True, blank=True)  # noqa: DJ001
    fuente_que_cita = models.TextField(null=True, blank=True)  # noqa: DJ001
    fuente_oficial_comparable = models.TextField(null=True, blank=True)  # noqa: DJ001
    valor_oficial = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    estado = _fk("plataforma.DomEstadoCifra", db_column="estado")
    notas = models.TextField(blank=True, default="")
    # E8: liga con el dato oficial (RF-M3-14). El paquete no trae estas columnas y nunca las toca; si VETA o
    # una persona fijaron el estado (`estado_origen` distinto de `paquete`), el paquete tampoco cambia el
    # estado, el valor oficial ni la fuente comparable.
    indicador = _fk("territorial.Indicador", null=True, blank=True)
    indicador_valor = _fk("territorial.IndicadorValor", null=True, blank=True)  # cuando es un solo valor
    territorio = models.TextField(null=True, blank=True)  # noqa: DJ001  cvegeo del dato citado
    periodo_inicio = models.DateField(null=True, blank=True)
    periodo_fin = models.DateField(null=True, blank=True)
    motivo = _fk("plataforma.DomMotivoNoComparable", db_column="motivo", null=True, blank=True)
    estado_origen = _fk("plataforma.DomOrigenEstadoCifra", db_column="estado_origen", default="paquete")
    # Rastro del cotejo: valores oficiales usados, periodo, tolerancia, marcas y diferencia relativa.
    cotejo = models.JSONField(default=dict, blank=True)
    # 8 dic 2026: el párrafo que contiene la cifra (el de su afirmación, uno vecino u otro del documento) y
    # cómo se encontró; es el que se cita como su respaldo. Nulo si no aparece o el documento no trae texto.
    localizador = models.TextField(null=True, blank=True)  # noqa: DJ001
    ubicacion = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        db_table = 'oro"."cifra_citada'
        ordering = ["cifra_id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ubicacion__isnull=True)
                | models.Q(ubicacion__in=["afirmacion", "vecino", "documento", "no_aparece", "sin_texto"]),
                name="cifra_ubicacion_valida",
            )
        ]


# --- tabla 5: encuestas publicadas por terceros (VETA no hace encuestas propias, R10)


class Encuesta(Discurso):
    encuesta_id = models.TextField(unique=True)
    casa = models.TextField()
    cliente = models.TextField(null=True, blank=True)  # noqa: DJ001  quien la pagó
    levantamiento_inicio = models.DateField(null=True, blank=True)
    levantamiento_fin = models.DateField(null=True, blank=True)
    muestra = models.IntegerField(null=True, blank=True)
    metodo = _fk("plataforma.DomMetodoEncuesta", db_column="metodo", null=True, blank=True)
    margen_error = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)  # puntos
    registrada_ante = _fk("plataforma.DomRegistradaAnte", db_column="registrada_ante")
    metodologia_publica = models.BooleanField()
    fuente_primaria_url = models.TextField(null=True, blank=True)  # noqa: DJ001
    # La nota del medio que la difundió (o la fuente primaria, si es un documento del paquete).
    documento = _fk("entorno.Documento", null=True, blank=True)
    notas = models.TextField(blank=True, default="")
    # E8 (RF-M3-08): se captura; el paquete no lo trae y no lo toca. La confiabilidad no se califica (decisión
    # del usuario del 9 nov 2026): la ficha muestra los hechos.
    coincide_medio = _fk(
        "plataforma.DomCoincidenciaMedio", db_column="coincide_medio", default="por_verificar"
    )
    # E8, sesión 4: el registro ante la autoridad se confirma a mano (el sitio del IEEZ no se automatiza) con
    # su evidencia; si lo anotó VETA (`registro_origen = veta`), un paquete nuevo no lo cambia.
    registro_evidencia = models.TextField(blank=True, default="")
    registro_origen = models.TextField(default="paquete")
    # El estudio en PDF (M-05, IC-05): el original en bronce por su huella; su texto se lee por página.
    estudio_nombre = models.TextField(blank=True, default="")
    estudio_ruta = models.TextField(null=True, blank=True)  # noqa: DJ001
    estudio_sha256 = models.TextField(null=True, blank=True)  # noqa: DJ001
    estudio_paginas = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = 'oro"."encuesta'
        ordering = ["encuesta_id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(registro_origen__in=["paquete", "veta"]), name="encuesta_registro_origen"
            ),
            models.CheckConstraint(
                condition=~models.Q(registrada_ante__in=["ieez", "ine"])
                | ~models.Q(registro_origen="veta")
                | ~models.Q(registro_evidencia=""),
                name="encuesta_registro_con_evidencia",
            ),
            models.CheckConstraint(
                condition=models.Q(estudio_sha256__isnull=True)
                | models.Q(estudio_sha256__regex=r"^[0-9a-f]{64}$"),
                name="encuesta_estudio_sha256",
            ),
        ]


class EncuestaResultado(Discurso):
    resultado_id = models.TextField(unique=True)
    encuesta = models.ForeignKey(Encuesta, on_delete=models.PROTECT, related_name="resultados")
    escenario = models.TextField()
    actor = _fk("plataforma.Actor")  # de cualquier tipo: contendiente, referente, partido u opción
    metrica = _fk("plataforma.DomMetricaEncuesta", db_column="metrica")
    valor = models.DecimalField(max_digits=12, decimal_places=4)  # 0 a 100; el saldo publicado, de -100 a 100
    nota = models.TextField(blank=True, default="")
    # E8, sesión 4 (IC-05): página del estudio en PDF de la que sale el número (captura en VETA).
    pagina = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = 'oro"."encuesta_resultado'
        ordering = ["resultado_id"]
        indexes = [models.Index(fields=["encuesta", "escenario"], name="resultado_encuesta_escenario")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(pagina__isnull=True) | models.Q(pagina__gte=1), name="resultado_pagina"
            )
        ]


# --- tabla 7: trayectoria


class Trayectoria(Discurso):
    registro_id = models.TextField(unique=True)
    actor = _fk("plataforma.Actor")
    fecha = models.DateField()
    tipo = _fk("plataforma.DomTipoTrayectoria", db_column="tipo")
    descripcion = models.TextField()
    autoria = _fk("plataforma.DomAutoria", db_column="autoria", null=True, blank=True)
    resultado = models.TextField(null=True, blank=True)  # noqa: DJ001
    sentido_voto = _fk("plataforma.DomSentidoVoto", db_column="sentido_voto", null=True, blank=True)
    # E8: una pista sacada de una nota o un video entra «por verificar fuente» y sin URL; solo cuenta como
    # trayectoria oficial cuando alguien le pone la fuente oficial (RF-M3-16).
    fuente_oficial_url = models.TextField(null=True, blank=True)  # noqa: DJ001
    estado_verificacion = _fk(
        "plataforma.DomEstadoVerificacion", db_column="estado_verificacion", default="verificado"
    )
    notas = models.TextField(blank=True, default="")
    # Contrato 1.4: qué tan precisa es la fecha (dia, mes, anio) y el tema tal como lo clasifica la fuente
    # oficial (etiquetas separadas por «;»; VETA las traduce con `catalogos/discurso/temas_fuente.csv`).
    fecha_precision = models.TextField(default="dia")
    tema_fuente = models.TextField(blank=True, default="")

    class Meta:
        db_table = 'oro"."trayectoria'
        ordering = ["fecha", "registro_id"]
        indexes = [models.Index(fields=["actor", "fecha"], name="trayectoria_actor_fecha")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fecha_precision__in=("dia", "mes", "anio")),
                name="trayectoria_fecha_precision",
            ),
            models.CheckConstraint(
                condition=~models.Q(estado_verificacion="verificado")
                | (models.Q(fuente_oficial_url__isnull=False) & ~models.Q(fuente_oficial_url="")),
                name="trayectoria_verificada_con_fuente",
            ),
        ]


class TrayectoriaAfirmacion(Auditado):
    trayectoria = models.ForeignKey(Trayectoria, on_delete=models.CASCADE, related_name="afirmaciones")
    afirmacion = models.ForeignKey(Afirmacion, on_delete=models.CASCADE, related_name="trayectorias")
    # E8 (RF-M3-14, punto 3): lo marca el operador; «contradice» alimenta la consistencia contra el registro.
    relacion = _fk("plataforma.DomRelacionTrayectoria", db_column="relacion", default="relacionada")

    class Meta:
        db_table = 'oro"."trayectoria_afirmacion'
        constraints = [
            models.UniqueConstraint(fields=["trayectoria", "afirmacion"], name="trayectoria_afirmacion_unica")
        ]


# --- linaje de los cambios


class DiscursoCambio(Auditado):
    """Lo que cambió un paquete nuevo en un registro que ya existía: el valor anterior y el nuevo, con
    la versión que lo trajo. Así se conserva el linaje de las dos versiones (criterio de E2)."""

    tabla = models.TextField()
    clave = models.TextField()
    version = _fk("ingesta.Version")
    antes = models.JSONField()
    despues = models.JSONField()

    class Meta:
        db_table = 'oro"."discurso_cambio'
        ordering = ["-id"]
        indexes = [models.Index(fields=["tabla", "clave"], name="discurso_cambio_registro")]
