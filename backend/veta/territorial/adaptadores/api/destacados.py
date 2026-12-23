"""«Lo que destaca» de un territorio para la ficha (UI-04; RF-M1-04; E5, decisión AF).

Sigue la configuración de la campaña activa (lugares extremos y percentil de cambio): sin campaña activa
responde 403. Cada destacado trae su explicación en texto llano y el `valor_id` para abrir de dónde sale la
cifra (`GET /api/dato/{valor_id}`). Describe, no interpreta (R11).
"""

from django.http import HttpRequest
from ninja import Path, Router, Schema

from ..orm.destacados import Destacado
from .campana_electoral import SIN_CAMPANA, _activa

router = Router(tags=["campaña"])
NOTA = "Sigue la configuración de la campaña: cuántos lugares cuentan como extremo y qué cambio es fuerte."


class DestacadoSalida(Schema):
    indicador_clave: str
    indicador: str
    regla: str
    explicacion: str
    valor_id: int
    marcas: list[str]


@router.get(
    "/destacados/{cvegeo}",
    response={200: list[DestacadoSalida], **SIN_CAMPANA},
    summary="Lo que destaca de un municipio, con la configuración de la campaña activa",
    description=NOTA,
)
def destacados(request: HttpRequest, cvegeo: str = Path(..., max_length=5)) -> list[DestacadoSalida]:
    campana = _activa(request)
    filas = (
        Destacado.objects.filter(campana_id=campana, territorio__cvegeo=cvegeo)
        .select_related("indicador")
        .order_by("indicador__clave", "regla")
    )
    return [
        DestacadoSalida(
            indicador_clave=d.indicador.clave,
            indicador=d.indicador.nombre,
            regla=d.regla,
            explicacion=d.explicacion,
            valor_id=d.valor_id,
            marcas=list(d.marcas or ()),
        )
        for d in filas
    ]
