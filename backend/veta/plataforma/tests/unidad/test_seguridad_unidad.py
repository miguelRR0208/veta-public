"""Unidad: piezas de seguridad.py que no tenían prueba (sin base de datos)."""

from contextlib import contextmanager
from typing import Any

import pytest

from veta.plataforma.adaptadores.orm import seguridad as seg


def test_tabla_sql_cita_esquema_y_tabla() -> None:
    assert seg._tabla_sql("campana.nota") == '"campana"."nota"'


@pytest.mark.parametrize("tabla", ["nota", "a.b.c"])
def test_tabla_sql_exige_esquema_y_tabla(tabla: str) -> None:
    with pytest.raises(ValueError):
        seg._tabla_sql(tabla)


def test_sql_deshabilitar_quita_politica_y_seguridad() -> None:
    assert seg.sql_deshabilitar("campana.nota") == [
        f'DROP POLICY IF EXISTS {seg.POLITICA} ON "campana"."nota";',
        'ALTER TABLE "campana"."nota" NO FORCE ROW LEVEL SECURITY;',
        'ALTER TABLE "campana"."nota" DISABLE ROW LEVEL SECURITY;',
    ]


class _EditorFalso:
    def __init__(self) -> None:
        self.sentencias: list[str] = []

    def execute(self, sql: str) -> None:
        self.sentencias.append(sql)


def test_operacion_ejecuta_el_sql_hacia_adelante_y_hacia_atras() -> None:
    op = seg.HabilitarRLS("campana.nota")
    editor = _EditorFalso()
    op.database_forwards("plataforma", editor, None, None)
    assert editor.sentencias == seg.sql_habilitar("campana.nota", op.usando, op.verificar)
    editor.sentencias.clear()
    op.database_backwards("plataforma", editor, None, None)
    assert editor.sentencias == seg.sql_deshabilitar("campana.nota")


def test_operacion_es_reversible_no_cambia_el_estado_y_se_describe() -> None:
    op = seg.HabilitarRLS("campana.nota")
    estado = object()
    assert op.reversible is True
    assert op.state_forwards("plataforma", estado) is None
    assert op.describe() == "Habilita y fuerza la seguridad por fila en campana.nota"


def test_deconstruct_omite_verificar_cuando_es_igual_a_usando() -> None:
    _, _, kwargs = seg.HabilitarRLS("campana.nota").deconstruct()
    assert "verificar" not in kwargs


class _CursorFalso:
    def __init__(self, registro: list[tuple[str, list[str]]]) -> None:
        self.registro = registro

    def __enter__(self) -> "_CursorFalso":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: list[str]) -> None:
        self.registro.append((sql, params))


class _ConexionFalsa:
    def __init__(self, en_transaccion: bool) -> None:
        self.in_atomic_block = en_transaccion
        self.registro: list[tuple[str, list[str]]] = []

    def cursor(self) -> _CursorFalso:
        return _CursorFalso(self.registro)


@pytest.fixture
def conexion(monkeypatch: pytest.MonkeyPatch) -> _ConexionFalsa:
    falsa = _ConexionFalsa(en_transaccion=True)
    monkeypatch.setattr(seg, "connections", {"default": falsa})
    return falsa


def test_fijar_contexto_fuera_de_transaccion_falla(conexion: _ConexionFalsa) -> None:
    conexion.in_atomic_block = False
    with pytest.raises(RuntimeError, match="transacción"):
        seg.fijar_contexto(1, [2])
    assert conexion.registro == []


def test_fijar_contexto_usa_set_config_local_con_parametros(conexion: _ConexionFalsa) -> None:
    seg.fijar_contexto(7, [3, 11])
    sql, params = conexion.registro[0]
    assert "set_config('veta.usuario_id', %s, true)" in sql
    assert "set_config('veta.campanas', %s, true)" in sql
    assert params == ["7", "3,11"]


def test_fijar_contexto_sin_usuario_ni_campanas_deja_vacio(conexion: _ConexionFalsa) -> None:
    seg.fijar_contexto(None, [])
    assert conexion.registro[0][1] == ["", ""]


@pytest.mark.parametrize("campanas", [["1;DROP TABLE x"], ["abc"], [None]])
def test_fijar_contexto_rechaza_ids_no_numericos(conexion: _ConexionFalsa, campanas: list[Any]) -> None:
    with pytest.raises((ValueError, TypeError)):
        seg.fijar_contexto(1, campanas)
    assert conexion.registro == []


def test_contexto_seguridad_abre_transaccion_y_fija_el_contexto(monkeypatch: pytest.MonkeyPatch) -> None:
    pasos: list[Any] = []

    @contextmanager
    def atomic_falso(using: str) -> Any:
        pasos.append(("abre", using))
        yield
        pasos.append(("cierra", using))

    monkeypatch.setattr(seg.transaction, "atomic", atomic_falso)
    monkeypatch.setattr(seg, "fijar_contexto", lambda u, c, using: pasos.append(("fija", u, c, using)))

    with seg.contexto_seguridad(4, (x for x in [8, 9])):
        pasos.append("cuerpo")

    assert pasos == [("abre", "default"), ("fija", 4, [8, 9], "default"), "cuerpo", ("cierra", "default")]
