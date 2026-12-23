"""Lectura de la conversación con el ORM (implementa `LectorConversacion`; E9, sesión 2).

- Una mención es una afirmación vigente de un documento vigente, con la fecha de publicación del documento, su
  tipo como fuente y el medio propio del medio (R8). `sobre` = actores mencionados ∪ actores de sus blancos
  (decisión del 11 nov); los blancos compuestos ya vienen separados en `oro.afirmacion_blanco`.
- Los textos de prensa salen de `plata.documento_texto` y sus fragmentos (sin el titular): los del paquete y
  los recolectados por VETA, estén o no en un lote.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from typing import Any

from django.apps import apps
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from veta.entorno.adaptadores import semillas
from veta.entorno.dominio.conversacion import Mencion
from veta.entorno.dominio.enlaces import enlace_original
from veta.entorno.dominio.lotes import TITULAR
from veta.entorno.dominio.parametros import ParametrosRecoleccion
from veta.entorno.puertos.conversacion import (
    AnuncioLeido,
    CatalogoConversacion,
    DetalleMencion,
    PercepcionLeida,
    PropuestaLeida,
    TextoPrensa,
)

from .conversacion import AnuncioPlataforma, AnuncioPolitico, MarcaRevision
from .discurso import (
    Afirmacion,
    AfirmacionActorMencionado,
    AfirmacionBlanco,
    AfirmacionMunicipio,
    DocumentoTexto,
    Fragmento,
    Propuesta,
    PropuestaAfirmacion,
    PropuestaMunicipio,
    TemaDiscurso,
)
from .repositorio_prensa import MECANISMOS_PRENSA

TIPO_PRENSA = "prensa"


SQL_PERCEPCION = (
    "SELECT id, sobre, sobre_nombre, sobre_tipo, tono, quien, tema_clave, tema_descripcion, asunto, cita, "
    "cita_verificada, fecha, documento_tipo, documento_titulo, medio_nombre, medio_propio, cvegeo "
    "FROM lectura.percepcion WHERE (%s::date IS NULL OR fecha >= %s) AND (%s::date IS NULL OR fecha <= %s) "
    "AND (%s::text IS NULL OR cvegeo = %s) ORDER BY fecha DESC, id DESC"
)


def _percepcion(fila: Sequence[Any]) -> PercepcionLeida:
    (i, sobre, nombre, tipo, tono, quien, tema, tema_d, asunto, cita, verificada, fecha, doc_tipo, titulo,
     medio, propio, cvegeo) = fila  # fmt: skip
    return PercepcionLeida(
        id=i,
        sobre=sobre,
        sobre_nombre=nombre or sobre,
        sobre_tipo=tipo,
        tono=tono,
        quien=quien,
        tema=tema or "",
        tema_descripcion=tema_d or "",
        asunto=asunto,
        cita=cita or "",
        cita_verificada=bool(verificada),
        fecha=fecha,
        documento_tipo=doc_tipo or "",
        # Una publicación de redes no lleva título que la identifique fuera de VETA (R5).
        documento_titulo="" if doc_tipo == "redes" else (titulo or ""),
        medio=medio or "",
        medio_propio=bool(propio),
        cvegeo=cvegeo,
    )


def _vigentes(desde: date | None, hasta: date | None) -> "Q":
    q = Q(vigente=True, documento__vigente=True)
    if desde:
        q &= Q(documento__fecha__gte=desde)
    if hasta:
        q &= Q(documento__fecha__lte=hasta)
    return q


class LectorConversacionOrm:
    def menciones(self, desde: date | None, hasta: date | None) -> list[Mencion]:
        filas = list(
            Afirmacion.objects.filter(_vigentes(desde, hasta)).values_list(
                "pk", "afirmacion_id", "actor__clave", "tipo_id", "tema__clave", "concrecion_id",
                "documento__fecha", "documento__doc_id", "documento__tipo_id", "documento__medio__es_propio",
                "subtema",
            )
        )  # fmt: skip
        ids = [f[0] for f in filas]
        blancos: dict[int, list[str]] = defaultdict(list)
        sobre: dict[int, set[str]] = defaultdict(set)
        municipios: dict[int, list[str]] = defaultdict(list)
        for a, blanco, actor in AfirmacionBlanco.objects.filter(afirmacion_id__in=ids).values_list(
            "afirmacion_id", "blanco__clave", "blanco__actor__clave"
        ):
            blancos[a].append(blanco)
            if actor:
                sobre[a].add(actor)
        for a, actor in AfirmacionActorMencionado.objects.filter(afirmacion_id__in=ids).values_list(
            "afirmacion_id", "actor__clave"
        ):
            sobre[a].add(actor)
        for a, cvegeo in AfirmacionMunicipio.objects.filter(afirmacion_id__in=ids).values_list(
            "afirmacion_id", "cvegeo"
        ):
            municipios[a].append(cvegeo)
        return [
            Mencion(
                clave=clave,
                actor=actor,
                tipo=tipo,
                tema=tema,
                concrecion=concrecion,
                fecha=fecha,
                documento=doc,
                fuente=fuente,
                medio_propio=bool(propio),
                subtema=subtema,
                blancos=tuple(sorted(blancos[pk])),
                sobre=tuple(sorted(sobre[pk])),
                municipios=tuple(sorted(municipios[pk])),
            )
            for pk, clave, actor, tipo, tema, concrecion, fecha, doc, fuente, propio, subtema in filas
        ]

    def detalle(self, claves: Sequence[str]) -> list[DetalleMencion]:
        afirmaciones = list(
            Afirmacion.objects.filter(afirmacion_id__in=list(claves)).select_related(
                "actor", "tema", "documento__medio"
            )
        )
        parrafos = self._parrafos({(a.documento_id, a.localizador) for a in afirmaciones})
        municipios = self._municipios([a.pk for a in afirmaciones])
        return [
            DetalleMencion(
                clave=a.afirmacion_id,
                actor=a.actor.clave,
                tipo=a.tipo_id,
                tema=a.tema.clave,
                forma=a.forma_id,
                texto=a.texto,
                localizador=a.localizador,
                estado_verificacion=a.estado_verificacion_id,
                documento=a.documento.doc_id,
                titulo=a.documento.titulo,
                medio=a.documento.medio.nombre,
                medio_propio=a.documento.medio.es_propio,
                url=a.documento.url,
                fecha=a.documento.fecha,
                enlace=enlace_original(
                    a.documento.url, a.localizador, parrafos.get((a.documento_id, a.localizador))
                ),
                municipios=tuple(municipios.get(a.pk, ())),
            )
            for a in afirmaciones
        ]

    @staticmethod
    def _parrafos(pares: set[tuple[int, str]]) -> dict[tuple[int, str], str]:
        """El texto de cada párrafo `§n` citado (sin titular), para la liga con fragmento de texto."""
        pedidos = {(d, loc) for d, loc in pares if loc.startswith("§")}
        if not pedidos:
            return {}
        filas = Fragmento.objects.filter(
            documento_texto__documento_id__in={d for d, _ in pedidos},
            localizador__in={loc for _, loc in pedidos},
        ).values_list("documento_texto__documento_id", "localizador", "texto")
        return {(d, loc): t for d, loc, t in filas if (d, loc) in pedidos}

    @staticmethod
    def _municipios(ids: list[int]) -> dict[int, list[str]]:
        salida: dict[int, list[str]] = defaultdict(list)
        if not ids:
            return salida
        with connection.cursor() as c:
            c.execute(
                "SELECT am.afirmacion_id, coalesce(t.nombre, am.cvegeo) FROM oro.afirmacion_municipio am "
                "LEFT JOIN oro.territorio t ON t.cvegeo = am.cvegeo WHERE am.afirmacion_id = ANY(%s) "
                "ORDER BY am.afirmacion_id, 2",
                [ids],
            )
            for a, nombre in c.fetchall():
                salida[a].append(nombre)
        return salida

    def propuestas(self) -> list[PropuestaLeida]:
        filas = list(
            Propuesta.objects.filter(vigente=True).values_list(
                "pk", "propuesta_id", "actor__clave", "tema__clave", "concrecion_id", "descripcion_corta"
            )
        )
        ids = [f[0] for f in filas]
        afirmaciones: dict[int, list[tuple[str, date]]] = defaultdict(list)
        for p, clave, fecha in PropuestaAfirmacion.objects.filter(
            propuesta_id__in=ids, afirmacion__vigente=True
        ).values_list("propuesta_id", "afirmacion__afirmacion_id", "afirmacion__documento__fecha"):
            afirmaciones[p].append((clave, fecha))
        municipios: dict[int, list[str]] = defaultdict(list)
        for p, cvegeo in PropuestaMunicipio.objects.filter(propuesta_id__in=ids).values_list(
            "propuesta_id", "cvegeo"
        ):
            municipios[p].append(cvegeo)
        salida = []
        for pk, clave, actor, tema, concrecion, descripcion in filas:
            fechas = [f for _, f in afirmaciones[pk]]
            salida.append(
                PropuestaLeida(
                    clave=clave,
                    actor=actor,
                    tema=tema,
                    concrecion=concrecion,
                    descripcion=descripcion,
                    afirmaciones=tuple(sorted(k for k, _ in afirmaciones[pk])),
                    municipios=tuple(sorted(municipios[pk])),
                    primera=min(fechas, default=None),
                    ultima=max(fechas, default=None),
                )
            )
        return salida

    def catalogo(self) -> CatalogoConversacion:
        temas = list(TemaDiscurso.objects.filter(vigente=True).values_list("clave", "descripcion", "ambito"))
        concreciones = apps.get_model("plataforma", "DomConcrecion").objects.values_list("clave", "orden")
        return CatalogoConversacion(
            temas={t: d for t, d, _ in temas},
            temas_con_ambito=frozenset(t for t, _, ambito in temas if ambito),
            orden_concrecion=dict(concreciones),
        )

    def textos_prensa(self, desde: date | None, hasta: date | None) -> list[TextoPrensa]:
        textos = DocumentoTexto.objects.filter(
            Q(documento__tipo_id=TIPO_PRENSA, documento__vigente=True)
            | Q(documento__isnull=True, documento_crudo__mecanismo_id__in=MECANISMOS_PRENSA)
        ).select_related("documento__medio", "documento_crudo__medio")
        datos: dict[int, tuple[str, date, str, bool, str, str]] = {}
        for t in textos:
            if t.documento is not None:
                d = t.documento
                fila = (d.doc_id, d.fecha, d.medio.nombre, d.medio.es_propio, d.titulo, d.url)
            else:
                cr = t.documento_crudo
                if cr is None or cr.fecha_publicacion is None:
                    continue  # sin fecha no se puede ubicar en una ventana de días
                medio = cr.medio
                fila = (
                    cr.doc_id, timezone.localtime(cr.fecha_publicacion).date(), medio.nombre if medio else "",
                    bool(medio and medio.es_propio), cr.titulo, cr.url,
                )  # fmt: skip
            if (desde and fila[1] < desde) or (hasta and fila[1] > hasta):
                continue
            datos[t.pk] = fila
        partes: dict[int, list[str]] = defaultdict(list)
        for texto_id, texto in (
            Fragmento.objects.filter(documento_texto_id__in=list(datos))
            .exclude(localizador=TITULAR)
            .order_by("documento_texto_id", "orden")
            .values_list("documento_texto_id", "texto")
        ):
            partes[texto_id].append(texto)
        return [
            TextoPrensa(doc, fecha, medio, propio, titulo, url, "\n".join(partes[pk]))
            for pk, (doc, fecha, medio, propio, titulo, url) in sorted(datos.items(), key=lambda x: x[1][0])
        ]

    def parametros_boletin(self) -> ParametrosRecoleccion:
        return semillas.parametros()

    def anuncios(self, actor: str | None, desde: date | None, hasta: date | None) -> list[AnuncioLeido]:
        q = Q(vigente=True)
        if actor:
            q &= Q(actor__clave=actor)
        if hasta:
            q &= Q(fecha_inicio__lte=hasta)
        if desde:
            q &= Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=desde)
        filas = list(AnuncioPolitico.objects.filter(q).select_related("actor", "tema"))
        plataformas: dict[int, list[str]] = defaultdict(list)
        for a, p in AnuncioPlataforma.objects.filter(anuncio__in=filas).values_list(
            "anuncio_id", "plataforma_id"
        ):
            plataformas[a].append(p)
        return [
            AnuncioLeido(
                anuncio_id=a.anuncio_id,
                actor=a.actor.clave,
                anunciante=a.anunciante,
                pagado_por=a.pagado_por,
                fecha_inicio=a.fecha_inicio,
                fecha_fin=a.fecha_fin,
                gasto_minimo=a.gasto_minimo,
                gasto_maximo=a.gasto_maximo,
                moneda=a.moneda,
                tema=a.tema.clave if a.tema else None,
                resumen=a.resumen,
                url_biblioteca=a.url_biblioteca,
                capturado_en=a.capturado_en,
                plataformas=tuple(sorted(plataformas[a.pk])),
            )
            for a in filas
        ]

    def percepciones(
        self, desde: date | None, hasta: date | None, municipio: str | None = None
    ) -> list[PercepcionLeida]:
        """Lee `lectura.percepcion` (vista de este módulo; ya trae solo lo vigente y no trae notas ni URL)."""
        with connection.cursor() as c:
            c.execute(SQL_PERCEPCION, [desde, desde, hasta, hasta, municipio, municipio])
            return [_percepcion(fila) for fila in c.fetchall()]

    def marcas(self, campana_id: int) -> dict[tuple[str, str], str]:
        return {
            (o, k): e
            for o, k, e in MarcaRevision.objects.filter(campana_id=campana_id).values_list(
                "objeto_tipo", "objeto_clave", "estado_id"
            )
        }
