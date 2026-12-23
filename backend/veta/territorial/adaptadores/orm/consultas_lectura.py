"""Implementación del puerto de lectura: SQL sobre las vistas de `lectura` y el ORM de oro (ADR-014).

Las vistas no son modelos de Django: se leen con SQL parametrizado. La configuración de la campaña pasa por
el ORM, así que la seguridad por fila decide qué ve cada sesión (RT-05). Los nombres de las marcas de calidad
salen del catálogo cerrado D-38 (`oro.dom_tipo_marca`).
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import connection

from veta.territorial.dominio.orden import ConfiguracionAmbito
from veta.territorial.puertos.lectura import (
    AmbitoLeido,
    CifraLeida,
    GeometriaLeida,
    IndicadorEnMapa,
    IndicadorLeido,
    TerritorioDetalle,
    TerritorioResumen,
)

from .campana import AmbitoCampana, IndicadorMapa
from .indicadores import Ambito
from .territorio import Localidad, Municipio, Territorio

NIVELES_CON_FICHA = ("entidad", "municipio")
DECIMALES_GEOJSON = 5  # unos 1.1 m en el ecuador: de sobra para un mapa estatal

_COLUMNAS_CIFRA = """
    it.valor_id, i.clave, it.cvegeo, it.nivel, it.periodo_etiqueta, it.valor, it.cv, it.limite_inferior,
    it.limite_superior, it.marcas, it.valor_estatal, it.diferencia_estatal, it.valor_anterior,
    it.periodo_anterior, it.cambio, it.lugar_estatal, it.total_lugares, it.fuente, it.version_id,
    it.fecha_corte, it.fecha_publicacion, it.metodologia_version, it.metodologia_nota
"""


def _filas(sql: str, parametros: Sequence[Any]) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        return list(cursor.fetchall())


def _cifra(f: tuple[Any, ...]) -> CifraLeida:
    return CifraLeida(
        valor_id=int(f[0]),
        indicador=f[1],
        cvegeo=f[2],
        nivel=f[3],
        periodo=f[4],
        valor=f[5],
        cv=f[6],
        limite_inferior=f[7],
        limite_superior=f[8],
        marcas=tuple(f[9] or ()),
        valor_estatal=f[10],
        diferencia_estatal=f[11],
        valor_anterior=f[12],
        periodo_anterior=f[13],
        cambio=f[14],
        lugar_estatal=None if f[15] is None else int(f[15]),
        total_lugares=None if f[16] is None else int(f[16]),
        fuente=f[17],
        version_id=int(f[18]),
        fecha_corte=f[19],
        fecha_publicacion=f[20],
        metodologia_version=f[21],
        metodologia_nota=f[22],
    )


class LectorLecturaOrm:
    def buscar_territorios(
        self, nombre: str | None, clave: str | None, limite: int
    ) -> list[TerritorioResumen]:
        consulta = Territorio.objects.filter(nivel_id__in=NIVELES_CON_FICHA)
        if clave is not None:
            consulta = consulta.filter(cvegeo__startswith=clave)
        if nombre is not None:
            consulta = consulta.filter(nombre_normalizado__contains=nombre)
        filas = consulta.order_by("cvegeo").values_list("cvegeo", "nombre", "nivel_id", "padre__cvegeo")
        return [TerritorioResumen(c, n, nv, p) for c, n, nv, p in filas[:limite]]

    def territorio(self, cvegeo: str) -> TerritorioDetalle | None:
        t = (
            Territorio.objects.filter(cvegeo=cvegeo, nivel_id__in=NIVELES_CON_FICHA)
            .select_related("padre")
            .first()
        )
        if t is None:
            return None
        municipio = Municipio.objects.filter(territorio=t).values_list("area_km2", "cabecera").first()
        area, cabecera = municipio if municipio is not None else (None, None)
        localidades = (
            Localidad.objects.filter(municipio_id=t.pk)
            if t.nivel_id == "municipio"
            else Localidad.objects.filter(municipio__entidad__cve_ent=t.cvegeo)
        ).count()
        return TerritorioDetalle(
            cvegeo=t.cvegeo,
            nombre=t.nombre,
            nivel=t.nivel_id,
            padre=t.padre.cvegeo if t.padre is not None else None,
            area_km2=area,
            cabecera=cabecera,
            localidades=localidades or None,  # sin ITER cargado no se afirma «0 localidades»
        )

    def ambitos(self) -> list[AmbitoLeido]:
        return [
            AmbitoLeido(clave, nombre, contexto)
            for clave, nombre, contexto in Ambito.objects.order_by("orden").values_list(
                "clave", "nombre", "es_contexto"
            )
        ]

    def indicadores(self) -> list[IndicadorLeido]:
        filas = _filas(
            """
            SELECT i.clave, i.nombre, i.definicion, i.unidad, i.denominador, i.sentido, a.clave, tm.clave,
                   tm.nombre,
                   EXISTS (SELECT 1 FROM lectura.indicador_territorio it
                           WHERE it.indicador_id = i.id AND it.valor IS NOT NULL)
            FROM oro.indicador i
            JOIN oro.tema tm ON tm.id = i.tema_id
            JOIN oro.ambito a ON a.id = tm.ambito_id
            ORDER BY a.orden, tm.clave, i.clave
            """,
            [],
        )
        return [IndicadorLeido(*f) for f in filas]

    def configuracion_ambitos(self, campana_id: int) -> list[ConfiguracionAmbito]:
        filas = AmbitoCampana.objects.filter(campana_id=campana_id).values_list(
            "ambito__clave", "orden", "visible"
        )
        return [ConfiguracionAmbito(clave, orden, visible) for clave, orden, visible in filas]

    def indicadores_mapa(self, campana_id: int) -> list[IndicadorEnMapa]:
        filas = (
            IndicadorMapa.objects.filter(campana_id=campana_id)
            .order_by("orden")
            .values_list("indicador__clave", "por_defecto")
        )
        return [IndicadorEnMapa(clave, por_defecto) for clave, por_defecto in filas]

    def cifras_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        filas = _filas(
            f"""
            WITH ultimo AS (
                SELECT it.indicador_id, it.periodo_inicio, it.metodologia_id
                FROM lectura.indicador_territorio it
                JOIN oro.indicador i ON i.id = it.indicador_id
                WHERE i.clave = %s AND it.nivel = %s
                ORDER BY it.periodo_inicio DESC, it.metodologia_id DESC
                LIMIT 1
            )
            SELECT {_COLUMNAS_CIFRA}
            FROM lectura.indicador_territorio it
            JOIN ultimo u ON u.indicador_id = it.indicador_id AND u.periodo_inicio = it.periodo_inicio
                         AND u.metodologia_id = it.metodologia_id
            JOIN oro.indicador i ON i.id = it.indicador_id
            WHERE it.nivel = %s
            ORDER BY it.cvegeo
            """,  # noqa: S608  columnas fijas; valores como parámetros
            [indicador, nivel, nivel],
        )
        return [_cifra(f) for f in filas]

    def cifras_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        filas = _filas(
            f"""
            SELECT DISTINCT ON (it.indicador_id) {_COLUMNAS_CIFRA}
            FROM lectura.indicador_territorio it
            JOIN oro.territorio t ON t.id = it.territorio_id
            JOIN oro.indicador i ON i.id = it.indicador_id
            WHERE t.cvegeo = %s
            ORDER BY it.indicador_id, it.periodo_inicio DESC, it.metodologia_id DESC
            """,  # noqa: S608  columnas fijas; valores como parámetros
            [cvegeo],
        )
        return [_cifra(f) for f in filas]

    def cifras_historicas_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        filas = _filas(
            f"""
            SELECT {_COLUMNAS_CIFRA}
            FROM lectura.indicador_territorio it
            JOIN oro.territorio t ON t.id = it.territorio_id
            JOIN oro.indicador i ON i.id = it.indicador_id
            WHERE t.cvegeo = %s
            ORDER BY it.indicador_id, it.periodo_inicio DESC, it.metodologia_id DESC
            """,  # noqa: S608  columnas fijas; valores como parámetros
            [cvegeo],
        )
        return [_cifra(f) for f in filas]

    def indicadores_con_dato_municipal(self) -> set[str]:
        filas = _filas(
            """
            SELECT DISTINCT i.clave
            FROM lectura.indicador_territorio it
            JOIN oro.indicador i ON i.id = it.indicador_id
            WHERE it.nivel = 'municipio' AND it.valor IS NOT NULL
            """,
            [],
        )
        return {f[0] for f in filas}

    def cifras_historicas_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        filas = _filas(
            f"""
            SELECT {_COLUMNAS_CIFRA}
            FROM lectura.indicador_territorio it
            JOIN oro.indicador i ON i.id = it.indicador_id
            WHERE i.clave = %s AND it.nivel = %s
            ORDER BY it.cvegeo, it.periodo_inicio, it.metodologia_id
            """,  # noqa: S608  columnas fijas; valores como parámetros
            [indicador, nivel],
        )
        return [_cifra(f) for f in filas]

    def cifra(self, valor_id: int) -> CifraLeida | None:
        filas = _filas(
            f"""
            SELECT {_COLUMNAS_CIFRA}
            FROM lectura.indicador_territorio it
            JOIN oro.indicador i ON i.id = it.indicador_id
            WHERE it.valor_id = %s
            """,  # noqa: S608  columnas fijas; valores como parámetros
            [valor_id],
        )
        return _cifra(filas[0]) if filas else None

    def geometrias(self, nivel: str, nivel_detalle: int) -> list[GeometriaLeida]:
        filas = _filas(
            """
            SELECT g.cvegeo, t.nombre, ST_AsGeoJSON(g.geom_4326, %s)
            FROM lectura.geometria g
            JOIN oro.territorio t ON t.id = g.territorio_id
            WHERE g.nivel = %s AND g.nivel_detalle = %s
            ORDER BY g.cvegeo
            """,
            [DECIMALES_GEOJSON, nivel, nivel_detalle],
        )
        return [GeometriaLeida(*f) for f in filas]

    def distribuciones(self, cvegeo: str) -> dict[str, list[Decimal]]:
        filas = _filas(
            """
            WITH territorio AS (
                SELECT t.id, coalesce(t.padre_id, t.id) AS entidad_id
                FROM oro.territorio t WHERE t.cvegeo = %s
            ),
            mias AS (
                SELECT DISTINCT ON (it.indicador_id) it.indicador_id, it.periodo_etiqueta, it.metodologia_id
                FROM lectura.indicador_territorio it
                JOIN territorio t ON t.id = it.territorio_id
                ORDER BY it.indicador_id, it.periodo_inicio DESC, it.metodologia_id DESC
            )
            SELECT i.clave, array_agg(o.valor ORDER BY o.valor)
            FROM mias m
            JOIN lectura.indicador_territorio o
                 ON o.indicador_id = m.indicador_id AND o.periodo_etiqueta = m.periodo_etiqueta
                AND o.metodologia_id = m.metodologia_id AND o.nivel = 'municipio' AND o.valor IS NOT NULL
            JOIN oro.territorio ot ON ot.id = o.territorio_id
            JOIN territorio t ON ot.padre_id = t.entidad_id
            JOIN oro.indicador i ON i.id = m.indicador_id
            GROUP BY i.clave
            """,
            [cvegeo],
        )
        return {clave: list(valores) for clave, valores in filas}

    def nombres_de_marcas(self) -> dict[str, str]:
        return dict(_filas("SELECT clave, nombre FROM oro.dom_tipo_marca ORDER BY orden, clave", []))
