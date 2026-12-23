"""Tareas de los registros legislativos (IC-11, E10 sesión 5): a pedido, en el `worker` normal."""

from django.conf import settings
from django.utils import timezone
from django_q.tasks import async_task

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioPrensaOrm
from veta.entorno.adaptadores.orm.repositorio_registros import RepositorioRegistrosOrm
from veta.entorno.adaptadores.tareas.recoleccion import configuracion
from veta.entorno.aplicacion import recolectar, registros_oficiales
from veta.ingesta.aplicacion import red

_TAREAS = "veta.entorno.adaptadores.tareas.registros"
OBTENIDO_POR = "registros_legislativos"
ESPERA_SITL_S = 1.5  # pausa del prototipo entre páginas del SITL (t1: Cliente(pausa=1.5))
ESPERA_GACETA_S = 2.0  # t2: Cliente(pausa=2.0)


def _cliente(espera: float) -> red.ClienteWeb:
    return red.cliente_web(max(espera, float(settings.VETA_RED_ESPERA_S)))


def extraer_sin_ancla(pagina: str) -> str:
    import trafilatura

    return trafilatura.extract(pagina, favor_precision=True) or ""


def encolar_inventario(clave: str, usuario_id: int | None) -> None:
    async_task(f"{_TAREAS}.inventariar", clave, usuario_id, task_name=f"sitl-{clave}")


def encolar_gaceta(registro_id: str, usuario_id: int | None) -> None:
    async_task(f"{_TAREAS}.traer_gaceta", registro_id, usuario_id, task_name=f"gaceta-{registro_id}")


def inventariar(
    clave: str, usuario_id: int | None = None, cliente: red.ClienteWeb | None = None
) -> dict[str, object]:
    registros = semillas.registros_legislativos()
    if clave not in registros:
        return {"registro": clave, "errores": [f"No hay registro legislativo «{clave}» en la semilla"]}
    r = registros_oficiales.inventariar(
        registros[clave],
        cliente or _cliente(ESPERA_SITL_S),
        RepositorioRegistrosOrm(),
        obtenido_por=OBTENIDO_POR,
        usuario_id=usuario_id,
        hoy=timezone.localdate(),
    )
    return r.resumen()


def traer_gaceta(
    registro_id: str, usuario_id: int | None = None, cliente: red.ClienteWeb | None = None
) -> dict[str, object]:
    config = configuracion()
    por_actor = {r.actor: r for r in semillas.registros_legislativos().values()}
    r = registros_oficiales.traer_gaceta(
        registro_id,
        por_actor,
        cliente or _cliente(ESPERA_GACETA_S),
        RepositorioRegistrosOrm(),
        RepositorioPrensaOrm(),
        config,
        extraer_sin_ancla=extraer_sin_ancla,
        armar_lotes=recolectar.armar_lotes_con(
            RepositorioCapturaOrm(), config.parametros, timezone.localdate(), usuario_id
        ),
        obtenido_por=OBTENIDO_POR,
        usuario_id=usuario_id,
    )
    return {
        "registro_id": r.registro_id,
        "estado": r.estado,
        "palabras": r.palabras,
        "lotes": r.lotes,
        "mensaje": r.mensaje,
    }
