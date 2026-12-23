"""Lector ORM de encuestas, trayectoria y cifras citadas para las consultas de E8 (sesión 2)."""

from collections import defaultdict
from decimal import Decimal
from typing import Any

from veta.entorno.dominio.encuestas import FichaEncuesta, Resultado
from veta.entorno.puertos.consultas_verificacion import CifraLeida, EncuestaLeida, RegistroLeido

from .discurso import (
    CifraCitada,
    Encuesta,
    EncuestaResultado,
    TemaDiscurso,
    Trayectoria,
    TrayectoriaAfirmacion,
)
from .repositorio_encuestas import _de_veta
from .verificacion import EscenarioEncuesta, MetricaSerie, PostulacionEncuesta

# El catálogo de actores es de plataforma: se alcanza por la llave, sin importar sus adaptadores.
Actor: Any = Trayectoria._meta.get_field("actor").related_model


class LectorVerificacionOrm:
    def encuestas(self) -> list[EncuestaLeida]:
        salida = []
        for x in (
            Encuesta.objects.filter(vigente=True)
            .select_related("documento__medio", "primera_version__conjunto")
            .order_by("encuesta_id")
        ):
            doc = x.documento
            medio = doc.medio if doc is not None else None
            ficha = FichaEncuesta(
                x.encuesta_id,
                x.casa,
                x.cliente,
                x.levantamiento_inicio,
                x.levantamiento_fin,
                doc.fecha if doc is not None else None,
                x.muestra,
                x.metodo_id,
                x.margen_error,
                str(x.registrada_ante_id),
                x.metodologia_publica,
                str(x.coincide_medio_id),
                bool(medio is not None and medio.es_propio),
            )
            salida.append(
                EncuestaLeida(
                    ficha,
                    medio.nombre if medio is not None else None,
                    (doc.url or None) if doc is not None else None,
                    x.fuente_primaria_url,
                    x.notas,
                    x.pk,
                    "veta" if _de_veta(x) else "paquete",
                    doc.doc_id if doc is not None else None,
                    x.registro_evidencia,
                    x.estudio_nombre or None,
                )
            )
        return salida

    def resultados(self) -> list[Resultado]:
        filas = (
            EncuestaResultado.objects.filter(vigente=True, encuesta__vigente=True)
            .order_by("resultado_id")
            .values_list(
                "encuesta__encuesta_id", "escenario", "actor__clave", "metrica_id", "valor", "pagina", "nota"
            )
        )
        return [Resultado(a, b, c, d, Decimal(v), p, n or "") for a, b, c, d, v, p, n in filas]

    def grupos_metrica(self) -> dict[str, str]:
        return {str(m): str(g) for m, g in MetricaSerie.objects.values_list("metrica_id", "grupo_id")}

    def escenarios(self) -> dict[str, str]:
        return dict(EscenarioEncuesta.objects.values_list("clave", "nombre"))

    def actor(self, clave: str) -> tuple[str, str] | None:
        fila = Actor.objects.filter(clave=clave).values_list("nombre", "tipo_id").first()
        return (str(fila[0]), str(fila[1])) if fila else None

    def nombres_actores(self) -> dict[str, str]:
        return {str(c): str(n) for c, n in Actor.objects.values_list("clave", "nombre")}

    def contendientes(self) -> frozenset[str]:
        return frozenset(Actor.objects.filter(tipo_id="contendiente").values_list("clave", flat=True))

    def postulaciones(self) -> dict[tuple[str, str, str], str]:
        filas = PostulacionEncuesta.objects.values_list(
            "encuesta__encuesta_id", "escenario", "actor__clave", "postulado_por__clave"
        )
        return {(str(e), str(s), str(a)): str(p) for e, s, a, p in filas}

    def nombres_temas(self) -> dict[str, str]:
        return {str(c): str(d) for c, d in TemaDiscurso.objects.values_list("clave", "descripcion")}

    def trayectoria(self, actor: str) -> list[RegistroLeido]:
        temas: dict[int, set[str]] = defaultdict(set)
        for t, tema in TrayectoriaAfirmacion.objects.filter(trayectoria__actor__clave=actor).values_list(
            "trayectoria_id", "afirmacion__tema__clave"
        ):
            temas[t].add(tema)
        return [
            RegistroLeido(
                x.registro_id,
                x.fecha,
                str(x.tipo_id),
                x.descripcion,
                x.autoria_id,
                x.resultado,
                x.sentido_voto_id,
                x.fuente_oficial_url,
                str(x.estado_verificacion_id),
                tuple(sorted(temas.get(x.pk, ()))),
                x.fecha_precision,
                tuple(t.strip() for t in x.tema_fuente.split(";") if t.strip()),
            )
            for x in Trayectoria.objects.filter(actor__clave=actor, vigente=True).order_by(
                "fecha", "registro_id"
            )
        ]

    def cifras(self, actor: str) -> list[CifraLeida]:
        consulta = (
            CifraCitada.objects.filter(vigente=True, afirmacion__actor__clave=actor)
            .select_related("afirmacion__documento__medio", "indicador")
            .order_by("cifra_id")
        )
        return [
            CifraLeida(
                c.cifra_id,
                c.afirmacion.afirmacion_id,
                c.afirmacion.documento.doc_id,
                c.afirmacion.documento.fecha,
                c.afirmacion.documento.url,
                c.afirmacion.documento.medio.es_propio,
                c.indicador_texto,
                c.valor,
                c.valor_maximo,
                c.unidad,
                c.periodo_referido,
                c.periodo_inicio,
                c.periodo_fin,
                str(c.estado_id),
                str(c.estado_origen_id),
                c.motivo_id,
                c.indicador.clave if c.indicador is not None else None,  # type: ignore[attr-defined]
                c.valor_oficial,
                c.fuente_oficial_comparable,
                dict(c.cotejo or {}),
            )
            for c in consulta
        ]
