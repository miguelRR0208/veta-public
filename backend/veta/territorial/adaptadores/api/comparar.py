"""Rutas de E7, Sesión 3: el comparador de municipios y las capas PMTiles (RF-M1-05, UI-05, ADR-004).

Todas exigen sesión con segundo factor (lo pone la API). El comparador muestra los mismos
indicadores y periodos para cada territorio; los indicadores solo estatales se muestran como
dato estatal, nunca como dato municipal (Q10). Las capas son las teselas del volumen `tiles`:
su manifiesto dice qué hay generado y con qué huella; los archivos los sirve `/tiles/<archivo>`
con rangos, como el mapa base.
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.http import HttpRequest
from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from veta.territorial.aplicacion.comparar import comparar_territorios
from veta.territorial.aplicacion.consultas_lectura import NoEncontrado
from veta.territorial.dominio.teselas import MANIFIESTO_CAPAS

from ..orm.consultas_lectura import LectorLecturaOrm
from ..orm.semillas_sin_dato import leer as leer_sin_dato

router = Router(tags=["territorial"])


def _texto(valor: Decimal | None) -> str | None:
    """Decimal exacto como texto, sin ceros de relleno ni notación científica."""
    if valor is None:
        return None
    normalizado = valor.normalize()
    return format(normalizado if normalizado != 0 else Decimal(0), "f")


def _fecha(texto: str | None) -> date | None:
    return date.fromisoformat(texto) if texto else None


class ValorComparadoSalida(Schema):
    territorio: str
    valor: str | None
    presentacion: str = Field(description="municipal, estatal o sin_dato")
    motivo: str | None
    fecha_corte: date | None
    fuente: str | None
    marcas: list[str] = Field(
        default_factory=list,
        description="Marcas de calidad del dato (precision_baja, cuestionado…); siempre visibles (R11)",
    )


class FilaCompararSalida(Schema):
    indicador: str
    nombre: str
    unidad: str | None
    periodo: str | None
    es_estatal: bool
    fuente: str | None
    motivo: str | None
    valores: list[ValorComparadoSalida]


class TerritorioComparadoSalida(Schema):
    cvegeo: str
    nombre: str
    nivel: str


class CompararSalida(Schema):
    territorios: list[TerritorioComparadoSalida]
    filas: list[FilaCompararSalida]


class CapaSalida(Schema):
    capa: str
    archivo: str
    url: str = Field(description="Ruta en /tiles/ que sirve la tesela")
    sha256: str
    bytes: int
    origen: str
    fuente: str
    licencia: str
    version_id: int


@router.get(
    "/comparar",
    response={200: CompararSalida, 400: dict[str, str], 404: dict[str, str]},
    summary="Comparador de 2 a 4 municipios, o de municipio contra estado (mismos indicadores y periodos)",
)
def comparar(
    request: HttpRequest,
    territorios: str = Query(..., description="Claves separadas por comas, de 2 a 4"),
    indicadores: str = Query("", description="Claves I-nnn separadas por comas; vacío = todas"),
) -> CompararSalida:
    claves = [t.strip() for t in territorios.split(",") if t.strip()]
    pedidos = [i.strip() for i in indicadores.split(",") if i.strip()] or None
    try:
        resultado = comparar_territorios(claves, pedidos, lector=LectorLecturaOrm(), sin_dato=leer_sin_dato())
    except NoEncontrado as error:
        raise HttpError(404, str(error)) from error
    except ValueError as error:
        raise HttpError(400, str(error)) from error
    return CompararSalida(
        territorios=[
            TerritorioComparadoSalida(cvegeo=t.cvegeo, nombre=t.nombre, nivel=t.nivel)
            for t in resultado.territorios
        ],
        filas=[
            FilaCompararSalida(
                indicador=f.indicador,
                nombre=f.nombre,
                unidad=f.unidad,
                periodo=f.periodo,
                es_estatal=f.es_estatal,
                fuente=f.fuente,
                motivo=f.motivo,
                valores=[
                    ValorComparadoSalida(
                        territorio=v.territorio,
                        valor=_texto(v.valor),
                        presentacion=v.presentacion,
                        motivo=v.motivo,
                        fecha_corte=_fecha(v.fecha_corte),
                        fuente=v.fuente,
                        marcas=list(v.marcas),
                    )
                    for v in f.valores
                ],
            )
            for f in resultado.filas
        ],
    )


@router.get(
    "/capas",
    response=list[CapaSalida],
    summary="Capas PMTiles de E7 generadas, con su huella y su origen (vacío si no hay ninguna)",
)
def capas(request: HttpRequest) -> list[CapaSalida]:
    ruta = Path(settings.VETA_TILES_DIR) / MANIFIESTO_CAPAS
    if not ruta.exists():
        return []
    manifiesto = json.loads(ruta.read_text(encoding="utf-8"))
    return [
        CapaSalida(
            capa=capa,
            archivo=entrada["archivo"],
            url=f"/tiles/{entrada['archivo']}",
            sha256=entrada["sha256"],
            bytes=entrada["bytes"],
            origen=entrada["origen"],
            fuente=entrada["fuente"],
            licencia=entrada["licencia"],
            version_id=entrada["version_id"],
        )
        for capa, entrada in sorted(manifiesto.get("capas", {}).items())
    ]
