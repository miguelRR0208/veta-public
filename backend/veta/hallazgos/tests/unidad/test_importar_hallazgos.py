"""Unidad: caso de uso «importar los hallazgos del paquete a una campaña», con piezas falsas.

Los hallazgos son privados de la campaña: se importan a la que el operador elige, en borrador, y solo
cuando los hechos que los respaldan (discurso y eventos) ya están en oro. Repetirlo no cambia nada.
"""

from collections.abc import Collection, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import pytest

from veta.hallazgos.aplicacion.importar_hallazgos import (
    VERSION_REGLAS,
    DiscursoSinImportar,
    Piezas,
    importar_hallazgos,
)
from veta.hallazgos.dominio.importacion import Ubicada
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, PaqueteLeido
from veta.plataforma.aplicacion.catalogo_actores import ActorDelCatalogo

HALLAZGO = {
    "hallazgo_id": "h-0001",
    "fecha": "2026-10-30",
    "oracion": "Una oración de prueba",
    "tipo": "riesgo",
    "actores": "actor_a",
    "temas": "tema_uno",
    "municipios_clave": "32010",
    "evidencia": "afi-001",
    "confianza": "alta",
    "caducidad": "2026-12-15",
    "estado_revision": "borrador",
    "notas": "",
}


def _paquete(filas: list[dict[str, str]] | None = None, sin: bool = False) -> PaqueteLeido:
    tablas = {} if sin else {"tablas/hallazgos.csv": filas if filas is not None else [HALLAZGO]}
    return PaqueteLeido(7, tablas, {}, {})


class Falsos:
    def __init__(self, paquete: PaqueteLeido | Exception) -> None:
        self.paquete = paquete
        self.hechos = True
        self.existentes: set[str] = set()
        self.llamadas: list[str] = []
        self.ubicado: Collection[str] = ()
        self.guardado: dict[str, Any] = {}
        self.bitacora: list[tuple[str, str, dict[str, Any]]] = []

    def piezas(self) -> Piezas:
        return Piezas(
            hechos_importados=self._hechos,
            leer_paquete=self._leer,
            actores=lambda: {"actor_a": ActorDelCatalogo(1, "actor_a", "Actor A", "contendiente", True)},
            temas=lambda: {"tema_uno": 5},
            ubicar=self._ubicar,
            bitacora=self._registrar,
            repo=self,
        )

    def _hechos(self, version_id: int) -> bool:
        self.llamadas.append("hechos_importados")
        return self.hechos

    def _leer(self, version_id: int) -> PaqueteLeido:
        self.llamadas.append("leer_paquete")
        if isinstance(self.paquete, Exception):
            raise self.paquete
        return self.paquete

    def _ubicar(self, ids: Collection[str]) -> Mapping[str, Sequence[Ubicada]]:
        self.llamadas.append("ubicar")
        self.ubicado = set(ids)
        return {"afi-001": [Ubicada("afirmacion", 11, "afi-001")]}

    def _registrar(self, accion: str, *, objeto_tipo: str, campana_id: int, detalle: dict[str, Any]) -> None:
        self.llamadas.append("bitacora")
        self.bitacora.append((accion, objeto_tipo, {"campana_id": campana_id, **detalle}))

    # repositorio
    def existentes_de(self, campana_id: int) -> set[str]:
        self.llamadas.append("existentes")
        return self.existentes

    def guardar(
        self,
        campana_id: int,
        resultado: Any,
        version_id: int,
        actores: Mapping[str, int],
        temas: Mapping[str, int],
    ) -> None:
        self.llamadas.append("guardar")
        self.guardado = {
            "campana": campana_id,
            "ids": [h["hallazgo_id"] for h in resultado.hallazgos],
            "version": version_id,
            "actores": dict(actores),
            "temas": dict(temas),
        }


@contextmanager
def _sin_transaccion() -> Any:
    yield


def _importar(f: Falsos, campana_id: int = 3) -> Any:
    return importar_hallazgos(
        campana_id, 7, entidades=("32",), piezas=f.piezas(), transaccion=_sin_transaccion
    )


def test_el_flujo_comprueba_los_hechos_lee_ubica_guarda_y_deja_bitacora() -> None:
    f = Falsos(_paquete())
    r = _importar(f)
    assert f.llamadas == ["hechos_importados", "leer_paquete", "ubicar", "existentes", "guardar", "bitacora"]
    assert (r.estado, r.filas_leidas, r.creados, r.ya_existentes, r.detenidos) == ("completa", 1, 1, 0, 0)
    assert f.ubicado == {"afi-001"}
    assert f.guardado == {
        "campana": 3,
        "ids": ["h-0001"],
        "version": 7,
        "actores": {"actor_a": 1},
        "temas": {"tema_uno": 5},
    }


def test_sin_los_hechos_importados_no_se_importa_nada() -> None:
    f = Falsos(_paquete())
    f.hechos = False
    with pytest.raises(DiscursoSinImportar):
        _importar(f)
    assert f.llamadas == ["hechos_importados"]


def test_la_bitacora_guarda_conteos_y_nunca_el_texto_de_los_hallazgos() -> None:
    f = Falsos(_paquete())
    _importar(f)
    (accion, objeto, detalle) = f.bitacora[0]
    assert (accion, objeto) == ("alta", "hallazgo")
    assert detalle == {
        "campana_id": 3,
        "version_id": 7,
        "reglas": VERSION_REGLAS,
        "leidos": 1,
        "creados": 1,
        "ya_existentes": 0,
        "detenidos": 0,
    }


def test_lo_que_la_campana_ya_tiene_no_se_vuelve_a_guardar() -> None:
    f = Falsos(_paquete([HALLAZGO, HALLAZGO | {"hallazgo_id": "h-0002"}]))
    f.existentes = {"h-0001"}
    r = _importar(f)
    assert f.guardado["ids"] == ["h-0002"]
    assert (r.creados, r.ya_existentes) == (1, 1)


def test_si_todo_ya_estaba_no_hay_nada_que_guardar() -> None:
    f = Falsos(_paquete())
    f.existentes = {"h-0001"}
    r = _importar(f)
    assert "guardar" not in f.llamadas
    assert (r.estado, r.creados, r.ya_existentes) == ("completa", 0, 1)


def test_un_hallazgo_detenido_deja_el_resultado_parcial_con_su_motivo() -> None:
    f = Falsos(_paquete([HALLAZGO, HALLAZGO | {"hallazgo_id": "h-0002", "evidencia": "nada"}]))
    r = _importar(f)
    assert (r.estado, r.creados, r.detenidos) == ("parcial", 1, 1)
    assert [p.regla for p in r.problemas if p.accion == "detener"] == ["hallazgo_sin_evidencia"]


def test_un_paquete_ilegible_detiene_sin_guardar() -> None:
    f = Falsos(PaqueteInvalido("El archivo no es un ZIP"))
    r = _importar(f)
    assert r.estado == "detenida"
    assert [p.regla for p in r.problemas] == ["formato_no_admitido"]
    assert "guardar" not in f.llamadas


def test_un_paquete_sin_la_tabla_o_sin_columnas_detiene_sin_guardar() -> None:
    f = Falsos(_paquete(sin=True))
    r = _importar(f)
    assert r.estado == "detenida"
    assert [(p.regla, p.miembro) for p in r.problemas] == [("columna_faltante", "tablas/hallazgos.csv")]

    sin_columna = {k: v for k, v in HALLAZGO.items() if k != "caducidad"}
    g = Falsos(_paquete([sin_columna]))
    r = _importar(g)
    assert r.estado == "detenida"
    assert r.problemas[0].columna == "caducidad"
    assert "guardar" not in g.llamadas
