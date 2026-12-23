"""Unidad: lectura de los encabezados reales del IEEZ (2021 y 2024) a opciones de boleta y partidos."""

from pathlib import Path

import pytest

from veta.territorial.dominio.boleta import (
    ALIAS_IEEZ_2021,
    EncabezadoDesconocido,
    Opcion,
    leer_boleta,
    leer_opcion,
)

DATOS = Path(__file__).resolve().parents[3] / "ingesta" / "tests" / "datos"


def _encabezados(hoja: str) -> list[str]:
    with (DATOS / f"encabezados_{hoja}.txt").open(encoding="utf-8") as archivo:
        return [linea.rstrip("\n") for linea in archivo if linea.strip() and not linea.startswith("#")]


def _por_tipo(hoja: str, alias: dict[str, str] | None = None) -> dict[str, list[Opcion]]:
    boleta = leer_boleta(_encabezados(hoja), alias)
    tipos: dict[str, list[Opcion]] = {}
    for opcion in boleta.opciones:
        tipos.setdefault(opcion.tipo, []).append(opcion)
    return tipos


PARTIDOS_2021 = {
    "pan", "pri", "prd", "pvem", "pt", "mc", "naz", "morena",
    "es", "paz", "mdz", "pp", "fam", "pes", "rsp", "fxm",
}  # fmt: skip
PARTIDOS_2024 = {"pan", "pri", "prd", "pt", "pvem", "mc", "morena", "naz", "pes", "maz", "fmz", "rpz"}


@pytest.mark.parametrize("hoja", ["ieez2021_gob", "ieez2021_dip", "ieez2021_ayu"])
def test_hojas_de_2021(hoja: str) -> None:
    tipos = _por_tipo(hoja, dict(ALIAS_IEEZ_2021))
    assert {o.partidos[0] for o in tipos["partido"]} == PARTIDOS_2021
    assert len(tipos["combinacion"]) == 15
    assert [o.clave_columna for o in tipos["nulo"]] == ["NUM_VOTOS_NULOS"]
    assert [o.clave_columna for o in tipos["no_registrado"]] == ["NO_REGISTRADOS"]


def test_alias_de_2021_y_espacios_sueltos() -> None:
    boleta = leer_boleta(_encabezados("ieez2021_gob"), ALIAS_IEEZ_2021)
    por_columna = {o.clave_columna: o for o in boleta.opciones}
    assert por_columna["NA"] == Opcion("NA", "partido", ("naz",))
    assert por_columna["MD"] == Opcion("MD", "partido", ("mdz",))
    # El encabezado se guarda tal cual; las siglas se leen sin el espacio.
    assert por_columna["PT-PVEM-MORENA- NAZ"].partidos == ("pt", "pvem", "morena", "naz")
    assert por_columna["MORENA- NAZ"] == Opcion("MORENA- NAZ", "combinacion", ("morena", "naz"))
    assert boleta.reservadas == ("PL_1", "PL_2", "PL_X", "CAND_IND_X")
    assert [o.clave_columna for o in boleta.opciones if o.tipo == "independiente"] == [
        "CAND_IND_1",
        "CAND_IND_2",
    ]


def test_sin_alias_na_seria_otro_partido() -> None:
    """Sin el alias, `NA` y `NAZ` quedarían como dos partidos distintos: por eso se pasa explícito."""
    partidos = leer_boleta(_encabezados("ieez2021_gob")).partidos()
    assert "na" in partidos
    assert "naz" in partidos


@pytest.mark.parametrize(("hoja", "independientes"), [("ieez2024_ayu", 0), ("ieez2024_dip", 1)])
def test_hojas_de_2024(hoja: str, independientes: int) -> None:
    tipos = _por_tipo(hoja)
    assert {o.partidos[0] for o in tipos["partido"]} == PARTIDOS_2024
    assert {o.partidos for o in tipos["combinacion"]} == {
        ("pvem", "morena"),
        ("pt", "naz", "pes"),
        ("pt", "naz"),
        ("pt", "pes"),
        ("naz", "pes"),
        ("pan", "pri", "prd"),
        ("pan", "pri"),
        ("pan", "prd"),
        ("pri", "prd"),
    }
    assert len(tipos.get("independiente", [])) == independientes
    assert [o.clave_columna for o in tipos["nulo"]] == ["NULOS"]
    assert [o.clave_columna for o in tipos["no_registrado"]] == ["NOREG"]
    assert leer_boleta(_encabezados(hoja)).reservadas == ()


@pytest.mark.parametrize(
    "hoja", ["ieez2021_gob", "ieez2021_dip", "ieez2021_ayu", "ieez2024_ayu", "ieez2024_dip"]
)
def test_todo_partido_de_una_combinacion_tiene_columna_propia(hoja: str) -> None:
    alias = ALIAS_IEEZ_2021 if hoja.startswith("ieez2021") else None
    boleta = leer_boleta(_encabezados(hoja), alias)
    propios = {o.partidos[0] for o in boleta.opciones if o.tipo == "partido"}
    assert set(boleta.partidos()) == propios


def test_columnas_que_no_son_votos_se_ignoran_con_saltos_de_linea() -> None:
    boleta = leer_boleta(["LISTA\nNOMINAL", "  SECCIÓN ", "PAN", "% DE VOTACIÓN", ""])
    assert boleta.opciones == (Opcion("PAN", "partido", ("pan",)),)


@pytest.mark.parametrize("encabezado", ["VOTOS EXTRA", "PAN+PRI", "pan", "PAN-", "CAND_IND_"])
def test_encabezado_desconocido_detiene(encabezado: str) -> None:
    with pytest.raises(EncabezadoDesconocido):
        leer_boleta(["PAN", "PRI", encabezado])


def test_partido_repetido_en_una_combinacion() -> None:
    with pytest.raises(EncabezadoDesconocido):
        leer_opcion("PAN-PRI-PAN")


def test_alias_que_repite_un_partido() -> None:
    with pytest.raises(EncabezadoDesconocido):
        leer_opcion("NA-NAZ", ALIAS_IEEZ_2021)


@pytest.mark.parametrize("repetida", [["PAN", "PAN"], ["PAN-PRI", "PRI_PAN"], ["NA", "NAZ"]])
def test_opcion_repetida_en_la_boleta(repetida: list[str]) -> None:
    with pytest.raises(EncabezadoDesconocido):
        leer_boleta(repetida, ALIAS_IEEZ_2021)
