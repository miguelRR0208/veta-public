"""Unidad: registro de una carga que hace otro módulo con su propia lógica (por ejemplo, el discurso).

Ingesta guarda la corrida, lo que dijo cada regla y lo detenido en cuarentena, y marca la versión; el
otro módulo trae las reglas y escribe sus tablas. Igual que `procesar_version`, es idempotente por
versión más versión de reglas y no publica nada por su cuenta.
"""

from contextlib import contextmanager
from typing import Any

import pytest

from veta.ingesta.aplicacion.cargas_externas import (
    IncidenciaExterna,
    carga_existente,
    registrar_carga_externa,
)
from veta.ingesta.dominio.reglas import Incidencia
from veta.ingesta.puertos.plata import CargaGuardada


class RepoFalso:
    def __init__(self) -> None:
        self.cargas: dict[tuple[int, str], CargaGuardada] = {}
        self.validaciones: list[Incidencia] = []
        self.cuarentena: list[tuple[int, dict[str, Any]]] = []
        self.estado_version: dict[int, str] = {}
        self._siguiente = 0

    def carga_existente(self, version_id: int, regla_version: str) -> CargaGuardada | None:
        return self.cargas.get((version_id, regla_version))

    def iniciar_carga(self, version_id: int, regla_version: str) -> int:
        self._siguiente += 1
        self.cargas[(version_id, regla_version)] = CargaGuardada(self._siguiente, "en_curso", 0, 0, 0)
        return self._siguiente

    def guardar_validaciones(self, carga_id: int, incidencias: Any) -> list[int]:
        ids = []
        for i in incidencias:
            self.validaciones.append(i)
            ids.append(len(self.validaciones))
        return ids

    def poner_en_cuarentena(self, validacion_id: int, registro: Any) -> None:
        self.cuarentena.append((validacion_id, dict(registro)))

    def cerrar_carga(
        self, carga_id: int, *, estado: str, leidas: int, cargadas: int, detenidas: int
    ) -> CargaGuardada:
        for llave, c in self.cargas.items():
            if c.id == carga_id:
                self.cargas[llave] = CargaGuardada(carga_id, estado, leidas, cargadas, detenidas)
                return self.cargas[llave]
        raise AssertionError("carga desconocida")

    def cambiar_estado_version(self, version_id: int, estado: str) -> None:
        self.estado_version[version_id] = estado


class OperacionFalsa:
    def __init__(self) -> None:
        self.avisos: list[tuple[str, str, dict[str, Any]]] = []

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        self.avisos.append((tipo, mensaje, datos))


@contextmanager
def _sin_transaccion() -> Any:
    yield


def _registrar(repo: RepoFalso, op: OperacionFalsa, incidencias: list[IncidenciaExterna], **kw: Any) -> Any:
    return registrar_carga_externa(
        kw.pop("version_id", 5),
        "discurso-test",
        filas_leidas=kw.pop("leidas", 10),
        filas_cargadas=kw.pop("cargadas", 10),
        incidencias=incidencias,
        repo=repo,
        operacion=op,
        transaccion=_sin_transaccion,
    )


def test_una_carga_sin_incidencias_queda_completa_y_la_version_procesada() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    r = _registrar(repo, op, [])
    assert (r.estado, r.filas_leidas, r.filas_cargadas, r.filas_detenidas) == ("completa", 10, 10, 0)
    assert repo.estado_version == {5: "procesada"}
    assert op.avisos == []


def test_un_registro_detenido_va_a_cuarentena_con_su_motivo_y_la_carga_es_parcial() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    ataque = IncidenciaExterna(
        regla="valor_ilegible",
        detalle="ataque sin blanco",
        miembro="tablas/afirmaciones.csv",
        fila=12,
        columna="blanco",
        valor_leido="",
        registro={"afirmacion_id": "prensa_001-001", "tipo": "ataque", "blanco": ""},
    )
    r = _registrar(repo, op, [ataque], cargadas=9)
    assert (r.estado, r.filas_cargadas, r.filas_detenidas) == ("parcial", 9, 1)
    assert repo.estado_version == {5: "procesada"}
    (validacion_id, original) = repo.cuarentena[0]
    assert validacion_id == 1
    assert original == {
        "miembro": "tablas/afirmaciones.csv",
        "fila": 12,
        "registro": {"afirmacion_id": "prensa_001-001", "tipo": "ataque", "blanco": ""},
    }
    guardada = repo.validaciones[0]
    assert (
        guardada.regla,
        guardada.accion.value,
        guardada.alcance.value,
        guardada.fila,
        guardada.columna,
    ) == (
        "valor_ilegible",
        "detener",
        "registro",
        12,
        "blanco",
    )
    assert "tablas/afirmaciones.csv" in guardada.detalle and "ataque sin blanco" in guardada.detalle


def test_la_misma_fila_con_dos_reglas_cuenta_como_un_registro_detenido() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    registro = {"id": "x"}
    dos = [
        IncidenciaExterna("valor_ilegible", "uno", miembro="t.csv", fila=3, registro=registro),
        IncidenciaExterna("clave_inexistente", "dos", miembro="t.csv", fila=3, registro=registro),
        IncidenciaExterna("valor_ilegible", "otra tabla", miembro="u.csv", fila=3, registro=registro),
    ]
    r = _registrar(repo, op, dos, cargadas=7)
    assert r.filas_detenidas == 2  # (t.csv, 3) y (u.csv, 3)
    assert len(repo.cuarentena) == 2 and len(repo.validaciones) == 3


def test_avisar_pasa_sin_cuarentena_pero_queda_registrado() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    aviso = IncidenciaExterna("valor_fuera_catalogo", "tema nuevo", accion="avisar", miembro="t.csv", fila=2)
    r = _registrar(repo, op, [aviso])
    assert r.estado == "completa" and repo.cuarentena == []
    assert len(repo.validaciones) == 1 and repo.validaciones[0].accion.value == "avisar"


def test_una_incidencia_que_detiene_el_archivo_detiene_la_carga_y_avisa() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    falta = IncidenciaExterna("columna_faltante", "falta «doc_id»", alcance="archivo", miembro="t.csv")
    r = _registrar(repo, op, [falta], cargadas=0)
    assert (r.estado, r.filas_cargadas) == ("detenida", 0)
    assert repo.estado_version == {5: "cuarentena"}
    assert repo.cuarentena == []
    tipo, mensaje, datos = op.avisos[0]
    assert tipo == "carga_detenida" and "columna_faltante" in mensaje
    assert datos == {"referencia_tipo": "bronce.version", "referencia_id": 5}


def test_repetir_la_carga_devuelve_la_primera_sin_duplicar_nada() -> None:
    repo, op = RepoFalso(), OperacionFalsa()
    primera = _registrar(repo, op, [IncidenciaExterna("valor_ilegible", "x", miembro="t.csv", fila=1)])
    n_validaciones = len(repo.validaciones)
    segunda = _registrar(repo, op, [], leidas=99)
    assert segunda == primera
    assert len(repo.validaciones) == n_validaciones
    assert carga_existente(5, "discurso-test", repo=repo) == primera
    assert carga_existente(5, "otras-reglas", repo=repo) is None


def test_no_se_acepta_una_accion_ni_un_alcance_inventados() -> None:
    with pytest.raises(ValueError, match="accion"):
        IncidenciaExterna("valor_ilegible", "x", accion="ignorar")
    with pytest.raises(ValueError, match="alcance"):
        IncidenciaExterna("valor_ilegible", "x", alcance="mundo")


def test_un_registro_detenido_necesita_miembro_y_fila() -> None:
    with pytest.raises(ValueError, match="fila"):
        IncidenciaExterna("valor_ilegible", "x", miembro="t.csv")  # detener + registro sin fila
