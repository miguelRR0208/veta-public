"""API de VETA con Django Ninja (ADR-011). Cada módulo aporta su router; todas las rutas exigen sesión con
segundo factor. La documentación interactiva solo la ve un usuario verificado; el esquema para generar los
tipos de TypeScript se exporta con `python manage.py instantanea_openapi`."""

from django_otp.decorators import otp_required
from ninja import NinjaAPI

from veta.entorno.adaptadores.api.captura import router as router_captura
from veta.entorno.adaptadores.api.conversacion import router as router_conversacion
from veta.entorno.adaptadores.api.discurso import router as router_entorno
from veta.entorno.adaptadores.api.encuestas import router as router_encuestas
from veta.entorno.adaptadores.api.extraccion import router as router_extraccion
from veta.entorno.adaptadores.api.verificacion import router as router_verificacion
from veta.entorno.adaptadores.api.volumen import router as router_volumen
from veta.entregables.adaptadores.api.exportaciones import router as router_entregables
from veta.gira.adaptadores.api.estado import router as router_gira_estado
from veta.gira.adaptadores.api.visitas import router as router_gira
from veta.hallazgos.adaptadores.api.bandeja import router as router_bandeja
from veta.hallazgos.adaptadores.api.evidencia import router as router_hallazgos
from veta.hallazgos.adaptadores.api.notas import router as router_notas
from veta.plataforma.adaptadores.api.autenticacion import sesion_con_segundo_factor
from veta.plataforma.adaptadores.api.sesion import router as router_sesion
from veta.territorial.adaptadores.api.campana_electoral import router as router_campana
from veta.territorial.adaptadores.api.comparar import router as router_comparar
from veta.territorial.adaptadores.api.destacados import router as router_destacados
from veta.territorial.adaptadores.api.electoral import router as router_electoral
from veta.territorial.adaptadores.api.mi_estado import router as router_mi_estado
from veta.territorial.adaptadores.api.tablero import router as router_tablero
from veta.territorial.adaptadores.api.territorio import router as router_territorial

api = NinjaAPI(
    title="VETA",
    version="0.1.0",
    description="API de consulta de VETA para la SPA. Uso interno.",
    auth=sesion_con_segundo_factor,
    docs_decorator=otp_required,
    urls_namespace="api",
)
api.add_router("/", router_sesion)
api.add_router("/", router_territorial)
api.add_router("/", router_comparar)
api.add_router("/", router_tablero)
api.add_router("/", router_mi_estado)
api.add_router("/", router_electoral)
api.add_router("/", router_campana)
api.add_router("/", router_entorno)
api.add_router("/", router_verificacion)
api.add_router("/", router_conversacion)
api.add_router("/", router_volumen)
api.add_router("/", router_gira)
api.add_router("/", router_gira_estado)
api.add_router("/", router_hallazgos)
api.add_router("/", router_bandeja)
api.add_router("/", router_notas)
api.add_router("/", router_destacados)
api.add_router("/", router_entregables)
api.add_router("/", router_captura)
api.add_router("/", router_extraccion)  # C-61: exportar lote y subir extracción
api.add_router("/", router_encuestas)
