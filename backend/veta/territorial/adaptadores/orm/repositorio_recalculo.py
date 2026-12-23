"""Recálculo por campaña con el ORM (implementa `RepositorioRecalculo` y `RepositorioEscenarios`).

Hereda de `RepositorioElectoralOrm` las elecciones y sus casillas (para repartir de nuevo con `iguales`). La
cobertura se lee de `lectura.cobertura_municipio` con SQL: es la tabla de lectura que publica `gira`
(ADR-030), y territorial no importa a gira. Todo corre en el contexto de seguridad de quien llama.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

from django.db import connection, transaction

from veta.territorial.dominio.escenarios import Escenario
from veta.territorial.dominio.segmentacion import ResultadoReferencia
from veta.territorial.puertos.recalculo import (
    CoberturaLeida,
    EscenarioGuardado,
    FilaEscenario,
    FilaPrioridad,
    FilaSegmento,
    IndicadorDeNecesidad,
    ListasNominales,
    ResultadoTerritorial,
)

from .campana import EleccionReferencia, IndicadorNecesidad
from .consultas_lectura import LectorLecturaOrm
from .electoral import Eleccion, Partido
from .lectura_campana import EscenarioAlianza, EscenarioResultado, PrioridadMunicipio, SegmentoTerritorio
from .lectura_electoral import ResultadoTerritorio
from .repositorio_electoral import RepositorioElectoralOrm

SEIS = Decimal("0.000001")
PRECISION_BAJA = "precision_baja"


def decimal(valor: Fraction | None) -> Decimal | None:
    if valor is None:
        return None
    with localcontext() as ctx:
        ctx.prec = 40
        return (Decimal(valor.numerator) / Decimal(valor.denominator)).quantize(SEIS)


def _requerido(valor: Fraction) -> Decimal:
    salida = decimal(valor)
    return salida if salida is not None else Decimal(0)


def _filas(sql: str, parametros: list[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        return list(cursor.fetchall())


class RepositorioRecalculoOrm(RepositorioElectoralOrm):
    def partidos_por_actor(self) -> dict[int, frozenset[str]]:
        salida: dict[int, set[str]] = {}
        for actor, clave in Partido.objects.filter(actor__isnull=False).values_list("actor_id", "clave"):
            salida.setdefault(int(actor), set()).add(clave)
        return {k: frozenset(v) for k, v in salida.items()}

    def partidos_sin_liga(self) -> frozenset[str]:
        return frozenset(Partido.objects.filter(actor__isnull=True).values_list("clave", flat=True))

    def actores_partido(self) -> dict[str, int]:
        # `oro.actor` es de plataforma: se lee con SQL, como la cobertura, para no importar su modelo.
        filas = _filas("SELECT clave, id FROM oro.actor WHERE tipo = %s", ["partido_coalicion"])
        return {str(clave): int(actor) for clave, actor in filas}

    def ligar(self, ligas: Mapping[str, int]) -> None:
        for partido in Partido.objects.filter(clave__in=list(ligas), actor__isnull=True):
            partido.actor_id = ligas[partido.clave]
            partido.save(update_fields=["actor", "actualizado_en"])

    def claves_de_partidos(self) -> frozenset[str]:
        return frozenset(Partido.objects.values_list("clave", flat=True))

    def referencias(self, campana_id: int) -> list[tuple[int, Fraction]]:
        filas = EleccionReferencia.objects.filter(campana_id=campana_id).order_by("eleccion_id")
        return [(int(e), Fraction(p)) for e, p in filas.values_list("eleccion_id", "peso")]

    def resultados_publicados(self, eleccion_id: int) -> list[ResultadoTerritorial]:
        filas = ResultadoTerritorio.objects.filter(
            eleccion_id=eleccion_id, nivel__in=["estado", "municipio", "seccion"]
        ).values_list("nivel", "clave", "municipio", "estimado", "votos", "votacion_total", "participacion")
        return [
            ResultadoTerritorial(
                nivel,
                clave,
                municipio,
                ResultadoReferencia(
                    {k: Fraction(str(v)) for k, v in votos.items()},
                    Fraction(total),
                    Fraction(participacion) if participacion is not None else None,
                    estimado,
                ),
            )
            for nivel, clave, municipio, estimado, votos, total, participacion in filas
        ]

    def listas_nominales(self, cve_ent: str) -> ListasNominales:
        filas = _filas(
            """
            WITH ultimo AS (
                SELECT max(l.fecha_corte) AS fecha
                FROM oro.lista_nominal_seccion l JOIN oro.seccion s ON s.id = l.seccion_id
                WHERE s.cve_ent = %s
            )
            SELECT s.seccion, t.cvegeo, l.total, ultimo.fecha
            FROM oro.lista_nominal_seccion l
            JOIN oro.seccion s ON s.id = l.seccion_id
            JOIN oro.territorio t ON t.id = s.municipio_id
            JOIN ultimo ON l.fecha_corte = ultimo.fecha
            WHERE s.cve_ent = %s
            """,
            [cve_ent, cve_ent],
        )
        por_seccion: dict[str, int] = {}
        por_municipio: dict[str, int] = {}
        for seccion, cvegeo, total, _ in filas:
            por_seccion[str(seccion)] = por_seccion.get(str(seccion), 0) + int(total)
            por_municipio[cvegeo] = por_municipio.get(cvegeo, 0) + int(total)
        return ListasNominales(por_seccion, por_municipio, filas[0][3] if filas else None)

    def municipios(self, cve_ent: str) -> list[str]:
        filas = _filas(
            "SELECT cvegeo FROM oro.territorio WHERE nivel = 'municipio' AND left(cvegeo, 2) = %s ORDER BY 1",
            [cve_ent],
        )
        return [f[0] for f in filas]

    def indicadores_de_necesidad(self, campana_id: int) -> list[IndicadorDeNecesidad]:
        filas = IndicadorNecesidad.objects.filter(campana_id=campana_id).values_list(
            "indicador__clave", "indicador__sentido_id", "indicador__tema__ambito__clave"
        )
        return [IndicadorDeNecesidad(c, s, a) for c, s, a in sorted(filas)]

    def valores_municipales(self, indicador: str) -> dict[str, Fraction | None]:
        return {
            c.cvegeo: (None if c.valor is None or PRECISION_BAJA in c.marcas else Fraction(c.valor))
            for c in LectorLecturaOrm().cifras_de_indicador(indicador, "municipio")
        }

    def cobertura(self, campana_id: int) -> dict[str, CoberturaLeida]:
        filas = _filas(
            """
            SELECT cvegeo, clasificacion, ambitos_propuesta, documentos_base, minimo_documentos,
                   base_suficiente, periodo_inicio, periodo_fin
            FROM lectura.cobertura_municipio WHERE campana_id = %s AND es_candidato
            """,
            [campana_id],
        )
        return {
            f[0]: CoberturaLeida(f[1], frozenset(f[2] or []), f[3], f[4], f[5], f[6], f[7]) for f in filas
        }

    def quejas(self, cve_ent: str, desde: date | None) -> dict[str, int]:
        # Documentos de todos los medios, incluido el medio propio (C-19, 13 nov 2026).
        filas = _filas(
            """
            SELECT cvegeo, count(DISTINCT documento_id) FROM lectura.demanda_municipio
            WHERE left(cvegeo, 2) = %s AND (%s::date IS NULL OR fecha >= %s::date)
            GROUP BY cvegeo
            """,
            [cve_ent, desde, desde],
        )
        return {c: int(n) for c, n in filas}

    def versiones_de_datos(self, campana_id: int, elecciones: Sequence[int]) -> str:
        fila = _filas(
            """
            SELECT
              (SELECT string_agg(id || ':' || version_id, ',' ORDER BY id) FROM oro.eleccion
                WHERE id = ANY(%s)),
              (SELECT max(version_id) FROM oro.lista_nominal_seccion),
              (SELECT string_agg(DISTINCT it.version_id::text, ',')
                 FROM lectura.indicador_territorio it
                 JOIN campana.indicador_necesidad n ON n.indicador_id = it.indicador_id
                WHERE n.campana_id = %s),
              (SELECT min(huella) FROM lectura.cobertura_municipio WHERE campana_id = %s),
              (SELECT count(*) || ':' || coalesce(max(fecha)::text, '') FROM lectura.demanda_municipio)
            """,
            [list(elecciones), campana_id, campana_id],
        )[0]
        return "|".join("" if v is None else str(v) for v in fila)

    def clave_guardada(self, campana_id: int) -> str | None:
        claves = set(
            PrioridadMunicipio.objects.filter(campana_id=campana_id).values_list("clave_calculo", flat=True)
        )
        return claves.pop() if len(claves) == 1 else None

    def guardar(
        self,
        campana_id: int,
        parametros_id: int | None,
        clave: str,
        segmentos: Sequence[FilaSegmento],
        prioridades: Sequence[FilaPrioridad],
    ) -> None:
        with transaction.atomic():
            SegmentoTerritorio.objects.filter(campana_id=campana_id).delete()
            PrioridadMunicipio.objects.filter(campana_id=campana_id).delete()
            SegmentoTerritorio.objects.bulk_create(_segmento(campana_id, parametros_id, f) for f in segmentos)
            PrioridadMunicipio.objects.bulk_create(
                _prioridad(campana_id, parametros_id, clave, f) for f in prioridades
            )

    def escenarios(self, campana_id: int) -> list[EscenarioGuardado]:
        return [
            EscenarioGuardado(
                e.pk,
                e.nombre,
                e.eleccion_base_id,
                tuple(e.partidos),
                {k: Fraction(str(v)) for k, v in e.transferencias.items()},
                e.reparto,
                e.supuestos,
            )
            for e in EscenarioAlianza.objects.filter(campana_id=campana_id).order_by("pk")
        ]

    def guardar_resultado_escenario(
        self,
        campana_id: int,
        escenario_id: int,
        parametros_id: int | None,
        rivales: Sequence[str],
        filas: Sequence[FilaEscenario],
    ) -> None:
        with transaction.atomic():
            EscenarioResultado.objects.filter(escenario_id=escenario_id).delete()
            EscenarioResultado.objects.bulk_create(
                EscenarioResultado(
                    campana_id=campana_id,
                    escenario_id=escenario_id,
                    nivel=f.nivel,
                    clave=f.clave,
                    votos_combinacion=_requerido(f.resultado.votos_combinacion),
                    primer_rival=f.resultado.primer_rival,
                    votos_primer_rival=_requerido(f.resultado.votos_primer_rival),
                    gana=f.resultado.gana,
                    margen_votos=_requerido(f.resultado.margen_votos),
                    estimado=f.resultado.estimado,
                )
                for f in filas
            )
            EscenarioAlianza.objects.filter(pk=escenario_id).update(
                parametros_id=parametros_id, rivales_usados=list(rivales)
            )

    # --- escenarios nuevos
    def existe_eleccion(self, eleccion_id: int) -> bool:
        return Eleccion.objects.filter(pk=eleccion_id).exists()

    def existe_nombre(self, campana_id: int, nombre: str) -> bool:
        return EscenarioAlianza.objects.filter(campana_id=campana_id, nombre=nombre).exists()

    def insertar_escenario(
        self,
        campana_id: int,
        escenario: Escenario,
        nombre: str,
        eleccion_id: int,
        supuestos: str,
        usuario_id: int | None,
    ) -> int:
        fila = EscenarioAlianza.objects.create(
            campana_id=campana_id,
            nombre=nombre,
            eleccion_base_id=eleccion_id,
            partidos=sorted(escenario.partidos),
            transferencias={k: str(decimal(v)) for k, v in sorted(escenario.transferencias.items())},
            reparto=escenario.reparto,
            supuestos=supuestos,
            creado_por=usuario_id,
            actualizado_por=usuario_id,
        )
        return int(fila.pk)


def _segmento(campana_id: int, parametros_id: int | None, f: FilaSegmento) -> SegmentoTerritorio:
    s = f.segmentacion
    c = s.combinado
    return SegmentoTerritorio(
        campana_id=campana_id,
        parametros_id=parametros_id,
        nivel=f.nivel,
        clave=f.clave,
        municipio=f.municipio,
        porcentaje_actual=decimal(c.porcentaje_actual),
        mejor_porcentaje_historico=decimal(c.mejor_porcentaje_historico),
        primer_rival=c.primer_rival,
        porcentaje_primer_rival=decimal(c.porcentaje_primer_rival),
        margen=decimal(s.margen),
        votos_perdidos=decimal(s.votos_perdidos),
        brecha_para_ganar=decimal(s.brecha_para_ganar),
        abstencion=decimal(s.abstencion),
        participacion=decimal(c.participacion),
        lista_nominal=f.lista_nominal,
        segmento=s.segmento,
        rivales={k: str(decimal(v)) for k, v in sorted(c.rivales.items())},
        estimado=c.estimado,
        incompleto=c.incompleto,
        elecciones_usadas=c.elecciones_usadas,
    )


def _prioridad(
    campana_id: int, parametros_id: int | None, clave: str, f: FilaPrioridad
) -> PrioridadMunicipio:
    k = f.componentes
    cob = f.cobertura
    af = f.afinidad
    return PrioridadMunicipio(
        campana_id=campana_id,
        parametros_id=parametros_id,
        cvegeo=f.cvegeo,
        segmento=f.segmento,
        oportunidad=decimal(k.oportunidad),
        peso_electoral=decimal(k.peso_electoral),
        necesidad=decimal(k.necesidad),
        necesidad_marcada=f.necesidad_marcada,
        deficit_atencion=decimal(k.deficit_atencion),
        quejas=decimal(k.quejas),
        quejas_documentos=f.quejas_documentos,
        clasificacion_cobertura=cob.clasificacion if cob else None,
        cobertura_documentos=cob.documentos_base if cob else None,
        cobertura_minimo=cob.minimo_documentos if cob else None,
        cobertura_base_suficiente=cob.base_suficiente if cob else None,
        cobertura_periodo_inicio=cob.periodo_inicio if cob else None,
        cobertura_periodo_fin=cob.periodo_fin if cob else None,
        indice=decimal(f.indice),
        faltantes=list(k.faltantes()),
        afinidad_tematica=decimal(af.valor) if af else None,
        debilidad=af.debilidad if af and af.valor is not None else None,
        temas_afinidad=list(af.temas) if af else [],
        temas_cubiertos=list(af.cubiertos) if af else [],
        estimado=f.estimado,
        incompleto=f.incompleto,
        clave_calculo=clave,
    )
