"""Unidad: filtro RT-13 por conjunto y por campo (R1, R4, R9). Corre antes de leer contenido: solo mira
si el conjunto está permitido y los nombres de las columnas.

- Absolutas (CURP, RFC, correo, clave de elector): rechazan el archivo siempre.
- Posibles (nombre, apellido, teléfono, folio, número exterior, domicilio, calle): rechazan si el conjunto
  no tiene lista de campos permitidos; con lista, se descartan sin leerse, salvo que la lista las incluya.
"""

from pathlib import Path

import pytest

from veta.ingesta.dominio.filtro import (
    ConfiguracionInvalida,
    Sensibilidad,
    clasificar_columna,
    filtrar,
    validar_campos_permitidos,
)

DATOS = Path(__file__).parent.parent / "datos"


def _encabezados(nombre: str) -> list[str]:
    lineas = (DATOS / nombre).read_text(encoding="utf-8").splitlines()
    return [linea for linea in lineas if linea and not linea.startswith("#")]


# --- Clasificación de un nombre de columna


@pytest.mark.parametrize(
    "columna",
    [
        "CURP",
        "curp_titular",
        "Curp",
        "RFC",
        "rfc_empresa",
        "CORREO",
        "Correo electrónico",
        "correoelec",
        "EMAIL",
        "e_mail",
        "e-mail",
        "CLAVE_ELECTOR",
        "clave de elector",
        "ClaveElector",
    ],
)
def test_columnas_absolutas(columna: str) -> None:
    assert clasificar_columna(columna) is Sensibilidad.ABSOLUTA


@pytest.mark.parametrize(
    "columna",
    [
        "NOMBRE",
        "nombres",
        "Apellido Paterno",
        "AP_MATERNO",
        "TELEFONO",
        "Teléfono",
        "tel",
        "celular",
        "FOLIO",
        "num_exterior",
        "NUMERO_EXT",
        "NoExt",
        "domicilio",
        "calle",
    ],
)
def test_columnas_posiblemente_personales(columna: str) -> None:
    assert clasificar_columna(columna) is Sensibilidad.POSIBLE


@pytest.mark.parametrize(
    "columna",
    [
        "NOM_MUN",
        "NOM_LOC",
        "NOMGEO",
        "VPH_TELEF",
        "PCN_VPH_TELEF",
        "VPH_CEL",
        "PCN_VPH_CEL",
        "TAMLOC",
        "POBTOT",
        "LISTA NOMINAL",
        "LISTA_NOMINAL_CASILLA",
        "MUNICIPIO_LOCAL",
        "EXT_CONTIGUA",
        "NO_REGISTRADOS",
    ],
)
def test_columnas_estadisticas_no_son_personales(columna: str) -> None:
    assert clasificar_columna(columna) is Sensibilidad.NINGUNA


@pytest.mark.parametrize(
    "archivo", ["encabezados_eic2025.txt", "encabezados_iter2020.txt", "encabezados_mg2025.txt"]
)
def test_los_encabezados_reales_de_e1_no_tienen_columnas_personales(archivo: str) -> None:
    columnas = _encabezados(archivo)
    assert columnas, archivo
    detectadas = [c for c in columnas if clasificar_columna(c) is not Sensibilidad.NINGUNA]
    assert detectadas == []


# --- Decisión sobre un archivo


def test_conjunto_no_permitido_se_rechaza_sin_leer_nada() -> None:
    r = filtrar(["CVEGEO", "POBTOT"], permitido=False, campos_permitidos=None)

    assert not r.aceptado
    assert r.columnas_a_leer == ()
    assert [m.regla for m in r.motivos] == ["conjunto_no_permitido"]


def test_sin_columnas_personales_se_leen_todas_en_su_orden() -> None:
    r = filtrar(["CVEGEO", "NOM_MUN", "POBTOT"], permitido=True, campos_permitidos=None)

    assert r.aceptado
    assert r.columnas_a_leer == ("CVEGEO", "NOM_MUN", "POBTOT")
    assert r.descartadas == ()


def test_una_columna_curp_rechaza_el_archivo_aunque_haya_lista_de_campos() -> None:
    r = filtrar(["CVEGEO", "CURP", "POBTOT"], permitido=True, campos_permitidos=("CVEGEO", "POBTOT"))

    assert not r.aceptado
    assert r.columnas_a_leer == ()
    (motivo,) = r.motivos
    assert (motivo.regla, motivo.columna) == ("padron_o_campo_personal", "CURP")


def test_una_columna_posible_sin_lista_de_campos_rechaza_el_archivo() -> None:
    r = filtrar(["CVEGEO", "TELEFONO"], permitido=True, campos_permitidos=None)

    assert not r.aceptado
    assert [m.columna for m in r.motivos] == ["TELEFONO"]


def test_con_lista_de_campos_lo_que_no_esta_se_descarta_sin_leer() -> None:
    r = filtrar(
        ["CVEGEO", "NOM_ESTAB", "TELEFONO", "NUMERO_EXT", "CODIGO_ACT"],
        permitido=True,
        campos_permitidos=("CVEGEO", "CODIGO_ACT"),
    )

    assert r.aceptado
    assert r.columnas_a_leer == ("CVEGEO", "CODIGO_ACT")
    assert r.descartadas == ("NOM_ESTAB", "TELEFONO", "NUMERO_EXT")


def test_una_columna_posible_revisada_y_en_la_lista_pasa() -> None:
    r = filtrar(
        ["CVEGEO", "NOMBRE_MUNICIPIO"], permitido=True, campos_permitidos=("CVEGEO", "NOMBRE_MUNICIPIO")
    )

    assert r.aceptado
    assert r.columnas_a_leer == ("CVEGEO", "NOMBRE_MUNICIPIO")


def test_los_campos_de_la_lista_que_no_vienen_se_reportan() -> None:
    r = filtrar(["CVEGEO"], permitido=True, campos_permitidos=("CVEGEO", "POBTOT"))

    assert r.aceptado
    assert r.faltantes == ("POBTOT",)


def test_los_motivos_solo_nombran_columnas_nunca_contenido() -> None:
    r = filtrar(["CURP", "RFC"], permitido=True, campos_permitidos=None)

    assert [m.columna for m in r.motivos] == ["CURP", "RFC"]
    assert all(set(vars(m)) == {"regla", "columna", "detalle"} for m in r.motivos)


# --- Configuración de un conjunto


def test_la_lista_de_campos_no_puede_incluir_una_columna_absoluta() -> None:
    with pytest.raises(ConfiguracionInvalida, match="CURP"):
        validar_campos_permitidos(("CVEGEO", "CURP"))


def test_una_lista_sin_columnas_absolutas_es_valida() -> None:
    validar_campos_permitidos(("CVEGEO", "NOMBRE_MUNICIPIO"))
    validar_campos_permitidos(None)
