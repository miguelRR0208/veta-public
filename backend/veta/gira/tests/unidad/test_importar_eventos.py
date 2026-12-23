"""Unidad: caso de uso «importar los eventos del paquete», con piezas falsas.

Corre cuando `entorno` avisa que ya importó los documentos (así el documento de cada evento existe). Es
idempotente, registra su propia carga y avisa a quien sigue en la cadena.
"""

from collections.abc import Mapping
from contextlib import contextmanager
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.gira.aplicacion.importar_eventos import (
    EVENTO_EVENTOS_IMPORTADOS,
    VERSION_REGLAS,
    Piezas,
    importar_eventos,
)
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna, ResultadoCargaExterna
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, PaqueteLeido
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo

EV = {
    "evento_id": "ev-1",
    "actor_id": "actor_a",
    "fecha": "2026-10-14",
    "fecha_es_publicacion": "no",
    "municipio_clave": "32010",
    "localidad": "",
    "tipo": "reunion",
    "con_quien": "",
    "doc_id": "d-1",
    "notas": "",
}


def _paquete(eventos: list[dict[str, str]] | None = None, sin: str | None = None) -> PaqueteLeido:
    tablas = {
        "tablas/eventos.csv": eventos if eventos is not None else [EV],
        "tablas/documentos.csv": [{"doc_id": "d-1"}],
    }
    if sin:
        del tablas[sin]
    return PaqueteLeido(7, tablas, {}, {})


class Falsos:
    def __init__(self, paquete: PaqueteLeido | Exception) -> None:
        self.paquete = paquete
        self.previa: ResultadoCargaExterna | None = None
        self.llamadas: list[str] = []
        self.cargas: list[dict[str, Any]] = []
        self.eventos: list[EventoDominio] = []
        self.guardado: dict[str, Any] = {}

    def piezas(self) -> Piezas:
        return Piezas(
            carga_existente=self._existente,
            leer_paquete=self._leer,
            catalogo=lambda: {"actor_a": ActorDelCatalogo(1, "actor_a", "Actor A", "contendiente", True)},
            registrar_carga=self._registrar,
            publicar=self.eventos.append,
            repo=self,
        )

    def _existente(self, version_id: int, regla: str) -> ResultadoCargaExterna | None:
        self.llamadas.append("carga_existente")
        return self.previa

    def _leer(self, version_id: int) -> PaqueteLeido:
        self.llamadas.append("leer_paquete")
        if isinstance(self.paquete, Exception):
            raise self.paquete
        return self.paquete

    def _registrar(
        self,
        version_id: int,
        regla: str,
        *,
        filas_leidas: int,
        filas_cargadas: int,
        incidencias: list[IncidenciaExterna],
    ) -> ResultadoCargaExterna:
        self.llamadas.append("registrar_carga")
        self.cargas.append({"version": version_id, "regla": regla, "incidencias": incidencias})
        archivo = any(i.accion == "detener" and i.alcance == "archivo" for i in incidencias)
        detenidas = len({i.fila for i in incidencias if i.accion == "detener" and i.alcance != "archivo"})
        estado = "detenida" if archivo else ("parcial" if detenidas else "completa")
        return ResultadoCargaExterna(21, estado, filas_leidas, 0 if archivo else filas_cargadas, detenidas)

    def guardar(self, resultado: Any, version_id: int, actores: Mapping[str, int], alcance: Any) -> Any:
        self.llamadas.append("guardar")
        self.guardado = {
            "resultado": resultado,
            "version": version_id,
            "actores": dict(actores),
            "alcance": alcance,
        }
        return None


@contextmanager
def _sin_transaccion() -> Any:
    yield


def _importar(f: Falsos) -> Any:
    return importar_eventos(7, entidades=("32",), piezas=f.piezas(), transaccion=_sin_transaccion)


def test_el_flujo_lee_valida_guarda_registra_y_avisa_a_quien_sigue() -> None:
    f = Falsos(_paquete())
    r = _importar(f)
    assert f.llamadas == ["carga_existente", "leer_paquete", "guardar", "registrar_carga"]
    assert (r.estado, r.filas_leidas, r.filas_cargadas, r.repetida) == ("completa", 1, 1, False)
    assert f.cargas[0]["regla"] == VERSION_REGLAS
    assert f.guardado["actores"] == {"actor_a": 1} and f.guardado["version"] == 7
    (evento,) = f.eventos
    assert evento.nombre == EVENTO_EVENTOS_IMPORTADOS
    assert evento.carga == {"version_id": 7, "carga_id": 21, "estado": "completa"}
    assert evento.clave_idempotencia == f"eventos:7:{VERSION_REGLAS}"


def test_una_version_ya_importada_no_se_repite() -> None:
    f = Falsos(_paquete())
    f.previa = ResultadoCargaExterna(9, "completa", 1, 1, 0)
    r = _importar(f)
    assert (r.carga_id, r.repetida) == (9, True) and f.llamadas == ["carga_existente"] and f.eventos == []


def test_un_evento_invalido_queda_en_cuarentena_y_el_resto_pasa() -> None:
    f = Falsos(_paquete([EV, {**EV, "evento_id": "ev-2", "tipo": "fiesta"}]))
    r = _importar(f)
    assert (r.estado, r.filas_leidas, r.filas_cargadas, r.filas_detenidas) == ("parcial", 2, 1, 1)
    (detenida,) = [i for i in f.cargas[0]["incidencias"] if i.accion == "detener"]
    assert (detenida.miembro, detenida.fila, detenida.columna) == ("tablas/eventos.csv", 3, "tipo")
    assert detenida.registro["evento_id"] == "ev-2"
    assert f.eventos[0].carga["estado"] == "parcial"


def test_un_paquete_ilegible_detiene_la_carga_sin_escribir() -> None:
    f = Falsos(PaqueteInvalido("El paquete no es un ZIP válido"))
    r = _importar(f)
    assert r.estado == "detenida" and "guardar" not in f.llamadas and f.eventos == []


def test_si_falta_la_tabla_de_eventos_se_detiene_el_archivo() -> None:
    f = Falsos(_paquete(sin="tablas/eventos.csv"))
    r = _importar(f)
    assert r.estado == "detenida" and "guardar" not in f.llamadas and f.eventos == []
    assert any(
        i.regla == "columna_faltante" and i.miembro == "tablas/eventos.csv"
        for i in f.cargas[0]["incidencias"]
    )
