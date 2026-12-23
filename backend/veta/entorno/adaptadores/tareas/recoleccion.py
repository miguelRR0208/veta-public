"""Tareas de la recolección del discurso (E10, sesión 3): procesar lo pegado y la corrida de prensa."""

from collections.abc import Mapping
from datetime import date, datetime

from django.utils import timezone

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioPrensaOrm
from veta.entorno.adaptadores.red.prensa import FuentePrensaWeb
from veta.entorno.aplicacion import recolectar
from veta.entorno.dominio import programacion
from veta.entorno.puertos.recoleccion import FuentePrensa
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import destinos, seguridad

from ..orm.recoleccion import RecoleccionCampana

FUNCION_PROCESAR = "veta.entorno.adaptadores.tareas.recoleccion.procesar_recoleccion"
FUNCION_CORRER = "veta.entorno.adaptadores.tareas.recoleccion.correr_recoleccion"
OBTENIDO_POR = "recoleccion_programada"


def configuracion() -> recolectar.ConfiguracionRecoleccion:
    return recolectar.ConfiguracionRecoleccion(
        parametros=semillas.parametros(),
        limpieza=semillas.limpieza(),
        columnas=semillas.columnas(),
        vocabulario_publico=semillas.vocabulario_publico(),
        reglas_anonimizacion=semillas.reglas_anonimizacion(),
    )


def procesar_recoleccion(usuario_id: int | None = None, hoy: date | None = None) -> dict[str, object]:
    """Depura a plata (sin tocar lo congelado) y arma lotes con lo nuevo; no sale a la red."""
    config = configuracion()
    avisos = recolectar.pasar_a_plata(RepositorioPrensaOrm(), FuentePrensaWeb(red.cliente_web()), config)
    lotes, mas = recolectar.armar_lotes_con(
        RepositorioCapturaOrm(), config.parametros, hoy or timezone.localdate(), usuario_id
    )()
    return {"lotes": lotes, "avisos": avisos + mas}


def correr_recoleccion(
    desde: date | str,
    hasta: date | str,
    usuario_id: int | None = None,
    campana_id: int | None = None,
    fuente: FuentePrensa | None = None,
) -> dict[str, object]:
    """Una corrida de prensa (a mano o programada). Si se da la campaña, su registro guarda el resultado."""
    desde, hasta = date.fromisoformat(str(desde)), date.fromisoformat(str(hasta))
    config = configuracion()
    resultado = recolectar.correr(
        desde,
        hasta,
        repo=RepositorioPrensaOrm(),
        fuente=fuente or FuentePrensaWeb(red.cliente_web()),
        config=config,
        armar_lotes=recolectar.armar_lotes_con(
            RepositorioCapturaOrm(), config.parametros, timezone.localdate(), usuario_id
        ),
        obtenido_por=OBTENIDO_POR if usuario_id is None else f"usuario:{usuario_id}",
        usuario_id=usuario_id,
    )
    resumen = resultado.resumen()
    # E8, sesión 4: las notas nuevas pasan por el detector de posibles encuestas (bandeja de UI-09).
    from .encuestas import detectar

    resumen["posibles_encuestas"] = detectar()
    if campana_id is not None:
        with seguridad.con_contexto(usuario_id, [campana_id]):
            _anotar(campana_id, hasta, resultado.version_id, resumen, timezone.now())
    return resumen


def _anotar(
    campana_id: int, hasta: date, version_id: int | None, resumen: dict[str, object], momento: datetime
) -> None:
    # C-34: una corrida sin consultas (o con todas fallidas) queda anotada, pero no avanza «buscado hasta».
    defaults: dict[str, object] = {"ultima_corrida": momento, "ultimo_resultado": resumen}
    if resumen.get("valida", True):
        defaults |= {"ultima_hasta": hasta, "ultima_version_id": version_id}
    RecoleccionCampana.objects.update_or_create(campana_id=campana_id, defaults=defaults)


def _ficha_valida(ficha: Mapping[str, object]) -> bool:
    """C-34. Las fichas anteriores al 15 nov no traen «consultas»: valen si encontraron algo."""
    if "consultas" not in ficha:
        return int(str(ficha.get("piezas", 0))) > 0
    return programacion.corrida_valida(int(str(ficha["consultas"])), int(str(ficha.get("errores", 0))))


def recolectar_programada(
    ahora: datetime | None = None,
    campanas: Mapping[int, int] | None = None,
    fuente: FuentePrensa | None = None,
) -> list[int]:
    """Tarea horaria: corre la recolección de las campañas a las que les toca (patrón del recálculo nocturno:
    cada campaña en el contexto de uno de sus miembros, ADR-025). Lo que dos campañas buscan igual no se
    repite: el rango empieza donde terminó la corrida más reciente de cualquiera."""
    ahora = timezone.localtime(ahora or timezone.now())
    dias = configuracion().parametros.dias_tramo
    hechas: list[int] = []
    for campana_id, usuario in (
        campanas if campanas is not None else destinos.campanas_activas_con_miembro()
    ).items():
        with seguridad.con_contexto(usuario, [campana_id]):
            cfg, _ = RecoleccionCampana.objects.get_or_create(campana_id=campana_id)
            if not cfg.activa or not programacion.toca(cfg.dia_semana, cfg.hora, cfg.ultima_corrida, ahora):
                continue
            ultima_hasta, traslape = cfg.ultima_hasta, cfg.traslape_dias
        global_ = red.ultima_corrida(recolectar.FUENTE, recolectar.CONJUNTO)
        if global_ is not None and not _ficha_valida(global_[1]):
            global_ = None  # C-34: una corrida que no buscó nada no cubre a las demás campañas
        hasta_global = (
            date.fromisoformat(str(global_[1]["hasta"])) if global_ and global_[1].get("hasta") else None
        )
        tramo = programacion.rango(ultima_hasta, traslape, ahora.date(), dias, hasta_global)
        if tramo is None and global_ is not None:
            # Otra campaña ya cubrió hasta hoy: se anota esa corrida, sin volver a buscar.
            with seguridad.con_contexto(usuario, [campana_id]):
                hasta = hasta_global or ahora.date()
                _anotar(campana_id, hasta, global_[0], {"reutilizada": global_[0]}, ahora)
        elif tramo is not None:
            correr_recoleccion(tramo[0], tramo[1], None, campana_id, fuente)
        hechas.append(campana_id)
    return hechas
