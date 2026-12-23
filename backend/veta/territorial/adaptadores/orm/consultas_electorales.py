"""Implementación del puerto de lectura electoral (E3, commit 10): ORM sobre `lectura.resultado_territorio` y
oro, y SQL parametrizado sobre las vistas de geometría (`lectura.geometria` para municipios y
`lectura.geometria_electoral` para secciones del marco provisional)."""

from decimal import Decimal
from typing import Any

from veta.territorial.aplicacion.consolidar_marco import ACUERDO_PROVISIONAL
from veta.territorial.aplicacion.consultas_electorales import (
    CandidaturaLeida,
    EleccionResumen,
    GeometriaClave,
    PartidoLeido,
    ResultadoLeido,
)

from .consultas_lectura import DECIMALES_GEOJSON, _filas
from .electoral import Candidatura, Eleccion, MarcoElectoral, OpcionBoleta, OpcionBoletaPartido
from .lectura_electoral import ResultadoTerritorio
from .territorio import Territorio


def _decimales(valores: dict[str, Any]) -> dict[str, Decimal]:
    return {k: Decimal(str(v)) for k, v in valores.items()}


def _resultado(r: ResultadoTerritorio) -> ResultadoLeido:
    return ResultadoLeido(
        eleccion_id=r.eleccion_id,
        nivel=r.nivel,
        clave=r.clave,
        municipio=r.municipio,
        estimado=r.estimado,
        total_votos=r.total_votos,
        participacion=r.participacion,
        lista_nominal=r.lista_nominal,
        casillas=r.casillas,
        anuladas=r.anuladas,
        actas_rp=r.actas_rp,
        marcadas=r.marcadas,
        porcentajes=_decimales(r.porcentajes),
        votos=_decimales(r.votos),
        primero=r.primero,
        segundo=r.segundo,
        margen=r.margen,
    )


class LectorElectoralOrm:
    def elecciones(self) -> list[EleccionResumen]:
        partidos: dict[int, dict[str, str]] = {}
        for eleccion_id, clave, nombre in OpcionBoletaPartido.objects.values_list(
            "opcion_boleta__eleccion_id", "partido__clave", "partido__nombre"
        ).order_by("partido__clave"):
            partidos.setdefault(eleccion_id, {})[clave] = nombre
        independientes: dict[int, list[str]] = {}
        for eleccion_id, columna in (
            OpcionBoleta.objects.filter(tipo_id="independiente")
            .values_list("eleccion_id", "clave_columna")
            .order_by("clave_columna")
        ):
            independientes.setdefault(eleccion_id, []).append(columna)
        salida = []
        for e in Eleccion.objects.select_related("cargo", "marco", "version__conjunto__fuente").order_by(
            "anio", "cargo"
        ):
            fuente = e.version.conjunto.fuente
            salida.append(
                EleccionResumen(
                    id=e.pk,
                    cargo=e.cargo_id,
                    cargo_nombre=e.cargo.nombre,
                    anio=e.anio,
                    proceso=e.proceso,
                    fecha_jornada=e.fecha_jornada,
                    estimado_por_seccion=e.marco.acuerdo != ACUERDO_PROVISIONAL,
                    partidos=tuple(PartidoLeido(c, n) for c, n in partidos.get(e.pk, {}).items()),
                    independientes=tuple(independientes.get(e.pk, [])),
                    fuente=fuente.siglas or fuente.institucion,
                    version_id=e.version_id,
                )
            )
        return salida

    def resultados(
        self,
        nivel: str,
        *,
        eleccion_id: int | None = None,
        clave: str | None = None,
        municipio: str | None = None,
    ) -> list[ResultadoLeido]:
        consulta = ResultadoTerritorio.objects.filter(nivel=nivel)
        if eleccion_id is not None:
            consulta = consulta.filter(eleccion_id=eleccion_id)
        if clave is not None:
            consulta = consulta.filter(clave=clave)
        if municipio is not None:
            consulta = consulta.filter(municipio=municipio)
        return [_resultado(r) for r in consulta.order_by("eleccion_id", "clave")]

    def columnas_por_territorio(
        self, eleccion_id: int, municipio: str | None
    ) -> list[tuple[str, str, str, int]]:
        """Votos por columna de la boleta, por municipio o, con `municipio`, por sección de ese municipio, de
        las casillas que cuentan (mayoría relativa, no anuladas), para la planilla ganadora (C-23)."""
        return [
            (str(t), c, tipo, int(v))
            for t, c, tipo, v in _filas(
                """
                SELECT CASE WHEN %s::text IS NULL THEN t.cvegeo ELSE s.seccion::text END,
                       ob.clave_columna, ob.tipo, sum(rc.votos)
                FROM oro.resultado_casilla rc
                JOIN oro.casilla c ON c.id = rc.casilla_id
                JOIN oro.opcion_boleta ob ON ob.id = rc.opcion_boleta_id
                JOIN oro.territorio t ON t.id = c.municipio_id
                LEFT JOIN oro.seccion s ON s.id = c.seccion_id
                WHERE c.eleccion_id = %s AND c.principio = 'mr' AND NOT c.anulada
                  AND (%s::text IS NULL OR t.cvegeo = %s)
                  AND (%s::text IS NULL OR s.seccion IS NOT NULL)
                GROUP BY 1, 2, 3
                """,
                [municipio, eleccion_id, municipio, municipio, municipio],
            )
        ]

    def geometria_municipios(self, detalle: int) -> list[GeometriaClave]:
        filas = _filas(
            """
            SELECT g.cvegeo, t.nombre, ST_AsGeoJSON(g.geom_4326, %s)
            FROM lectura.geometria g
            JOIN oro.territorio t ON t.id = g.territorio_id
            WHERE g.nivel = 'municipio' AND g.nivel_detalle = %s
            ORDER BY g.cvegeo
            """,
            [DECIMALES_GEOJSON, detalle],
        )
        return [GeometriaClave(*f) for f in filas]

    def geometria_secciones(self, municipio: str, detalle: int) -> list[GeometriaClave]:
        return self._geometria_electoral("seccion", detalle, municipio)

    def geometria_distritos(self, detalle: int) -> list[GeometriaClave]:
        return self._geometria_electoral("distrito_local", detalle, None)

    def _geometria_electoral(self, nivel: str, detalle: int, municipio: str | None) -> list[GeometriaClave]:
        marco = (
            MarcoElectoral.objects.filter(acuerdo=ACUERDO_PROVISIONAL).values_list("pk", flat=True).first()
        )
        if marco is None:
            return []
        filas = _filas(
            """
            SELECT g.clave, ST_AsGeoJSON(g.geom_4326, %s)
            FROM lectura.geometria_electoral g
            WHERE g.marco_id = %s AND g.nivel = %s AND g.nivel_detalle = %s
              AND (%s::text IS NULL OR g.municipio = %s)
            ORDER BY g.clave
            """,
            [DECIMALES_GEOJSON, marco, nivel, detalle, municipio, municipio],
        )
        prefijo = "Sección" if nivel == "seccion" else "Distrito local"
        return [GeometriaClave(str(clave), f"{prefijo} {clave}", geojson) for clave, geojson in filas]

    def nombre_territorio(self, nivel: str, clave: str) -> str | None:
        if nivel in ("estado", "municipio"):
            return Territorio.objects.filter(cvegeo=clave).values_list("nombre", flat=True).first()
        return f"Sección {clave}" if nivel == "seccion" else f"Distrito local {clave}"

    def nombres_municipios(self) -> dict[str, str]:
        return dict(Territorio.objects.filter(nivel_id="municipio").values_list("cvegeo", "nombre"))

    def candidaturas_de_actor(self, actor: str) -> list[CandidaturaLeida]:
        return [
            CandidaturaLeida(
                c.eleccion_id,
                c.demarcacion_nivel,
                c.demarcacion_clave,
                tuple(c.partidos),
                c.opcion_columna,
                c.nombre_candidatura,
            )
            for c in Candidatura.objects.filter(actor__clave=actor).order_by(
                "eleccion__anio", "eleccion__cargo"
            )
        ]

    def actores_con_candidatura(self) -> list[tuple[str, str]]:
        return list(
            Candidatura.objects.filter(actor__isnull=False)
            .values_list("actor__clave", "actor__nombre")
            .distinct()
            .order_by("actor__nombre")
        )
