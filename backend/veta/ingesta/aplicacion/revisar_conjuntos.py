"""Casos de uso del planificador de fuentes (E6, ADR-006, ADR-015, RT-01, RT-18, IC-18).

- `planificar`: cada 15 minutos. Revisa el retraso de todos los conjuntos (aviso `fuente_retrasada`, una
  sola vez) y devuelve los conjuntos automáticos que toca revisar: los que vencieron (aunque el equipo haya
  estado apagado) y los reintentos cuya espera ya pasó. Al encolar deja la hora en la tarea, para no
  encolar dos veces el mismo conjunto.
- `revisar_conjunto`: pregunta a la fuente con el revisor de su mecanismo. Sin el secreto que pide, el
  conjunto queda en pausa con un aviso (sin contar como falla). Una falla se reintenta con espera creciente;
  al agotar los intentos queda en la cola de errores con el aviso `tarea_fallida`.
- `reintentar`: el operador vuelve a encolar un conjunto de la cola de errores.

La red nunca corre dentro de una transacción: solo lo que se escribe después.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

from veta.ingesta.dominio import planificacion as plan
from veta.ingesta.puertos.revision import (
    ConfigConjunto,
    ErrorRevision,
    RegistradorVersiones,
    RepositorioRevision,
    ResultadoRevisor,
    RevisionEnPausa,
    RevisionHecha,
    Revisor,
    Secretos,
)
from veta.plataforma.aplicacion import operacion as servicios
from veta.plataforma.aplicacion import tareas as servicio_tareas
from veta.plataforma.aplicacion.tareas import EstadoTarea

Transaccion = Callable[[], AbstractContextManager[Any]]
PREFIJO_TAREA = "revisar_conjunto:"
REFERENCIA = "bronce.conjunto"
# Mientras una revisión está encolada o corriendo, su reintento no se vuelve a encolar.
ESPERA_EN_CURSO = timedelta(hours=1)


def nombre_tarea(conjunto_id: int) -> str:
    return f"{PREFIJO_TAREA}{conjunto_id}"


class Operacion:
    """Avisos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        servicios.emitir_aviso(tipo, mensaje, **datos)


class Tareas:
    """`operacion.tarea` por el servicio de plataforma; las pruebas la sustituyen por un falso."""

    def leer(self, nombre: str) -> EstadoTarea | None:
        return servicio_tareas.leer_tarea(nombre)

    def guardar(self, tarea: EstadoTarea) -> None:
        servicio_tareas.guardar_tarea(tarea)


class RegistroRevisores:
    """Qué revisor atiende cada mecanismo (M-01 a M-05). Cada adaptador registra el suyo al arrancar."""

    def __init__(self) -> None:
        self._por_mecanismo: dict[str, Revisor] = {}

    def registrar(self, mecanismo: str, revisor: Revisor) -> None:
        self._por_mecanismo[mecanismo] = revisor

    def quitar(self, mecanismo: str) -> None:
        self._por_mecanismo.pop(mecanismo, None)

    def obtener(self, mecanismo: str) -> Revisor | None:
        return self._por_mecanismo.get(mecanismo)


revisores = RegistroRevisores()


def _se_revisa_solo(c: ConfigConjunto, registro: RegistroRevisores) -> bool:
    return (
        c.revision_activa
        and c.permitido
        and plan.es_automatico(c.mecanismo)
        and registro.obtener(c.mecanismo) is not None
        and plan.dias_entre_revisiones(c.ritmo, c.dias_entre_revisiones) is not None
    )


def _revisar_retraso(
    c: ConfigConjunto, ahora: datetime, repo: RepositorioRevision, operacion: Operacion
) -> None:
    atraso = plan.dias_de_retraso(
        ahora.date(), c.ritmo, c.fecha_corte, c.desfase_publicacion_dias, c.tolerancia_retraso_dias
    )
    if atraso is not None and c.estado_fuente in ("al_dia", "manual"):
        repo.cambiar_estado_fuente(c.id, "retrasada")
        operacion.emitir_aviso(
            "fuente_retrasada",
            f"{c.fuente} · {c.nombre}: no ha publicado el periodo siguiente a {c.fecha_corte}"
            f" ({atraso} días de retraso)",
            referencia_tipo=REFERENCIA,
            referencia_id=c.id,
        )
    elif atraso is None and c.estado_fuente == "retrasada":
        repo.cambiar_estado_fuente(c.id, "al_dia" if plan.es_automatico(c.mecanismo) else "manual")


def planificar(
    ahora: datetime,
    *,
    repo: RepositorioRevision,
    registro: RegistroRevisores | None = None,
    tareas: Tareas | None = None,
    operacion: Operacion | None = None,
) -> list[int]:
    registro = registro or revisores
    tareas = tareas or Tareas()
    operacion = operacion or Operacion()
    por_revisar: list[int] = []
    vence: datetime | None
    for c in repo.conjuntos():
        _revisar_retraso(c, ahora, repo, operacion)
        nombre = nombre_tarea(c.id)
        tarea = tareas.leer(nombre)
        if not _se_revisa_solo(c, registro):
            if c.proxima_revision is not None:
                repo.fijar_proxima_revision(c.id, None)
            if tarea is not None and tarea.activa:
                tareas.guardar(replace(tarea, activa=False, proximo_intento=None))
            continue
        tarea = tarea or EstadoTarea(nombre, c.ritmo, referencia_tipo=REFERENCIA, referencia_id=c.id)
        if tarea.proximo_intento is not None:
            # Reintento pendiente: manda sobre el calendario normal.
            vence = tarea.proximo_intento
            encolada = replace(tarea, activa=True, proximo_intento=ahora + ESPERA_EN_CURSO)
        else:
            esperada = plan.publicacion_esperada(c.ritmo, c.fecha_corte, c.desfase_publicacion_dias)
            vence = plan.proxima_revision(
                ahora, c.ritmo, tarea.ultima_ejecucion, c.dias_entre_revisiones, esperada
            )
            encolada = replace(tarea, activa=True, ultima_ejecucion=ahora)
            tarea = replace(tarea, activa=True, programacion=c.ritmo, proxima_ejecucion=vence)
        if c.proxima_revision != (vence.date() if vence else None):
            repo.fijar_proxima_revision(c.id, vence.date() if vence else None)
        if vence is not None and vence <= ahora:
            tareas.guardar(encolada)
            por_revisar.append(c.id)
        else:
            tareas.guardar(tarea)
    return por_revisar


def _fallar(
    c: ConfigConjunto,
    tarea: EstadoTarea,
    ahora: datetime,
    mensaje: str,
    codigo_http: int | None,
    *,
    repo: RepositorioRevision,
    tareas: Tareas,
    operacion: Operacion,
    reintentable: bool = True,
) -> str:
    previos = tarea.intentos if tarea.proximo_intento is not None else 0
    decision = (
        plan.tras_fallo(previos, c.max_intentos)
        if reintentable
        else plan.DecisionFallo(previos + 1, agotado=True, espera=None)
    )
    repo.registrar_revision(
        RevisionHecha(c.id, ahora, "fallo", codigo_http=codigo_http, error=mensaje, intento=decision.intentos)
    )
    if not decision.agotado and decision.espera is not None:
        tareas.guardar(
            replace(tarea, intentos=decision.intentos, proximo_intento=ahora + decision.espera, error=mensaje)
        )
        return "reintento"
    dias = plan.dias_entre_revisiones(c.ritmo, c.dias_entre_revisiones) or 1
    tareas.guardar(
        replace(
            tarea,
            resultado="fallo",
            intentos=decision.intentos,
            proximo_intento=None,
            error=mensaje,
            proxima_ejecucion=ahora + timedelta(days=dias),
        )
    )
    if c.estado_fuente != "fallando":
        repo.cambiar_estado_fuente(c.id, "fallando")
    operacion.emitir_aviso(
        "tarea_fallida",
        f"{c.fuente} · {c.nombre}: la revisión falló {decision.intentos} veces ({mensaje})",
        referencia_tipo=REFERENCIA,
        referencia_id=c.id,
    )
    return "fallo"


def _pausar(
    c: ConfigConjunto,
    tarea: EstadoTarea,
    ahora: datetime,
    error: str,
    mensaje: str,
    tipo_aviso: str,
    *,
    repo: RepositorioRevision,
    tareas: Tareas,
    operacion: Operacion,
) -> str:
    """En pausa hasta que el operador cambie algo: sin contar como falla y con un solo aviso."""
    repo.registrar_revision(RevisionHecha(c.id, ahora, "pausada", error=error))
    tareas.guardar(replace(tarea, proximo_intento=None, intentos=0, error=error))
    if c.estado_fuente != "pausada":
        repo.cambiar_estado_fuente(c.id, "pausada")
        operacion.emitir_aviso(
            tipo_aviso, f"{c.fuente} · {c.nombre}: {mensaje}", referencia_tipo=REFERENCIA, referencia_id=c.id
        )
    return "pausada"


def _esperar_limite(
    c: ConfigConjunto,
    tarea: EstadoTarea,
    ahora: datetime,
    error: ErrorRevision,
    *,
    repo: RepositorioRevision,
    tareas: Tareas,
) -> str:
    """La fuente dijo cuánto esperar (límite de consultas): se reintenta entonces, sin gastar intentos."""
    espera = error.espera or timedelta(0)
    repo.registrar_revision(
        RevisionHecha(c.id, ahora, "fallo", codigo_http=error.codigo_http, error=str(error), intento=1)
    )
    tareas.guardar(replace(tarea, proximo_intento=ahora + espera, error=str(error)))
    return "reintento"


def _abrir_asistida(
    c: ConfigConjunto,
    resultado: ResultadoRevisor,
    ahora: datetime,
    *,
    repo: RepositorioRevision,
    operacion: Operacion,
) -> None:
    """M-03: el catálogo cambió y el archivo se baja a mano; un aviso por cambio. Sin evadir bloqueos."""
    url = resultado.url_navegador or c.punto_acceso
    motivo = resultado.motivo or "descarga asistida"
    if repo.abrir_descarga_asistida(c.id, url, motivo, resultado.huella.metadata_modified, ahora):
        operacion.emitir_aviso(
            "descarga_asistida",
            f"{c.fuente} · {c.nombre}: hay un archivo nuevo que se baja a mano ({motivo}). Bájalo de {url} y"
            " déjalo en la carpeta de entrada con su ficha",
            referencia_tipo=REFERENCIA,
            referencia_id=c.id,
        )


def revisar_conjunto(
    conjunto_id: int,
    ahora: datetime,
    *,
    repo: RepositorioRevision,
    secretos: Secretos,
    registrador: RegistradorVersiones | None,
    registro: RegistroRevisores | None = None,
    tareas: Tareas | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> str:
    """Resultado: sin_cambios, descargada, repetida, asistida, pausada, reintento, fallo u omitida."""
    registro = registro or revisores
    tareas = tareas or Tareas()
    operacion = operacion or Operacion()
    c = repo.conjunto(conjunto_id)
    if c is None or not _se_revisa_solo(c, registro):
        return "omitida"
    revisor = registro.obtener(c.mecanismo)
    if revisor is None:  # no pasa: lo garantiza _se_revisa_solo
        return "omitida"
    nombre = nombre_tarea(c.id)
    tarea = tareas.leer(nombre) or EstadoTarea(
        nombre, c.ritmo, referencia_tipo=REFERENCIA, referencia_id=c.id
    )

    secreto: str | None = None
    if c.secreto_token:
        secreto = secretos.obtener(c.secreto_token)
        if not secreto:
            with transaccion():
                return _pausar(
                    c,
                    tarea,
                    ahora,
                    f"falta {c.secreto_token}",
                    f"en pausa hasta que exista el secreto {c.secreto_token} en el archivo de secretos",
                    "configuracion_incompleta",
                    repo=repo,
                    tareas=tareas,
                    operacion=operacion,
                )

    try:
        resultado = revisor.revisar(c, secreto)
    except RevisionEnPausa as pausa:
        with transaccion():
            return _pausar(
                c,
                tarea,
                ahora,
                str(pausa),
                f"en pausa: {pausa}",
                pausa.tipo_aviso,
                repo=repo,
                tareas=tareas,
                operacion=operacion,
            )
    except ErrorRevision as error:
        with transaccion():
            if error.espera is not None and not error.cuenta_intento:
                return _esperar_limite(c, tarea, ahora, error, repo=repo, tareas=tareas)
            return _fallar(
                c, tarea, ahora, str(error), error.codigo_http, repo=repo, tareas=tareas, operacion=operacion
            )

    if resultado.archivo is not None and registrador is None:
        raise RuntimeError("El revisor bajó un archivo y no hay registrador de versiones conectado")
    registro_version = (
        registrador.registrar(c, resultado.archivo, resultado.huella)
        if resultado.archivo is not None and registrador is not None
        else None
    )
    with transaccion():
        if registro_version is not None and registro_version.estado == "rechazada":
            # El registrador ya avisó por qué (archivo_rechazado); no se reintenta lo que no cambia solo.
            return _fallar(
                c,
                tarea,
                ahora,
                "el archivo descargado fue rechazado al registrarse",
                resultado.codigo_http,
                repo=repo,
                tareas=tareas,
                operacion=operacion,
                reintentable=False,
            )
        if registro_version is not None:
            estado = "descargada" if registro_version.estado == "registrada" else "repetida"
        else:
            estado = "asistida" if resultado.asistida else "sin_cambios"
        repo.registrar_revision(
            RevisionHecha(
                c.id,
                ahora,
                estado,
                huella=resultado.huella,
                criterio=resultado.criterio,
                codigo_http=resultado.codigo_http,
                error="; ".join(resultado.notas) or None,
                version_id=registro_version.version_id if registro_version else None,
            )
        )
        if estado == "asistida":
            _abrir_asistida(c, resultado, ahora, repo=repo, operacion=operacion)
        tareas.guardar(replace(tarea, resultado="ok", intentos=0, proximo_intento=None, error=None))
        if c.estado_fuente in ("fallando", "pausada"):
            repo.cambiar_estado_fuente(c.id, "al_dia")
    return estado


def revisar_ahora(
    conjunto_id: int,
    ahora: datetime,
    *,
    repo: RepositorioRevision,
    registro: RegistroRevisores | None = None,
    tareas: Tareas | None = None,
) -> bool:
    """El operador pide revisar ya (UI-11, decisión del 6 nov). Solo los que se revisan solos: un conjunto
    sin permiso, con la revisión apagada o manual no sale a la red por este botón. Deja la tarea como en curso
    (para que el planificador no la encole otra vez) y sin intentos; quien llama encola la revisión."""
    registro = registro or revisores
    tareas = tareas or Tareas()
    c = repo.conjunto(conjunto_id)
    if c is None or not _se_revisa_solo(c, registro):
        return False
    nombre = nombre_tarea(c.id)
    tarea = tareas.leer(nombre) or EstadoTarea(
        nombre, c.ritmo, referencia_tipo=REFERENCIA, referencia_id=c.id
    )
    tareas.guardar(replace(tarea, activa=True, ultima_ejecucion=ahora, intentos=0, proximo_intento=None))
    return True


def reintentar(conjunto_id: int, *, tareas: Tareas | None = None) -> bool:
    """Saca un conjunto de la cola de errores: el planificador lo encola en su siguiente vuelta."""
    tareas = tareas or Tareas()
    tarea = tareas.leer(nombre_tarea(conjunto_id))
    if tarea is None:
        return False
    tareas.guardar(replace(tarea, intentos=0, proximo_intento=None, ultima_ejecucion=None, resultado=None))
    return True
