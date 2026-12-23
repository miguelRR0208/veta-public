"""Unidad: reglas para pasar los cómputos del IEEZ a oro (cargo, jornada, nombres de municipio, columnas
copiadas y columnas de reserva). Casos escritos a mano con la forma de los archivos reales."""

from datetime import date

import pytest

from veta.territorial.dominio.elecciones import (
    EleccionDesconocida,
    cargo_de,
    columnas_copiadas,
    jornada_de,
    nombre_para_ligar,
    reservadas_con_votos,
)


@pytest.mark.parametrize(
    ("cargo_ieez", "cargo"),
    [("gubernatura", "gubernatura"), ("diputacion", "diputacion_local"), ("ayuntamiento", "ayuntamiento")],
)
def test_cargo_del_ieez_al_dominio(cargo_ieez: str, cargo: str) -> None:
    assert cargo_de(cargo_ieez) == cargo


def test_cargo_desconocido() -> None:
    with pytest.raises(EleccionDesconocida):
        cargo_de("senaduria")


def test_jornada_de_cada_proceso() -> None:
    assert jornada_de("2020-2021") == date(2021, 6, 6)
    assert jornada_de("2023-2024") == date(2024, 6, 2)
    with pytest.raises(EleccionDesconocida):
        jornada_de("2026-2027")


@pytest.mark.parametrize(
    ("nombre", "ligado"),
    [
        ("GENERAL FRANCISCO R. MURGUIA", "general francisco r murguia"),
        ("General Francisco R. Murguía", "general francisco r murguia"),
        ("GENERAL FRANCISCO R MURGUIA", "general francisco r murguia"),
        ("NOCHISTLAN ", "nochistlan"),
        ("  Río  Grande", "rio grande"),
        ("CAÑITAS DE FELIPE PESCADOR", "canitas de felipe pescador"),
    ],
)
def test_nombre_para_ligar(nombre: str, ligado: str) -> None:
    assert nombre_para_ligar(nombre) == ligado


def test_una_columna_identica_a_otra_es_copia() -> None:
    # Guadalupe 2021: CAND_IND_3 repite a CAND_IND_2 en todas las casillas.
    actas: list[dict[str, int | None]] = [
        {"CAND_IND_1": 0, "CAND_IND_2": 2, "CAND_IND_3": 2},
        {"CAND_IND_1": 0, "CAND_IND_2": 0, "CAND_IND_3": 0},
        {"CAND_IND_1": 0, "CAND_IND_2": 5, "CAND_IND_3": 5},
    ]
    assert columnas_copiadas(actas, ["CAND_IND_1", "CAND_IND_2", "CAND_IND_3"]) == {
        "CAND_IND_3": "CAND_IND_2"
    }


def test_columnas_siempre_en_cero_no_son_copia() -> None:
    actas: list[dict[str, int | None]] = [
        {"CAND_IND_1": 0, "CAND_IND_2": 0},
        {"CAND_IND_1": None, "CAND_IND_2": None},
    ]
    assert columnas_copiadas(actas, ["CAND_IND_1", "CAND_IND_2"]) == {}


def test_una_diferencia_basta_para_no_ser_copia() -> None:
    actas: list[dict[str, int | None]] = [{"A": 1, "B": 1}, {"A": 2, "B": 3}]
    assert columnas_copiadas(actas, ["A", "B"]) == {}


def test_vacia_contra_cero_no_es_lo_mismo() -> None:
    # Vacía = la opción no compitió; cero = compitió y no tuvo votos.
    actas: list[dict[str, int | None]] = [{"A": 4, "B": 4}, {"A": None, "B": 0}]
    assert columnas_copiadas(actas, ["A", "B"]) == {}


def test_tres_copias_apuntan_a_la_primera() -> None:
    actas: list[dict[str, int | None]] = [{"A": 1, "B": 1, "C": 1}]
    assert columnas_copiadas(actas, ["A", "B", "C"]) == {"B": "A", "C": "A"}


def test_reservadas_con_votos() -> None:
    actas: list[dict[str, int | None]] = [
        {"PL_1": 0, "PL_X": None, "CAND_IND_X": 0},
        {"PL_1": 3, "PL_X": 0, "CAND_IND_X": 0},
    ]
    assert reservadas_con_votos(actas, ["PL_1", "PL_X", "CAND_IND_X"]) == {"PL_1": 3}
    assert reservadas_con_votos(actas[:1], ["PL_1", "PL_X", "CAND_IND_X"]) == {}
