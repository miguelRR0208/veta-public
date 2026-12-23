"""Inconsistencias marcadas por el operador (E8, sesión 5): reglas puras."""

from datetime import date

import pytest

from veta.hallazgos.dominio import marcas as m

HOY = date(2026, 11, 10)
A = m.Dicho("lote-1", 1, 7, "Actor A", date(2026, 10, 1), "Nunca voté a favor de esa ley.", True)
B = m.Dicho("lote-2", 2, 7, "Actor A", date(2026, 9, 1), "Yo voté por esa ley " + "y " * 200, False)
VOTO = m.Registro("v-1", 10, 7, date(2014, 4, 30), "votacion", "Ley de telecomunicaciones", "a_favor", True)
PISTA = m.Registro("m-a-0001", 11, 7, date(2015, 1, 1), "cargo", "Algo", None, False)


def test_posturas_ordena_por_fecha_junta_los_hechos_y_entra_con_evidencia() -> None:
    h = m.posturas(A, B, hoy=HOY, dias=30)
    assert [e.clave for e in h.evidencia] == ["lote-2", "lote-1"]  # primero lo más antiguo
    assert h.oracion.startswith("Actor A: el 2026-09-01 dijo «Yo voté")
    assert "…" in h.oracion  # la cita larga se corta
    assert (h.confianza, h.marcas, h.caducidad) == ("media", ("cita_por_verificar",), date(2026, 12, 10))
    assert h.claves() == m.posturas(B, A, hoy=HOY, dias=30).claves()


def test_posturas_exige_dos_distintas_del_mismo_actor() -> None:
    with pytest.raises(m.MarcaInvalida):
        m.posturas(A, A, hoy=HOY, dias=30)
    otro = m.Dicho("lote-3", 3, 8, "Actor B", HOY, "x", True)
    with pytest.raises(m.MarcaInvalida):
        m.posturas(A, otro, hoy=HOY, dias=30)


def test_contra_registro_alta_solo_con_cita_y_registro_verificados() -> None:
    h = m.contra_registro(A, (VOTO,), hoy=HOY, dias=30)
    assert (h.confianza, h.marcas) == ("alta", ())
    assert [e.tipo for e in h.evidencia] == ["afirmacion", "trayectoria"]
    assert "2014-04-30, votacion: Ley de telecomunicaciones (a_favor)" in h.oracion
    con_pista = m.contra_registro(A, (PISTA, VOTO), hoy=HOY, dias=30)
    assert (con_pista.confianza, con_pista.marcas) == ("media", ("registro_sin_fuente",))
    with pytest.raises(m.MarcaInvalida):
        m.contra_registro(A, (), hoy=HOY, dias=30)
    ajeno = m.Registro("v-2", 12, 8, HOY, "votacion", "x", "en_contra", True)
    with pytest.raises(m.MarcaInvalida):
        m.contra_registro(A, (ajeno,), hoy=HOY, dias=30)
