"""Unidad: planificador y revisión de conjuntos con falsos (E6, sesión 1).

- Solo se encolan los conjuntos automáticos, activos, permitidos y con revisor; M-06 a M-08 nunca.
- Un conjunto vencido (equipo apagado) se encola una sola vez; un reintento manda sobre el calendario.
- Sin secreto: pausa con un solo aviso, sin contar como falla.
- Fallas: reintento con espera creciente; al agotarse, cola de errores y aviso `tarea_fallida`.
- Fuente retrasada: aviso una sola vez; vuelve al día cuando deja de estarlo.
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from veta.ingesta.aplicacion import revisar_conjuntos as rc
from veta.ingesta.dominio import planificacion as plan
from veta.ingesta.dominio.planificacion import Huella
from veta.ingesta.puertos.revision import (
    ArchivoObtenido,
    ConfigConjunto,
    ErrorRevision,
    Registro,
    ResultadoRevisor,
    RevisionHecha,
)
from veta.plataforma.aplicacion.tareas import EstadoTarea

AHORA = datetime(2026, 11, 6, 12, tzinfo=UTC)


def _conjunto(**cambios: Any) -> ConfigConjunto:
    base = ConfigConjunto(
        id=5,
        fuente="F-09",
        nombre="Monitor de sequía",
        mecanismo="M-01",
        ritmo="quincenal",
        permitido=True,
        revision_activa=True,
        punto_acceso="https://ejemplo.invalid/archivo.csv",
        estado_fuente="al_dia",
    )
    return replace(base, **cambios)


@dataclass
class RepoFalso:
    lista: list[ConfigConjunto]
    revisiones: list[RevisionHecha] = field(default_factory=list)
    estados: dict[int, str] = field(default_factory=dict)
    proximas: dict[int, date | None] = field(default_factory=dict)
    asistidas: dict[tuple[int, datetime | None], tuple[str, str]] = field(default_factory=dict)

    def conjuntos(self) -> list[ConfigConjunto]:
        return [replace(c, estado_fuente=self.estados.get(c.id, c.estado_fuente)) for c in self.lista]

    def conjunto(self, conjunto_id: int) -> ConfigConjunto | None:
        return next((c for c in self.conjuntos() if c.id == conjunto_id), None)

    def registrar_revision(self, revision: RevisionHecha) -> None:
        self.revisiones.append(revision)

    def cambiar_estado_fuente(self, conjunto_id: int, estado: str) -> None:
        self.estados[conjunto_id] = estado

    def fijar_proxima_revision(self, conjunto_id: int, fecha: date | None) -> None:
        self.proximas[conjunto_id] = fecha

    def abrir_descarga_asistida(
        self,
        conjunto_id: int,
        url_navegador: str,
        motivo: str,
        metadata_modified: datetime | None,
        momento: datetime,
    ) -> bool:
        clave = (conjunto_id, metadata_modified)
        if clave in self.asistidas:
            return False
        self.asistidas[clave] = (url_navegador, motivo)
        return True


class TareasFalsas(rc.Tareas):
    def __init__(self) -> None:
        self.filas: dict[str, EstadoTarea] = {}

    def leer(self, nombre: str) -> EstadoTarea | None:
        return self.filas.get(nombre)

    def guardar(self, tarea: EstadoTarea) -> None:
        self.filas[tarea.nombre] = tarea


class OperacionFalsa(rc.Operacion):
    def __init__(self) -> None:
        self.avisos: list[str] = []

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        self.avisos.append(tipo)


@dataclass
class RevisorFalso:
    resultados: list[ResultadoRevisor | ErrorRevision]
    secretos_vistos: list[str | None] = field(default_factory=list)

    def revisar(self, conjunto: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
        self.secretos_vistos.append(secreto)
        r = self.resultados.pop(0)
        if isinstance(r, ErrorRevision):
            raise r
        return r


@dataclass
class RegistradorFalso:
    estado: str = "registrada"
    llamadas: int = 0

    def registrar(self, conjunto: ConfigConjunto, archivo: ArchivoObtenido, huella: Huella) -> Registro:
        self.llamadas += 1
        return Registro(self.estado, 77 if self.estado != "rechazada" else None)


class SecretosFalsos:
    def __init__(self, valores: dict[str, str]) -> None:
        self.valores = valores

    def obtener(self, nombre: str) -> str | None:
        return self.valores.get(nombre)


def _registro(revisor: RevisorFalso | None = None) -> rc.RegistroRevisores:
    registro = rc.RegistroRevisores()
    registro.registrar("M-01", revisor or RevisorFalso([]))
    return registro


def test_solo_se_encolan_los_conjuntos_que_se_revisan_solos() -> None:
    lista = [
        _conjunto(id=1),
        _conjunto(id=2, revision_activa=False),
        _conjunto(id=3, permitido=False),
        _conjunto(id=4, mecanismo="M-08"),  # archivo aportado: nunca
        _conjunto(id=6, mecanismo="M-02"),  # sin revisor registrado todavía
        _conjunto(id=7, ritmo="por_eleccion"),
    ]
    tareas = TareasFalsas()
    ids = rc.planificar(
        AHORA, repo=RepoFalso(lista), registro=_registro(), tareas=tareas, operacion=OperacionFalsa()
    )
    assert ids == [1]
    # Una segunda vuelta, antes de que termine la revisión, no lo vuelve a encolar.
    assert rc.planificar(AHORA, repo=RepoFalso(lista), registro=_registro(), tareas=tareas) == []
    siguiente = AHORA + timedelta(days=plan.dias_entre_revisiones("quincenal", None) or 0)
    assert tareas.filas[rc.nombre_tarea(1)].proxima_ejecucion == siguiente
    assert rc.planificar(siguiente, repo=RepoFalso(lista), registro=_registro(), tareas=tareas) == [1]


def test_conjunto_desactivado_desactiva_su_tarea() -> None:
    tareas = TareasFalsas()
    rc.planificar(AHORA, repo=RepoFalso([_conjunto()]), registro=_registro(), tareas=tareas)
    rc.planificar(
        AHORA, repo=RepoFalso([_conjunto(revision_activa=False)]), registro=_registro(), tareas=tareas
    )
    assert tareas.filas[rc.nombre_tarea(5)].activa is False


def test_sin_cambios_y_descarga() -> None:
    revisor = RevisorFalso(
        [
            ResultadoRevisor(Huella(etag='"a"'), codigo_http=304, criterio="etag"),
            ResultadoRevisor(
                Huella(etag='"b"'), archivo=ArchivoObtenido(Path("descargas/x.csv"), "x.csv"), codigo_http=200
            ),
        ]
    )
    repo, tareas, registrador = RepoFalso([_conjunto()]), TareasFalsas(), RegistradorFalso()
    comun: dict[str, Any] = {
        "repo": repo,
        "secretos": SecretosFalsos({}),
        "registrador": registrador,
        "registro": _registro(revisor),
        "tareas": tareas,
        "operacion": OperacionFalsa(),
    }
    assert rc.revisar_conjunto(5, AHORA, **comun) == "sin_cambios"
    assert rc.revisar_conjunto(5, AHORA, **comun) == "descargada"
    assert registrador.llamadas == 1
    assert [r.resultado for r in repo.revisiones] == ["sin_cambios", "descargada"]
    assert repo.revisiones[-1].version_id == 77
    assert tareas.filas[rc.nombre_tarea(5)].resultado == "ok"


def test_sin_secreto_queda_en_pausa_con_un_solo_aviso() -> None:
    c = _conjunto(mecanismo="M-01", secreto_token="VETA_TOKEN_BANXICO")
    repo, operacion = RepoFalso([c]), OperacionFalsa()
    revisor = RevisorFalso([ResultadoRevisor(Huella())])
    comun: dict[str, Any] = {
        "repo": repo,
        "registrador": RegistradorFalso(),
        "registro": _registro(revisor),
        "tareas": TareasFalsas(),
        "operacion": operacion,
    }
    assert rc.revisar_conjunto(5, AHORA, secretos=SecretosFalsos({}), **comun) == "pausada"
    assert rc.revisar_conjunto(5, AHORA, secretos=SecretosFalsos({}), **comun) == "pausada"
    assert operacion.avisos == ["configuracion_incompleta"]
    assert revisor.secretos_vistos == []  # sin secreto no hay petición
    assert (
        rc.revisar_conjunto(5, AHORA, secretos=SecretosFalsos({"VETA_TOKEN_BANXICO": "t"}), **comun)
        == "sin_cambios"
    )
    assert revisor.secretos_vistos == ["t"]
    assert repo.estados[5] == "al_dia"


def test_fallas_reintentan_con_espera_y_al_agotarse_van_a_la_cola_de_errores() -> None:
    maximo = 3
    c = _conjunto(max_intentos=maximo)
    revisor = RevisorFalso([ErrorRevision("tiempo agotado", 504) for _ in range(maximo)])
    repo, tareas, operacion = RepoFalso([c]), TareasFalsas(), OperacionFalsa()
    comun: dict[str, Any] = {
        "repo": repo,
        "secretos": SecretosFalsos({}),
        "registrador": RegistradorFalso(),
        "registro": _registro(revisor),
        "tareas": tareas,
        "operacion": operacion,
    }
    momento = AHORA
    resultados = []
    for _ in range(maximo):
        resultados.append(rc.revisar_conjunto(5, momento, **comun))
        tarea = tareas.filas[rc.nombre_tarea(5)]
        if tarea.proximo_intento is not None:
            assert tarea.proximo_intento - momento == plan.espera_reintento(tarea.intentos)
            # El planificador lo encola cuando vence la espera.
            momento = tarea.proximo_intento
            assert rc.planificar(momento, repo=repo, registro=_registro(revisor), tareas=tareas) == [5]
    assert resultados == ["reintento"] * (maximo - 1) + ["fallo"]
    tarea = tareas.filas[rc.nombre_tarea(5)]
    assert tarea.en_cola_de_errores and tarea.intentos == maximo
    assert operacion.avisos == ["tarea_fallida"]
    assert repo.estados[5] == "fallando"
    assert [r.intento for r in repo.revisiones] == list(range(1, maximo + 1))

    assert rc.reintentar(5, tareas=tareas)
    assert rc.planificar(momento, repo=repo, registro=_registro(revisor), tareas=tareas) == [5]


def test_archivo_rechazado_no_se_reintenta() -> None:
    revisor = RevisorFalso(
        [ResultadoRevisor(Huella(), archivo=ArchivoObtenido(Path("descargas/x.csv"), "x.csv"))]
    )
    tareas, operacion = TareasFalsas(), OperacionFalsa()
    r = rc.revisar_conjunto(
        5,
        AHORA,
        repo=RepoFalso([_conjunto()]),
        secretos=SecretosFalsos({}),
        registrador=RegistradorFalso("rechazada"),
        registro=_registro(revisor),
        tareas=tareas,
        operacion=operacion,
    )
    assert r == "fallo"
    assert tareas.filas[rc.nombre_tarea(5)].en_cola_de_errores
    assert operacion.avisos == ["tarea_fallida"]


def test_fuente_retrasada_avisa_una_vez_y_vuelve_al_dia() -> None:
    corte = date(2026, 8, 31)
    c = _conjunto(mecanismo="M-08", ritmo="mensual", fecha_corte=corte, desfase_publicacion_dias=20)
    esperada = plan.publicacion_esperada("mensual", corte, 20)
    assert esperada is not None
    tarde = datetime.combine(
        esperada + timedelta(days=c.tolerancia_retraso_dias + 1), datetime.min.time(), UTC
    )
    repo, operacion = RepoFalso([c]), OperacionFalsa()
    rc.planificar(tarde, repo=repo, registro=_registro(), tareas=TareasFalsas(), operacion=operacion)
    rc.planificar(tarde, repo=repo, registro=_registro(), tareas=TareasFalsas(), operacion=operacion)
    assert operacion.avisos == ["fuente_retrasada"]
    assert repo.estados[5] == "retrasada"
    # Llega el periodo siguiente: deja de estar retrasada (M-08 vuelve a «manual»).
    repo.lista = [replace(c, fecha_corte=plan.sumar_periodo(corte, "mensual"))]
    rc.planificar(tarde, repo=repo, registro=_registro(), tareas=TareasFalsas(), operacion=operacion)
    assert repo.estados[5] == "manual"


def test_m03_abre_una_descarga_asistida_y_avisa_una_vez() -> None:
    """Sesión 3: el catálogo cambió y el archivo se baja a mano; el mismo cambio no vuelve a avisar."""
    cambio = AHORA - timedelta(days=1)
    asistida = ResultadoRevisor(
        Huella(metadata_modified=cambio),
        asistida=True,
        criterio="metadata_modified",
        url_navegador="https://www.datos.gob.mx/dataset/x",
        motivo="P-17",
    )
    repo = RepoFalso([_conjunto(mecanismo="M-03")])
    registro = rc.RegistroRevisores()
    registro.registrar("M-03", RevisorFalso([asistida, asistida]))
    operacion = OperacionFalsa()
    for _ in range(2):
        resultado = rc.revisar_conjunto(
            5,
            AHORA,
            repo=repo,
            secretos=SecretosFalsos({}),
            registrador=RegistradorFalso(),
            registro=registro,
            tareas=TareasFalsas(),
            operacion=operacion,
        )
        assert resultado == "asistida"
    assert repo.asistidas == {(5, cambio): ("https://www.datos.gob.mx/dataset/x", "P-17")}
    assert operacion.avisos == ["descarga_asistida"]
    assert [r.resultado for r in repo.revisiones] == ["asistida", "asistida"]
