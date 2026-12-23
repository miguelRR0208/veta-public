"""Unidad: caso de uso «registrar versión» (M-08) con falsos, sin base ni disco.

Orden que protege R1, R4 y R9: ficha → conjunto del catálogo → permiso → filtro de columnas (solo
encabezados) → y solo entonces el archivo se copia a bronce. Lo rechazado no se guarda.
"""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.registrar_version import Operacion, registrar_version
from veta.ingesta.dominio.ficha import FichaVersion
from veta.ingesta.puertos.bronce import ArchivoGuardado, ConjuntoInfo, FormatoNoAdmitido

HUELLA = "a" * 64
FICHA = {
    "fuente": "F-01",
    "conjunto": "Prueba",
    "version": "2025",
    "licencia": "Licencia de prueba",
    "mecanismo": "M-08",
    "fecha_obtencion": "2026-10-30",
}


class RepoFalso:
    def __init__(self, permitido: bool = True, campos: tuple[str, ...] = ()) -> None:
        self.conjuntos = {
            ("F-01", "Prueba"): ConjuntoInfo(id=5, permitido=permitido, campos_permitidos=campos)
        }
        self.versiones: dict[str, int] = {}
        self.creadas: list[dict[str, Any]] = []

    def buscar_conjunto(self, fuente: str, nombre: str) -> ConjuntoInfo | None:
        return self.conjuntos.get((fuente, nombre))

    def version_por_huella(self, sha256: str) -> int | None:
        return self.versiones.get(sha256)

    def ultima_version(self, conjunto_id: int) -> int | None:
        return max(self.versiones.values(), default=None)

    def crear_version(
        self,
        *,
        conjunto_id: int,
        archivo: ArchivoGuardado,
        nombre_original: str,
        ficha: FichaVersion,
        obtenido_por: str,
        version_anterior_id: int | None,
        etag: str | None = None,
        last_modified: datetime | None = None,
    ) -> int:
        nuevo = len(self.versiones) + 1
        self.versiones[archivo.sha256] = nuevo
        self.creadas.append({"conjunto_id": conjunto_id, "anterior": version_anterior_id, "ficha": ficha})
        return nuevo


class AlmacenFalso:
    def __init__(self) -> None:
        self.guardados: list[Path] = []

    def guardar(self, origen: Path) -> ArchivoGuardado:
        self.guardados.append(origen)
        return ArchivoGuardado(sha256=HUELLA, ruta=f"aa/{HUELLA}.zip", bytes=10)


class LectorFalso:
    def __init__(self, encabezados: Mapping[str, list[str]] | None = None, error: bool = False) -> None:
        self.respuesta = dict(encabezados or {"datos.csv": ["CVEGEO", "POBTOT"]})
        self.error = error

    def encabezados(self, ruta: Path, solo: Sequence[str] = ()) -> dict[str, list[str]]:
        self.solo = tuple(solo)
        if self.error:
            raise FormatoNoAdmitido("formato .xyz sin lector de encabezados")
        return self.respuesta


class OperacionFalsa(Operacion):
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []
        self.bitacora: list[dict[str, Any]] = []
        self.avisos: list[tuple[str, str]] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True

    def registrar_en_bitacora(self, accion: str, **datos: Any) -> None:
        self.bitacora.append({"accion": accion, **datos})

    def emitir_aviso(self, tipo: str, mensaje: str, **datos: Any) -> None:
        self.avisos.append((tipo, mensaje))


@pytest.fixture
def entorno() -> Iterator[tuple[RepoFalso, AlmacenFalso, OperacionFalsa]]:
    yield RepoFalso(), AlmacenFalso(), OperacionFalsa()


def _registrar(
    repo: RepoFalso,
    almacen: AlmacenFalso,
    operacion: OperacionFalsa,
    ficha: Mapping[str, object] = FICHA,
    lector: LectorFalso | None = None,
) -> Any:
    return registrar_version(
        Path("/entrada/x.zip"),
        ficha,
        obtenido_por="sistema",
        repo=repo,
        almacen=almacen,
        lector=lector or LectorFalso(),
        operacion=operacion,
    )


def test_un_archivo_valido_se_guarda_registra_y_avisa_por_evento(
    entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa],
) -> None:
    repo, almacen, operacion = entorno

    r = _registrar(repo, almacen, operacion)

    assert (r.estado, r.version_id, r.incidencias) == ("registrada", 1, ())
    assert repo.creadas[0]["ficha"].fecha_obtencion == date(2026, 10, 30)
    (evento,) = operacion.eventos
    assert evento.nombre == "fuente.version_cargada"
    assert evento.carga == {"version_id": 1, "conjunto_id": 5}
    assert evento.clave_idempotencia == f"version:{HUELLA}"
    assert [b["accion"] for b in operacion.bitacora] == ["alta"]
    assert operacion.avisos == []


def test_registrar_dos_veces_el_mismo_archivo_no_duplica(
    entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa],
) -> None:
    repo, almacen, operacion = entorno
    _registrar(repo, almacen, operacion)

    r = _registrar(repo, almacen, operacion)

    assert (r.estado, r.version_id) == ("existente", 1)
    assert len(repo.creadas) == 1
    assert len(operacion.eventos) == 1


def test_la_version_nueva_apunta_a_la_anterior_del_conjunto(
    entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa],
) -> None:
    repo, almacen, operacion = entorno
    repo.versiones["b" * 64] = 9

    _registrar(repo, almacen, operacion)

    assert repo.creadas[0]["anterior"] == 9


def _rechazado(r: Any, regla: str, almacen: AlmacenFalso, operacion: OperacionFalsa) -> None:
    assert r.estado == "rechazada"
    assert r.version_id is None
    assert regla in {i.regla for i in r.incidencias}
    assert almacen.guardados == [], "lo rechazado no se copia a bronce"
    assert operacion.eventos == []
    assert [b["accion"] for b in operacion.bitacora] == ["rechazo"]
    assert [tipo for tipo, _ in operacion.avisos] == ["archivo_rechazado"]


def test_ficha_incompleta_se_rechaza(entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa]) -> None:
    repo, almacen, operacion = entorno
    r = _registrar(repo, almacen, operacion, ficha={k: v for k, v in FICHA.items() if k != "licencia"})
    _rechazado(r, "ficha_faltante", almacen, operacion)


def test_conjunto_que_no_esta_en_el_catalogo_se_rechaza(
    entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa],
) -> None:
    repo, almacen, operacion = entorno
    r = _registrar(repo, almacen, operacion, ficha={**FICHA, "conjunto": "Otro"})
    _rechazado(r, "valor_fuera_catalogo", almacen, operacion)


def test_conjunto_sin_permiso_se_rechaza(entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa]) -> None:
    _, almacen, operacion = entorno
    r = _registrar(RepoFalso(permitido=False), almacen, operacion)
    _rechazado(r, "conjunto_no_permitido", almacen, operacion)


def test_una_columna_curp_en_cualquier_miembro_rechaza_sin_guardar_ni_contar_contenido(
    entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa],
) -> None:
    repo, almacen, operacion = entorno
    lector = LectorFalso({"datos.csv": ["CVEGEO", "POBTOT"], "anexo/personas.csv": ["CURP", "NOMBRE"]})

    r = _registrar(repo, almacen, operacion, lector=lector)

    _rechazado(r, "padron_o_campo_personal", almacen, operacion)
    (incidencia,) = r.incidencias
    assert incidencia.columna == "CURP"
    assert "anexo/personas.csv" in incidencia.detalle
    assert incidencia.valor_leido is None


def test_un_formato_sin_lector_se_rechaza(entorno: tuple[RepoFalso, AlmacenFalso, OperacionFalsa]) -> None:
    repo, almacen, operacion = entorno
    r = _registrar(repo, almacen, operacion, lector=LectorFalso(error=True))
    _rechazado(r, "formato_no_admitido", almacen, operacion)
