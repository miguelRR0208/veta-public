"""Repositorio del motor de hallazgos (implementa `RepositorioMotor`, E5).

Lee por SQL lo que las reglas necesitan sin importar a otros módulos (frontera de ADR-012): los valores de
`lectura.indicador_territorio` de los indicadores que marcó la campaña (`campana.indicador_necesidad`), y las
afirmaciones, propuestas y cifras citadas de `oro`, y los datos citables revisados. E11 (sesión 3): la
cobertura contra prioridad y la demanda con su cruce llegan por la capa de aplicación de gira; de aquí solo
salen los ids de su evidencia. Escribe solo en las
tablas de hallazgos, dentro del
contexto de seguridad de la campaña (RLS forzada) y con un candado por campaña, para que dos corridas a la
vez no numeren el mismo `r-nnnnn`.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import F

from veta.compartido.cifras import frase_cifra
from veta.entorno.aplicacion import consultas_verificacion, conversacion
from veta.gira.aplicacion import consultas as consultas_gira
from veta.hallazgos.aplicacion.motor import Conversacion
from veta.hallazgos.dominio.conversacion import AlertaConversacion, AtaqueDiscurso
from veta.hallazgos.dominio.encuestas import IntencionEncuesta
from veta.hallazgos.dominio.escucha import AfirmacionOtro, Escucha, PercepcionEscucha, SenalEscucha
from veta.hallazgos.dominio.gira import CoincidenciaLeida, DemandaLeida, GiraCandidato, PrioritarioSinVisita
from veta.hallazgos.dominio.hallazgo import Evidencia, Plan, Vigente, calcular_huella
from veta.hallazgos.dominio.motor import (
    ESTADOS_INCONSISTENTES,
    AfirmacionDiscurso,
    Antecedente,
    CifraDiscurso,
    Contendiente,
    DatoCitableRevisado,
    DiferenciaEncuesta,
    Discurso,
    PropuestaDiscurso,
    TemaDiscurso,
    ValorMunicipal,
)
from veta.plataforma.aplicacion import catalogo_actores, configuracion

from .hallazgo import Hallazgo, HallazgoActor, HallazgoEvidencia, HallazgoMunicipio, HallazgoTema

CANDADO = (
    42_005  # primer número del candado de PostgreSQL de las corridas del motor (el segundo es la campaña)
)
PREFIJO = "r-"

VALORES_SQL = """
WITH ultimo AS (
    SELECT it.indicador_id, max(it.periodo_inicio) AS inicio
    FROM lectura.indicador_territorio it
    JOIN campana.indicador_necesidad n ON n.indicador_id = it.indicador_id AND n.campana_id = %s
    WHERE it.nivel = 'municipio' AND left(it.cvegeo, 2) = %s AND it.valor IS NOT NULL
    GROUP BY it.indicador_id
)
SELECT it.valor_id, i.clave, i.nombre, i.unidad, i.sentido, it.cvegeo, t.nombre, it.periodo_etiqueta,
       it.valor, it.valor_estatal, est.valor_id, it.lugar_estatal, it.total_lugares, it.cv,
       coalesce(it.marcas, '{}'), it.fuente, it.conjunto, ant.id, it.valor_anterior, it.periodo_anterior
FROM lectura.indicador_territorio it
JOIN ultimo u ON u.indicador_id = it.indicador_id AND u.inicio = it.periodo_inicio
JOIN oro.indicador i ON i.id = it.indicador_id
JOIN oro.territorio t ON t.id = it.territorio_id
LEFT JOIN lectura.indicador_territorio est
       ON est.indicador_id = it.indicador_id AND est.cvegeo = left(it.cvegeo, 2)
      AND est.periodo_etiqueta = it.periodo_etiqueta AND est.metodologia_id = it.metodologia_id
LEFT JOIN oro.indicador_valor ant
       ON ant.indicador_id = it.indicador_id AND ant.territorio_id = it.territorio_id
      AND ant.metodologia_id = it.metodologia_id AND ant.periodo_etiqueta = it.periodo_anterior
WHERE it.nivel = 'municipio' AND left(it.cvegeo, 2) = %s AND it.valor IS NOT NULL
ORDER BY i.clave, it.lugar_estatal, it.cvegeo
"""

CITABLES_SQL = """
SELECT dc.id, dc.tema_id, t.cvegeo, t.nombre, dc.frase, it.valor_id, ant.id, i.nombre, i.unidad, it.valor,
       it.periodo_etiqueta, it.fuente, it.conjunto, ant.valor, ant.periodo_etiqueta, it.cv,
       coalesce(it.marcas, '{}')
FROM oro.dato_citable dc
JOIN lectura.indicador_territorio it ON it.valor_id = dc.indicador_valor_id
JOIN oro.indicador i ON i.id = it.indicador_id
JOIN oro.territorio t ON t.id = dc.territorio_id
LEFT JOIN oro.indicador_valor ant ON ant.id = dc.indicador_valor_anterior_id
WHERE dc.vigente AND dc.revisado_en IS NOT NULL AND left(t.cvegeo, 2) = %s
ORDER BY dc.tema_id, t.cvegeo
"""

# E9, sesión 3: tipo, concreción y si ya está en una propuesta vigente («por consolidar» si no), y solo
# documentos vigentes (mismo criterio que las menciones de entorno).
AFIRMACIONES_SQL = """
SELECT a.id, a.afirmacion_id, a.actor_id, a.tema_id, a.documento_id, d.fecha, m.es_propio,
       a.estado_verificacion = 'verificado', a.tipo, a.concrecion,
       EXISTS (SELECT 1 FROM oro.propuesta_afirmacion pa JOIN oro.propuesta p ON p.id = pa.propuesta_id
               WHERE pa.afirmacion_id = a.id AND p.vigente),
       a.texto,
       ARRAY(SELECT am.cvegeo FROM oro.afirmacion_municipio am
             WHERE am.afirmacion_id = a.id ORDER BY am.cvegeo),
       coalesce(a.subtema, '')
FROM oro.afirmacion a
JOIN oro.documento d ON d.id = a.documento_id
JOIN oro.medio m ON m.id = d.medio_id
WHERE a.vigente AND d.vigente AND a.actor_id = ANY(%s)
ORDER BY a.afirmacion_id
"""

# 9 dic 2026 (escucha social, R-01): lo que dicen de cada tema quienes no son contendientes de la campaña (el
# gobernador, la presidenta, dirigentes), para decir «fuera de los contendientes, habla de ello …».
OTROS_SQL = """
SELECT a.id, a.afirmacion_id, ac.nombre, t.clave, a.texto, d.fecha, coalesce(a.subtema, '')
FROM oro.afirmacion a
JOIN oro.actor ac ON ac.id = a.actor_id
JOIN oro.tema_discurso t ON t.id = a.tema_id
JOIN oro.documento d ON d.id = a.documento_id
WHERE a.vigente AND d.vigente AND d.fecha IS NOT NULL AND NOT (a.actor_id = ANY(%s))
ORDER BY a.afirmacion_id
"""

PROPUESTAS_SQL = """
SELECT p.id, p.propuesta_id, p.actor_id, p.tema_id, max(d.fecha),
       coalesce(bool_and(a.estado_verificacion = 'verificado'), false), p.concrecion, min(d.fecha),
       p.descripcion_corta
FROM oro.propuesta p
LEFT JOIN oro.propuesta_afirmacion pa ON pa.propuesta_id = p.id
LEFT JOIN oro.afirmacion a ON a.id = pa.afirmacion_id AND a.vigente
LEFT JOIN oro.documento d ON d.id = a.documento_id
WHERE p.vigente AND p.actor_id = ANY(%s)
GROUP BY p.id, p.propuesta_id, p.actor_id, p.tema_id, p.concrecion, p.descripcion_corta
ORDER BY p.propuesta_id
"""

# 8 dic 2026: iniciativas y puntos de acuerdo de la trayectoria ligados a una afirmación del tema (la primera
# fecha en que un actor trató el tema en su registro oficial: la línea de tiempo de la tarjeta).
ANTECEDENTES_SQL = """
SELECT DISTINCT t.actor_id, a.tema_id, t.fecha, t.registro_id
FROM oro.trayectoria t
JOIN oro.trayectoria_afirmacion ta ON ta.trayectoria_id = t.id
JOIN oro.afirmacion a ON a.id = ta.afirmacion_id
WHERE t.vigente AND a.vigente AND t.fecha IS NOT NULL AND t.actor_id = ANY(%s)
  AND t.tipo IN ('iniciativa', 'punto_acuerdo')
ORDER BY t.registro_id
"""

CIFRAS_SQL = """
SELECT c.id, c.cifra_id, a.actor_id, c.indicador_texto, c.valor, c.valor_maximo, c.unidad, c.valor_oficial,
       c.fuente_oficial_comparable, c.estado, d.fecha, a.estado_verificacion = 'verificado',
       c.periodo_referido
FROM oro.cifra_citada c
JOIN oro.afirmacion a ON a.id = c.afirmacion_id
JOIN oro.documento d ON d.id = a.documento_id
WHERE c.vigente AND a.actor_id = ANY(%s) AND c.estado = ANY(%s)
ORDER BY c.cifra_id
"""


# E11, sesión 3: evidencia de `prioritario_sin_atencion` (decisión 19). Afirmaciones vigentes del candidato
# que nombran el municipio en la ventana (las mismas que cuenta la cobertura) y su última visita de todo lo
# registrado (encabeza o acompaña, como la cobertura).
MENCIONES_GIRA_SQL = """
SELECT DISTINCT am.cvegeo, a.id, a.afirmacion_id
FROM oro.afirmacion a
JOIN oro.afirmacion_municipio am ON am.afirmacion_id = a.id
JOIN oro.documento d ON d.id = a.documento_id
WHERE a.vigente AND a.actor_id = %s AND am.cvegeo = ANY(%s) AND d.fecha BETWEEN %s AND %s
ORDER BY am.cvegeo, a.afirmacion_id
"""

ULTIMA_VISITA_SQL = """
SELECT DISTINCT ON (e.cvegeo) e.cvegeo, e.id, e.evento_id
FROM oro.evento e
WHERE e.vigente AND e.cvegeo = ANY(%s)
  AND (e.actor_id = %s
       OR EXISTS (SELECT 1 FROM oro.evento_actor ea WHERE ea.evento_id = e.id AND ea.actor_id = %s))
ORDER BY e.cvegeo, e.fecha DESC, e.id DESC
"""

# E11, sesión 3: evidencia de `coincidencia_demanda` (decisión 18). Las señales vigentes del tema en el
# municipio y el periodo, de documentos vigentes que no son de medio propio (como
# `lectura.demanda_municipio`).
SENALES_SQL = """
SELECT dc.id
FROM oro.demanda_ciudadana dc
JOIN oro.documento d ON d.id = dc.documento_id AND d.vigente
JOIN oro.medio m ON m.id = d.medio_id
JOIN oro.tema_discurso t ON t.id = dc.tema_id
WHERE dc.vigente AND NOT m.es_propio AND dc.cvegeo = %s AND t.clave = %s
  AND (%s::date IS NULL OR dc.fecha >= %s::date) AND dc.fecha <= %s
ORDER BY dc.id
"""

VALOR_DEMANDA_SQL = """
SELECT it.valor_id, i.unidad, it.fuente, it.conjunto
FROM lectura.indicador_territorio it
JOIN oro.indicador i ON i.id = it.indicador_id
WHERE i.clave = %s AND it.cvegeo = %s AND it.nivel = 'municipio' AND it.periodo_etiqueta = %s
ORDER BY it.periodo_inicio DESC NULLS LAST
LIMIT 1
"""


def _decimal(valor: object) -> Decimal:
    return Decimal(str(valor))


def _filas(sql: str, parametros: Sequence[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as c:
        c.execute(sql, list(parametros))
        return list(c.fetchall())


def ultimo_numero(campana_id: int, prefijo: str) -> int:
    """El último número de los ids `<prefijo>nnnnn` de la campaña (r- reglas, p- personas)."""
    [(numero,)] = _filas(
        "SELECT coalesce(max(substr(hallazgo_id, 3)::int), 0) FROM campana.hallazgo "
        "WHERE campana_id = %s AND left(hallazgo_id, 2) = %s AND substr(hallazgo_id, 3) ~ '^[0-9]+$'",
        [campana_id, prefijo],
    )
    return int(numero)


class RepositorioMotorOrm:
    def valores_municipales(self, campana_id: int, cve_ent: str) -> list[ValorMunicipal]:
        return [
            ValorMunicipal(
                valor_id=f[0],
                indicador_clave=f[1],
                indicador=f[2],
                unidad=f[3],
                sentido=f[4],
                cvegeo=f[5],
                municipio=f[6],
                periodo=f[7],
                valor=Decimal(f[8]),
                valor_estatal=None if f[9] is None else Decimal(f[9]),
                estatal_id=f[10],
                lugar=f[11],
                total=f[12],
                cv=None if f[13] is None else Decimal(f[13]),
                marcas=tuple(f[14]),
                fuente=f"{f[15]}, {f[16]}",
                anterior_id=f[17],
                valor_anterior=None if f[18] is None else Decimal(f[18]),
                periodo_anterior=f[19],
            )
            for f in _filas(VALORES_SQL, [campana_id, cve_ent, cve_ent])
        ]

    def datos_citables(self, cve_ent: str) -> list[DatoCitableRevisado]:
        datos = []
        for f in _filas(CITABLES_SQL, [cve_ent]):
            anterior = None if f[6] is None or f[13] is None else (Decimal(f[13]), f[14])
            _, valores = frase_cifra(
                territorio=f[3],
                indicador=f[7],
                unidad=f[8],
                valor=Decimal(f[9]),
                periodo=f[10],
                fuente=f"{f[11]}, {f[12]}",
                anterior=anterior,
            )
            datos.append(
                DatoCitableRevisado(
                    dato_id=f[0],
                    tema_id=f[1],
                    cvegeo=f[2],
                    frase=f[4],
                    valores=valores,
                    valor_id=f[5],
                    anterior_id=f[6] if anterior else None,
                    indicador=f[7],
                    cv=None if f[15] is None else Decimal(f[15]),
                    marcas=tuple(f[16]),
                )
            )
        return datos

    def discurso(self, contendientes: Sequence[int], candidato: int | None) -> Discurso:
        ids = list(contendientes)
        nombres = dict(_filas("SELECT id, nombre FROM oro.actor WHERE id = ANY(%s)", [ids]))
        temas = _filas(
            "SELECT id, clave, descripcion, coalesce(ambito, '') <> '' FROM oro.tema_discurso "
            "WHERE vigente ORDER BY clave",
            [],
        )
        return Discurso(
            contendientes=tuple(Contendiente(i, nombres[i], i == candidato) for i in ids if i in nombres),
            temas=tuple(TemaDiscurso(*f) for f in temas),
            afirmaciones=tuple(
                replace(AfirmacionDiscurso(*f[:-2]), municipios=tuple(f[-2]), subtema=f[-1])
                for f in _filas(AFIRMACIONES_SQL, [ids])
            ),
            propuestas=tuple(PropuestaDiscurso(*f) for f in _filas(PROPUESTAS_SQL, [ids])),
            cifras=tuple(CifraDiscurso(*f) for f in _filas(CIFRAS_SQL, [ids, list(ESTADOS_INCONSISTENTES)])),
            diferencias=_diferencias(ids),
            antecedentes=tuple(Antecedente(*f) for f in _filas(ANTECEDENTES_SQL, [ids])),
        )

    def concreciones(self) -> dict[str, tuple[int, str]]:
        filas = _filas("SELECT clave, orden, nombre FROM oro.dom_concrecion WHERE activo", [])
        return {clave: (orden, nombre) for clave, orden, nombre in filas}

    def conversacion(self, campana_id: int, hoy: date) -> Conversacion:
        """Por la capa de aplicación de entorno (ADR-039): las alertas de la última semana cerrada y los
        ataques; aquí solo se traducen claves a ids y nombres."""
        ctx = conversacion.contexto(campana_id)
        leidas = conversacion.alertas(ctx, hoy=hoy)
        leidos = conversacion.ataques()
        claves = {k for a in leidas.alertas for k in a.claves} | {m.clave for m in leidos.ataques}
        afirmaciones = {
            k: (i, bool(v))
            for i, k, v in _filas(
                "SELECT id, afirmacion_id, estado_verificacion = 'verificado' FROM oro.afirmacion "
                "WHERE vigente AND afirmacion_id = ANY(%s)",
                [sorted(claves)],
            )
        }
        catalogo = catalogo_actores.catalogo()
        actores = {a.clave: a.id for a in catalogo.values()}
        temas = {k: (i, n) for i, k, n in _filas("SELECT id, clave, descripcion FROM oro.tema_discurso", [])}
        municipios = dict(_filas("SELECT cvegeo, nombre FROM oro.territorio WHERE nivel = 'municipio'", []))
        blancos = {
            k: (n or d or k, a)
            for k, d, a, n in _filas(
                "SELECT b.clave, b.descripcion, b.actor_id, ac.nombre FROM oro.blanco b "
                "LEFT JOIN oro.actor ac ON ac.id = b.actor_id",
                [],
            )
        }
        regla = leidas.regla
        alertas = []
        for x in leidas.alertas:
            es_tema = x.dimension == "tema"
            actor_id = None if es_tema else actores.get(x.sujeto)
            tema_id, tema = temas.get(x.sujeto, (None, x.sujeto)) if es_tema else (None, "")
            alertas.append(
                AlertaConversacion(
                    alcance=x.alcance, dimension=x.dimension, sujeto=x.sujeto,
                    nombre=tema if es_tema else ctx.nombres.get(x.sujeto, x.sujeto),
                    actor_id=actor_id, tema_id=tema_id, cvegeo=x.cvegeo,
                    municipio=municipios.get(x.cvegeo) if x.cvegeo else None,
                    inicio=x.inicio, fin=x.fin, semanas=1 if x.cvegeo is None else regla.semanas_municipio,
                    conteo=x.conteo, previos=x.previos, promedio=x.promedio, umbral=x.umbral,
                    minimo=regla.minimo, medio_propio=x.medio_propio,
                    afirmaciones=tuple((afirmaciones[k][0], k) for k in x.claves if k in afirmaciones),
                    documentos=len(x.documentos),
                )
            )  # fmt: skip
        ataques = [
            AtaqueDiscurso(
                afirmacion_id=afirmaciones[m.clave][0], clave=m.clave, actor_id=actores[m.actor],
                blanco=b, blanco_nombre=blancos.get(b, (b, None))[0], fecha=m.fecha,
                medio_propio=m.medio_propio, verificada=afirmaciones[m.clave][1],
                blanco_actor_id=blancos.get(b, (b, None))[1],
            )
            for m in leidos.ataques
            if m.clave in afirmaciones and m.actor in actores
            for b in m.blancos
        ]  # fmt: skip
        return Conversacion(
            semana=leidas.semana,
            alertas=tuple(a for a in alertas if a.afirmaciones),
            ataques=tuple(ataques),
            datos_desde={actores[k]: f for k, f in leidos.comienzos.items() if k in actores},
        )

    def gira(self, campana_id: int, hoy: date) -> GiraCandidato | None:
        cfg = configuracion.campana(campana_id)
        c = consultas_gira.cobertura_contra_prioridad(campana_id, None, hoy)
        if cfg is None or cfg.candidato_actor_id is None or c is None or c.base is None:
            return None
        candidato = cfg.candidato_actor_id
        peso = configuracion.vigentes(campana_id).parametros.peso_atencion
        filas = {f.cvegeo: f for f in c.filas}
        sin_visita = c.prioritarios_sin_visita
        cvegeos = [x.cvegeo for x in sin_visita]
        necesidad: dict[str, list[Evidencia]] = {}
        for v in self.valores_municipales(campana_id, cfg.cve_ent):
            if v.cvegeo in cvegeos:
                necesidad.setdefault(v.cvegeo, []).append(
                    Evidencia("indicador_valor", v.valor_id, str(v.valor_id))
                )
        menciones: dict[str, list[Evidencia]] = {}
        for cvegeo, id_, clave in _filas(
            MENCIONES_GIRA_SQL, [candidato, cvegeos, c.base.periodo_inicio, c.base.periodo_fin]
        ):
            menciones.setdefault(cvegeo, []).append(Evidencia("afirmacion", id_, clave))
        ultima = {
            cvegeo: Evidencia("evento", id_, clave)
            for cvegeo, id_, clave in _filas(ULTIMA_VISITA_SQL, [cvegeos, candidato, candidato])
        }
        prioritarios = []
        for x in sin_visita:
            fila = filas.get(x.cvegeo)
            hechos = fila.fila.hechos if fila and fila.fila else None
            evidencia = [*necesidad.get(x.cvegeo, []), *menciones.get(x.cvegeo, [])]
            if x.cvegeo in ultima:
                evidencia.append(ultima[x.cvegeo])
            prioritarios.append(
                PrioritarioSinVisita(
                    lugar=x.lugar,
                    cvegeo=x.cvegeo,
                    municipio=c.nombres.get(x.cvegeo, x.cvegeo),
                    clasificacion=x.clasificacion or "ignorado",
                    indice=_decimal(x.indice),
                    aporte_atencion=None
                    if x.deficit_atencion is None
                    else _decimal(x.deficit_atencion) * peso,
                    menciones=hechos.menciones if hechos else 0,
                    documentos=hechos.documentos if hechos else 0,
                    ultima_visita=x.ultima_visita_historica,
                    ultima_es_publicacion=x.ultima_visita_es_publicacion,
                    evidencia=tuple(evidencia),
                )
            )
        return GiraCandidato(
            candidato_id=candidato,
            candidato=c.actor.nombre,
            inicio=c.base.periodo_inicio,
            fin=c.base.periodo_fin,
            documentos_base=c.base.documentos,
            minimo=c.base.minimo,
            suficiente=c.base.suficiente,
            con_indice=sum(1 for f in c.filas if f.indice is not None),
            prioritarios_n=c.prioritarios_n,
            prioritarios=tuple(prioritarios),
        )

    def demanda(self, campana_id: int, hoy: date) -> DemandaLeida | None:
        d = consultas_gira.demanda_estatal(None, hoy, campana_id)
        if d.cruce is None:
            return None
        temas = {k: i for i, k in _filas("SELECT id, clave FROM oro.tema_discurso", [])}
        coincidencias = []
        for cruce in d.cruce:
            ind = cruce.indicador
            for f in cruce.filas:
                if not f.coincide or f.valor is None or ind.periodo is None or f.tema not in temas:
                    continue
                valor = _filas(VALOR_DEMANDA_SQL, [ind.indicador, f.cvegeo, ind.periodo])
                if not valor:
                    continue
                valor_id, unidad, fuente, conjunto = valor[0]
                senales = tuple(
                    s for (s,) in _filas(SENALES_SQL, [f.cvegeo, f.tema, d.desde, d.desde, d.hasta])
                )
                coincidencias.append(
                    CoincidenciaLeida(
                        cvegeo=f.cvegeo,
                        municipio=d.nombres_municipios.get(f.cvegeo, f.cvegeo),
                        tema_id=temas[f.tema],
                        tema=f.tema,
                        tema_nombre=d.nombres_temas.get(f.tema, f.tema),
                        indicador_clave=ind.indicador,
                        indicador=ind.nombre,
                        unidad=unidad,
                        periodo=ind.periodo,
                        fuente=f"{fuente}, {conjunto}",
                        valor=Decimal(f.valor.numerator) / Decimal(f.valor.denominator),
                        valor_id=valor_id,
                        documentos=f.documentos,
                        independientes=f.documentos - f.en_medio_propio,
                        senales=senales,
                    )
                )
        return DemandaLeida(d.meses, d.desde, d.hasta, d.minimo_documentos, tuple(coincidencias))

    def intenciones(self, contendientes: Sequence[int]) -> list[IntencionEncuesta]:
        return _intenciones(contendientes)

    def escucha(self, campana_id: int, hoy: date, contendientes: Sequence[int]) -> Escucha | None:
        """Señales, percepción y lo que dicen quienes no compiten (9 dic 2026, reglas de escucha social)."""
        e = consultas_gira.escucha_para_hallazgos(hoy, campana_id)
        if not e.senales and not e.percepciones:
            return None
        actores = dict(_filas("SELECT clave, id FROM oro.actor", []))
        return Escucha(
            meses=e.meses,
            desde=e.desde,
            hasta=e.hasta,
            senales=tuple(
                SenalEscucha(
                    id=x.id,
                    cvegeo=x.cvegeo,
                    municipio=e.nombres_municipios.get(x.cvegeo, x.cvegeo),
                    tema=x.tema,
                    asunto=x.asunto,
                    asunto_clave=consultas_gira.clave_de_asunto(x.asunto),
                    formulada_por=x.formulada_por,
                    fecha=x.fecha,
                    fuente=consultas_gira.fuente_de_senal(x),
                )
                for x in e.senales
            ),
            percepciones=tuple(
                PercepcionEscucha(
                    id=x.id, actor_id=actores[x.sobre], tono=x.tono, quien=x.quien, fecha=x.fecha
                )
                for x in e.percepciones
                if x.sobre in actores
            ),
            otros=tuple(AfirmacionOtro(*f) for f in _filas(OTROS_SQL, [list(contendientes)])),
        )

    def ultimos(self, campana_id: int) -> dict[str, Vigente]:
        filas = (
            # El último de cada clave: el vigente si lo hay (una corrección o un sustituto heredan la
            # clave) y, si no, el más reciente.
            Hallazgo.objects.filter(campana_id=campana_id, clave_regla__isnull=False)
            .order_by("clave_regla", F("caducado_en").asc(nulls_first=True), "-id")
            .values_list(
                "clave_regla",
                "id",
                "tipo_id",
                "oracion",
                "confianza_id",
                "comparable",
                "marcas",
                "estado_id",
                "caducado_en",
                "huella_regla",
            )
        )
        ultimos: dict[str, Vigente] = {}
        for clave, id_, tipo, oracion, confianza, comparable, marcas, estado, caducado_en, guardada in filas:
            if clave is not None and clave not in ultimos:
                huella = guardada or calcular_huella(tipo, oracion, confianza, comparable, marcas or ())
                ultimos[clave] = Vigente(id_, huella, estado, caducado=caducado_en is not None)
        return ultimos

    @transaction.atomic
    def guardar(self, campana_id: int, plan: Plan, ahora: datetime) -> None:
        with connection.cursor() as c:
            c.execute("SELECT pg_advisory_xact_lock(%s, %s)", [CANDADO, campana_id])
        self.caducar(campana_id, plan.caducar, ahora)
        for hallazgo_pk, h in plan.confirmar:
            Hallazgo.objects.filter(campana_id=campana_id, pk=hallazgo_pk, caducado_en__isnull=True).update(
                datos=dict(h.datos)
            )
        if not plan.crear:
            return
        siguiente = ultimo_numero(campana_id, PREFIJO)
        nuevos = []
        for h, reemplaza in plan.crear:
            siguiente += 1
            nuevos.append(
                Hallazgo(
                    campana_id=campana_id,
                    hallazgo_id=f"{PREFIJO}{siguiente:05d}",
                    fecha=h.fecha,
                    oracion=h.oracion,
                    tipo_id=h.tipo,
                    confianza_id=h.confianza,
                    caducidad=h.caducidad,
                    evento_caducidad=h.evento_caducidad,
                    base_calculo=h.base_calculo,
                    comparable=h.comparable,
                    estado_id="borrador",
                    reemplaza_id=reemplaza,
                    origen_id="regla",
                    regla=h.regla,
                    clave_regla=h.clave_regla,
                    valores=dict(h.valores),
                    datos=dict(h.datos),
                    marcas=list(h.marcas) or None,
                    huella_regla=h.huella,
                )
            )
        creados = Hallazgo.objects.bulk_create(nuevos)
        pares = [(c, h) for c, (h, _) in zip(creados, plan.crear, strict=True)]
        HallazgoEvidencia.objects.bulk_create(
            HallazgoEvidencia(
                campana_id=campana_id,
                hallazgo=c,
                tipo_evidencia_id=e.tipo,
                referencia_id=e.referencia_id,
                clave=e.clave,
            )
            for c, h in pares
            for e in dict.fromkeys(h.evidencia)
        )
        # E6: el linaje del hallazgo (de qué versiones de bronce sale su evidencia; RT-02, RT-16).
        from ..tareas.linaje_y_retiro import registrar_linaje_hallazgos

        registrar_linaje_hallazgos(c.pk for c, _ in pares)
        HallazgoActor.objects.bulk_create(
            HallazgoActor(campana_id=campana_id, hallazgo=c, actor_id=a) for c, h in pares for a in h.actores
        )
        HallazgoTema.objects.bulk_create(
            HallazgoTema(campana_id=campana_id, hallazgo=c, tema_id=t) for c, h in pares for t in h.temas
        )
        HallazgoMunicipio.objects.bulk_create(
            HallazgoMunicipio(campana_id=campana_id, hallazgo=c, cvegeo=m)
            for c, h in pares
            for m in h.municipios
        )

    def caducidades(self, campana_id: int) -> dict[int, date]:
        return dict(
            Hallazgo.objects.filter(campana_id=campana_id, caducado_en__isnull=True).values_list(
                "id", "caducidad"
            )
        )

    def caducar(self, campana_id: int, caducados: Sequence[tuple[int, str]], ahora: datetime) -> None:
        for hallazgo_id, motivo in caducados:
            Hallazgo.objects.filter(campana_id=campana_id, pk=hallazgo_id, caducado_en__isnull=True).update(
                caducado_en=ahora, motivo_caducidad=motivo
            )


def _intenciones(contendientes: Sequence[int]) -> list[IntencionEncuesta]:
    """Intención de voto publicada, por la capa de aplicación de entorno (9 dic 2026: R-14 y R-15). El id solo
    va en los contendientes de la campaña."""
    ids = {a.clave: a.id for a in catalogo_actores.catalogo().values()}
    salida = []
    for x in consultas_verificacion.intenciones_para_hallazgos():
        aid = ids.get(x.actor)
        salida.append(
            IntencionEncuesta(
                x.encuesta_id, x.encuesta, x.casa, x.fecha, x.margen, x.medio_propio, x.escenario,
                x.escenario_nombre, x.metrica, x.actor_nombre, aid if aid in contendientes else None,
                x.contendiente, x.valor,
            )
        )  # fmt: skip
    return salida


def _diferencias(contendientes: Sequence[int]) -> tuple[DiferenciaEncuesta, ...]:
    """Candidato contra quien lo postula en la misma encuesta (E8, sesión 9), por la capa de aplicación de
    entorno y plataforma."""
    catalogo = catalogo_actores.catalogo()
    ids = {a.clave: a.id for a in catalogo.values()}
    nombres = {a.clave: a.nombre for a in catalogo.values()}
    salida = []
    for x in consultas_verificacion.diferencias_con_ficha(catalogo_actores.militancia_de):
        d = x.diferencia
        if ids.get(d.candidato) not in contendientes:
            continue
        salida.append(
            DiferenciaEncuesta(
                x.encuesta_id, d.encuesta, x.casa, x.fecha, x.margen, x.medio_propio,
                x.escenario_nombre or d.escenario,
                ids[d.candidato], d.metrica, d.valor_candidato, nombres.get(d.partido, d.partido),
                d.escenario_partido, d.valor_partido, d.diferencia, d.contra, d.supera_margen,
            )
        )  # fmt: skip
    return tuple(salida)
