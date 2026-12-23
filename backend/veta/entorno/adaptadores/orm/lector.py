"""Lectura de la evidencia y del discurso de un municipio con el ORM (implementa `LectorEntorno`).

Los hechos son públicos y compartidos (sin `campana_id`). Para abrir una evidencia se llega hasta el documento
y su párrafo (`§n`) o minuto (`hh:mm:ss`), con dos vecinos de contexto; el medio propio se marca siempre (R8).
El conteo por municipio sale de `lectura.discurso_conteo`.
"""

from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from django.db import connection
from django.db.models import Q

from veta.entorno.puertos.evidencia import (
    ActorConteo,
    ActorLeido,
    AfirmacionLeida,
    DiscursoMunicipio,
    DocumentoLeido,
    EvidenciaLeida,
    FragmentoLeido,
    TemaConteo,
    Ubicacion,
)

from .discurso import (
    Afirmacion,
    CifraCitada,
    Documento,
    DocumentoTexto,
    Encuesta,
    EncuestaResultado,
    Fragmento,
    Propuesta,
    PropuestaAfirmacion,
    TemaDiscurso,
    Trayectoria,
    TrayectoriaAfirmacion,
)
from .recoleccion import DemandaCiudadana, Percepcion

# Tipo de evidencia (D-48) → tabla y columna con el id de negocio.
TABLAS: tuple[tuple[str, Any, str], ...] = (
    ("afirmacion", Afirmacion, "afirmacion_id"),
    ("encuesta_resultado", EncuestaResultado, "resultado_id"),
    ("encuesta", Encuesta, "encuesta_id"),
    ("cifra_citada", CifraCitada, "cifra_id"),
    ("propuesta", Propuesta, "propuesta_id"),
    ("trayectoria", Trayectoria, "registro_id"),
)
# 9 dic 2026 (decisión del usuario): un hallazgo del paquete también puede citar escucha social. Las señales
# se ubican por su `senal_id` y la percepción por su `percepcion_id` (`clave_paquete`); el visor las abre por
# esa clave o por su llave, sin el texto del fragmento (R5).
TABLAS_ESCUCHA: tuple[tuple[str, Any], ...] = (
    ("demanda_ciudadana", DemandaCiudadana),
    ("percepcion", Percepcion),
)
VECINOS = 1  # fragmentos de contexto a cada lado del que se cita


def _texto(valor: object) -> str | None:
    """Número exacto sin ceros de relleno; fechas en ISO; booleanos en sí/no; None queda vacío."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        return "si" if valor else "no"
    if isinstance(valor, Decimal):
        normalizado = valor.normalize()
        return format(normalizado if normalizado != 0 else Decimal(0), "f")
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)


def _actor(actor: Any) -> ActorLeido:
    return ActorLeido(actor.clave, actor.nombre, actor.tipo_id)


def _tiene_texto(documento: Documento) -> bool:
    """Del paquete: trae su miembro de texto. De VETA (E10): tiene original en bronce y palabras."""
    try:
        texto = documento.texto
    except ObjectDoesNotExist:
        return False
    return texto.miembro is not None or (texto.documento_crudo_id is not None and texto.palabras > 0)


def _documento(d: Documento) -> DocumentoLeido:
    return DocumentoLeido(
        doc_id=d.doc_id,
        tipo=d.tipo_id,
        titulo=d.titulo,
        fecha=d.fecha,
        fecha_dudosa=d.fecha_dudosa,
        url=d.url,
        formato=d.formato_id,
        medio=d.medio.nombre,
        medio_propio=d.medio.es_propio,
        texto_disponible=_tiene_texto(d),
    )


def _contexto(d: Documento, localizador: str | None) -> tuple[FragmentoLeido, ...]:
    """El fragmento citado con sus vecinos; vacío si no hay texto o el localizador no existe."""
    if not localizador:
        return ()
    texto = DocumentoTexto.objects.filter(documento=d).first()
    if texto is None:
        return ()
    citado = Fragmento.objects.filter(documento_texto=texto, localizador=localizador).first()
    if citado is None:
        return ()
    vecinos = Fragmento.objects.filter(
        documento_texto=texto, orden__gte=citado.orden - VECINOS, orden__lte=citado.orden + VECINOS
    ).order_by("orden")
    return tuple(FragmentoLeido(f.localizador, f.texto, f.dudoso, f.pk == citado.pk) for f in vecinos)


def _con_documento(base: EvidenciaLeida, d: Documento | None, localizador: str | None) -> EvidenciaLeida:
    if d is None:
        return base
    return replace(base, documento=_documento(d), localizador=localizador, contexto=_contexto(d, localizador))


def _por_llave_o_clave(clave: str) -> Q:
    """La escucha social se abre por su llave (reglas del motor) o por su clave del paquete (hallazgos)."""
    return Q(pk=int(clave)) if clave.isdigit() else Q(clave_paquete=clave)


class LectorEntornoOrm:
    # ------------------------------------------------------------------------------------- ubicar y temas

    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]:
        salida: list[Ubicacion] = []
        for tipo, modelo, campo in TABLAS:
            filas = modelo.objects.filter(vigente=True, **{f"{campo}__in": list(ids)}).values_list(
                "pk", campo
            )
            salida.extend(Ubicacion(tipo, pk, clave) for pk, clave in filas)
        for tipo, modelo in TABLAS_ESCUCHA:
            escucha = modelo.objects.filter(vigente=True, clave_paquete__in=list(ids)).values_list(
                "pk", "clave_paquete"
            )
            salida.extend(Ubicacion(tipo, pk, clave) for pk, clave in escucha)
        return salida

    def temas(self) -> dict[str, int]:
        return dict(TemaDiscurso.objects.filter(vigente=True).values_list("clave", "pk"))

    # ------------------------------------------------------------------------------------- documentos

    def documento(self, doc_id: str) -> DocumentoLeido | None:
        d = Documento.objects.select_related("medio").filter(doc_id=doc_id).first()
        return None if d is None else _documento(d)

    # ------------------------------------------------------------------------------------- evidencia

    def evidencia(self, tipo: str, clave: str) -> EvidenciaLeida | None:
        lectores: dict[str, Callable[[str], EvidenciaLeida | None]] = {
            "afirmacion": self._afirmacion,
            "propuesta": self._propuesta,
            "cifra_citada": self._cifra,
            "encuesta": self._encuesta,
            "encuesta_resultado": self._resultado,
            "trayectoria": self._trayectoria,
            "senal_ciudadana": self._senal,
            "percepcion": self._percepcion,
        }
        return lectores[tipo](clave)

    def _afirmacion(self, clave: str) -> EvidenciaLeida | None:
        a = (
            Afirmacion.objects.select_related("actor", "tema", "documento__medio")
            .filter(afirmacion_id=clave)
            .first()
        )
        if a is None:
            return None
        base = EvidenciaLeida(
            tipo="afirmacion",
            clave=a.afirmacion_id,
            resumen=a.texto,
            vigente=a.vigente,
            fecha=a.documento.fecha,
            actor=_actor(a.actor),
            datos=(
                ("forma", a.forma_id),
                ("tipo", a.tipo_id),
                ("tema", a.tema.clave),
                ("concrecion", a.concrecion_id),
                ("hablante_confianza", a.hablante_confianza_id),
                ("datos_citados", _texto(a.datos_citados)),
            ),
            estado_verificacion=a.estado_verificacion_id,
        )
        return _con_documento(base, a.documento, a.localizador)

    def _senal(self, clave: str) -> EvidenciaLeida | None:
        """Una señal de demanda ciudadana (E10): sin actor ni nombres; su documento y su fragmento. Se abre
        por su llave o por su `senal_id` del paquete."""
        s = (
            DemandaCiudadana.objects.select_related("tema", "documento__medio", "fragmento")
            .filter(_por_llave_o_clave(clave))
            .first()
        )
        if s is None:
            return None
        base = EvidenciaLeida(
            tipo="senal_ciudadana",
            clave=str(s.pk),
            resumen=f"{s.tipo_id}: {s.tema.descripcion}",
            vigente=s.vigente,
            fecha=s.fecha,
            datos=(
                ("tipo_senal", s.tipo_id),
                ("tema", s.tema.clave),
                ("formulada_por", s.formulada_por_id),
                ("municipio", s.cvegeo),
            ),
        )
        return _con_documento(base, s.documento, s.fragmento.localizador if s.fragmento else None)

    def _percepcion(self, clave: str) -> EvidenciaLeida | None:
        """Lo que se dice de un actor o un gobierno (contrato 1.3): tono, quién lo dice por categoría, tema y
        documento; sin la cita ni nombres del público (R5)."""
        p = (
            Percepcion.objects.select_related("tema", "documento__medio")
            .filter(_por_llave_o_clave(clave))
            .first()
        )
        if p is None:
            return None
        base = EvidenciaLeida(
            tipo="percepcion",
            clave=str(p.pk),
            resumen=f"{p.tono} sobre {p.sobre}: {p.asunto}",
            vigente=p.vigente,
            fecha=p.fecha,
            datos=(
                ("sobre", p.sobre),
                ("tono", p.tono),
                ("quien", p.quien),
                ("tema", p.tema.clave),
                ("municipio", p.cvegeo),
            ),
        )
        return _con_documento(base, p.documento, None)

    def _propuesta(self, clave: str) -> EvidenciaLeida | None:
        p = Propuesta.objects.select_related("actor", "tema").filter(propuesta_id=clave).first()
        if p is None:
            return None
        ligadas = list(
            PropuestaAfirmacion.objects.filter(propuesta=p)
            .select_related("afirmacion__documento__medio")
            .order_by("afirmacion__afirmacion_id")
        )
        base = EvidenciaLeida(
            tipo="propuesta",
            clave=p.propuesta_id,
            resumen=p.descripcion_corta,
            vigente=p.vigente,
            actor=_actor(p.actor),
            datos=(("tema", p.tema.clave), ("concrecion", p.concrecion_id)),
            relacionadas=tuple(("afirmacion", x.afirmacion.afirmacion_id) for x in ligadas),
        )
        if not ligadas:
            return base
        primera = ligadas[0].afirmacion
        return _con_documento(base, primera.documento, primera.localizador)

    def _cifra(self, clave: str) -> EvidenciaLeida | None:
        c = (
            CifraCitada.objects.select_related("afirmacion__actor", "afirmacion__documento__medio")
            .filter(cifra_id=clave)
            .first()
        )
        if c is None:
            return None
        a = c.afirmacion
        rango = (
            f"{_texto(c.valor)}-{_texto(c.valor_maximo)}" if c.valor_maximo is not None else _texto(c.valor)
        )
        base = EvidenciaLeida(
            tipo="cifra_citada",
            clave=c.cifra_id,
            resumen=f"{c.indicador_texto}: {rango} {c.unidad}".strip(),
            vigente=c.vigente,
            fecha=a.documento.fecha,
            actor=_actor(a.actor),
            datos=(
                ("valor", _texto(c.valor)),
                ("valor_maximo", _texto(c.valor_maximo)),
                ("unidad", c.unidad),
                ("periodo_referido", c.periodo_referido),
                ("fuente_que_cita", c.fuente_que_cita),
                ("fuente_oficial_comparable", c.fuente_oficial_comparable),
                ("valor_oficial", _texto(c.valor_oficial)),
            ),
            relacionadas=(("afirmacion", a.afirmacion_id),),
            estado_verificacion=c.estado_id,
        )
        # 8 dic 2026: se cita el párrafo que contiene la cifra; si no aparece en el documento, el de su
        # afirmación, y `ubicacion` lo dice para que la pantalla lo advierta.
        if c.ubicacion is not None:
            base = replace(base, datos=(*base.datos, ("ubicacion", c.ubicacion)))
        return _con_documento(base, a.documento, c.localizador or a.localizador)

    def _encuesta(self, clave: str) -> EvidenciaLeida | None:
        e = Encuesta.objects.select_related("documento__medio").filter(encuesta_id=clave).first()
        if e is None:
            return None
        base = EvidenciaLeida(
            tipo="encuesta",
            clave=e.encuesta_id,
            resumen=f"Encuesta de {e.casa}",
            vigente=e.vigente,
            fecha=e.levantamiento_fin,
            datos=(
                ("casa", e.casa),
                ("cliente", e.cliente),
                ("levantamiento_inicio", _texto(e.levantamiento_inicio)),
                ("levantamiento_fin", _texto(e.levantamiento_fin)),
                ("muestra", _texto(e.muestra)),
                ("metodo", e.metodo_id),
                ("margen_error", _texto(e.margen_error)),
                ("registrada_ante", e.registrada_ante_id),
                ("metodologia_publica", _texto(e.metodologia_publica)),
            ),
            fuente_url=e.fuente_primaria_url,
        )
        return _con_documento(base, e.documento, None)

    def _resultado(self, clave: str) -> EvidenciaLeida | None:
        r = (
            EncuestaResultado.objects.select_related("actor", "encuesta__documento__medio")
            .filter(resultado_id=clave)
            .first()
        )
        if r is None:
            return None
        e = r.encuesta
        base = EvidenciaLeida(
            tipo="encuesta_resultado",
            clave=r.resultado_id,
            resumen=f"{e.casa}: {r.actor.nombre}, {r.metrica_id} {_texto(r.valor)}",
            vigente=r.vigente,
            fecha=e.levantamiento_fin,
            actor=_actor(r.actor),
            datos=(
                ("escenario", r.escenario),
                ("metrica", r.metrica_id),
                ("valor", _texto(r.valor)),
                ("casa", e.casa),
            ),
            relacionadas=(("encuesta", e.encuesta_id),),
            fuente_url=e.fuente_primaria_url,
        )
        return _con_documento(base, e.documento, None)

    def _trayectoria(self, clave: str) -> EvidenciaLeida | None:
        t = Trayectoria.objects.select_related("actor").filter(registro_id=clave).first()
        if t is None:
            return None
        ligadas = TrayectoriaAfirmacion.objects.filter(trayectoria=t).select_related("afirmacion")
        return EvidenciaLeida(
            tipo="trayectoria",
            clave=t.registro_id,
            resumen=t.descripcion,
            vigente=t.vigente,
            fecha=t.fecha,
            actor=_actor(t.actor),
            datos=(
                ("tipo", t.tipo_id),
                ("autoria", t.autoria_id),
                ("resultado", t.resultado),
                ("sentido_voto", t.sentido_voto_id),
            ),
            relacionadas=tuple(("afirmacion", x.afirmacion.afirmacion_id) for x in ligadas),
            fuente_url=t.fuente_oficial_url,
        )

    # ------------------------------------------------------------------------------------- municipio

    def discurso_municipio(self, cvegeo: str, limite: int) -> DiscursoMunicipio:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT actor_clave, actor_nombre, actor_tipo, tema_clave, tema_descripcion, afirmaciones,
                       en_medio_propio, documentos, primera_fecha, ultima_fecha, actor_id
                FROM lectura.discurso_conteo WHERE cvegeo = %s
                ORDER BY tema_clave, afirmaciones DESC, actor_clave
                """,
                [cvegeo],
            )
            filas = cursor.fetchall()

        por_tema: dict[str, tuple[str, list[ActorConteo]]] = {}
        for clave, nombre, tipo, tema, descripcion, total, propios, docs, _, _, _ in filas:
            por_tema.setdefault(tema, (descripcion, []))[1].append(
                ActorConteo(ActorLeido(clave, nombre, tipo), total, propios, docs)
            )
        temas = sorted(
            (
                TemaConteo(clave, descripcion, sum(a.afirmaciones for a in actores), tuple(actores))
                for clave, (descripcion, actores) in por_tema.items()
            ),
            key=lambda t: (-t.afirmaciones, t.clave),
        )
        recientes = (
            Afirmacion.objects.filter(vigente=True, municipios__cvegeo=cvegeo)
            .select_related("actor", "tema", "documento__medio", "documento__texto")
            .order_by("-documento__fecha", "afirmacion_id")[:limite]
        )
        documentos = (
            Afirmacion.objects.filter(vigente=True, municipios__cvegeo=cvegeo)
            .values("documento")
            .distinct()
            .count()
        )
        return DiscursoMunicipio(
            cvegeo=cvegeo,
            afirmaciones=sum(f[5] for f in filas),
            documentos=documentos,
            actores=len({f[10] for f in filas}),
            en_medio_propio=sum(f[6] for f in filas),
            primera_fecha=min((f[8] for f in filas), default=None),
            ultima_fecha=max((f[9] for f in filas), default=None),
            temas=tuple(temas),
            recientes=tuple(
                AfirmacionLeida(
                    afirmacion_id=a.afirmacion_id,
                    actor=_actor(a.actor),
                    tema=a.tema.clave,
                    tipo=a.tipo_id,
                    forma=a.forma_id,
                    texto=a.texto,
                    localizador=a.localizador,
                    estado_verificacion=a.estado_verificacion_id,
                    documento=_documento(a.documento),
                )
                for a in recientes
            ),
        )
