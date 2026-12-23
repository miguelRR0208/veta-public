"""Unidad: los CSV semilla de fuentes y conjuntos (backend/catalogos) son técnicos y bien formados.

El repositorio no lleva información de negocio: las columnas permitidas están fijas aquí, y una columna
nueva en el CSV hace fallar la prueba hasta que alguien decida, a propósito, que es técnica.
"""

import csv
import re
from pathlib import Path

import pytest

from veta.ingesta.adaptadores.orm.semillas import (
    COLUMNAS_CONJUNTOS,
    COLUMNAS_FUENTES,
    RUTA_CONJUNTOS,
    RUTA_FUENTES,
    FilaConjunto,
    leer_conjuntos,
    leer_fuentes,
)
from veta.ingesta.dominio.filtro import ConfiguracionInvalida, Sensibilidad, clasificar_columna, filtrar


def _encabezado(ruta: Path) -> list[str]:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return next(csv.reader(archivo))


def test_fuentes_solo_traen_columnas_tecnicas() -> None:
    assert COLUMNAS_FUENTES == (
        "clave",
        "institucion",
        "siglas",
        "nivel",
        "confiabilidad",
        "licencia",
        "atribucion",
        "removible",
        "notas",
    )
    assert _encabezado(RUTA_FUENTES) == list(COLUMNAS_FUENTES)


def test_conjuntos_solo_traen_columnas_tecnicas() -> None:
    assert COLUMNAS_CONJUNTOS == (
        "fuente",
        "nombre",
        "mecanismo",
        "mecanismos_secundarios",
        "punto_acceso",
        "formato",
        "ritmo",
        "nivel_territorial",
        "nivel_mas_fino",
        "permitido",
        "requiere_token",
        "campos_permitidos",
    )
    assert _encabezado(RUTA_CONJUNTOS) == list(COLUMNAS_CONJUNTOS)


def test_claves_de_fuente_unicas_con_patron() -> None:
    claves = [f.clave for f in leer_fuentes()]
    assert len(claves) == len(set(claves))
    assert all(re.fullmatch(r"F-\d{2}", c) for c in claves)


def test_cada_fuente_tiene_licencia_o_queda_por_verificar() -> None:
    assert all(f.licencia.strip() for f in leer_fuentes())


def test_los_conjuntos_apuntan_a_fuentes_del_csv_y_no_se_repiten() -> None:
    claves = {f.clave for f in leer_fuentes()}
    conjuntos = leer_conjuntos()
    assert all(c.fuente in claves for c in conjuntos)
    pares = [(c.fuente, c.nombre) for c in conjuntos]
    assert len(pares) == len(set(pares))


def test_un_conjunto_permitido_tiene_fuente_con_licencia_verificada() -> None:
    licencias = {f.clave: f.licencia for f in leer_fuentes()}
    for conjunto in leer_conjuntos():
        if conjunto.permitido:
            assert licencias[conjunto.fuente] != "por_verificar", conjunto.nombre


def test_mecanismos_secundarios_se_separan_por_punto_y_coma(tmp_path: Path) -> None:
    ruta = tmp_path / "conjuntos.csv"
    ruta.write_text(
        ",".join(COLUMNAS_CONJUNTOS)
        + "\nF-01,Prueba,M-08,M-01;M-02,https://x,zip,anual,municipio,,true,false,CVEGEO;POBTOT\n",
        encoding="utf-8",
    )
    (conjunto,) = leer_conjuntos(ruta)
    assert conjunto.mecanismos_secundarios == ("M-01", "M-02")
    assert conjunto.nivel_mas_fino is None
    assert conjunto.permitido is True
    assert conjunto.campos_permitidos == ("CVEGEO", "POBTOT")


def test_un_booleano_mal_escrito_se_rechaza(tmp_path: Path) -> None:
    ruta = tmp_path / "conjuntos.csv"
    ruta.write_text(
        ",".join(COLUMNAS_CONJUNTOS) + "\nF-01,Prueba,M-08,,https://x,zip,anual,municipio,,si,false,\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="permitido"):
        leer_conjuntos(ruta)


def test_un_encabezado_distinto_se_rechaza(tmp_path: Path) -> None:
    ruta = tmp_path / "fuentes.csv"
    ruta.write_text(",".join(COLUMNAS_FUENTES) + ",prioridad\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columnas"):
        leer_fuentes(ruta)


def test_una_lista_de_campos_con_curp_se_rechaza_al_leer(tmp_path: Path) -> None:
    ruta = tmp_path / "conjuntos.csv"
    ruta.write_text(
        ",".join(COLUMNAS_CONJUNTOS)
        + "\nF-01,Prueba,M-08,,https://x,zip,anual,municipio,,true,false,CVEGEO;CURP\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfiguracionInvalida, match="CURP"):
        leer_conjuntos(ruta)


def test_sin_lista_de_campos_queda_vacia(tmp_path: Path) -> None:
    ruta = tmp_path / "conjuntos.csv"
    ruta.write_text(
        ",".join(COLUMNAS_CONJUNTOS) + "\nF-01,Prueba,M-08,,https://x,zip,anual,municipio,,true,false,\n",
        encoding="utf-8",
    )
    (conjunto,) = leer_conjuntos(ruta)
    assert conjunto.campos_permitidos == ()


# --- E3: conjuntos electorales con sus encabezados reales (solo nombres de columna, sin datos)

DATOS = Path(__file__).resolve().parents[1] / "datos"

# Columnas que se dejan fuera a propósito: nombres, padrón (R1) y conteos del acta que E3 no usa.
_FUERA_A_PROPOSITO = {
    "ID_ESTADO",
    "NOMBRE_ESTADO",
    "CABECERA_DISTRITAL_LOCAL",
    "ESTATUS_PAQUETE",
    "ID_INCIDENTE",
    "NUM_ACTA_IMPRESO",
    "NUMERO_VOTOS_VALIDOS",
    "NUM_BOLETAS_RECIBIDAS",
    "NUM_BOLETAS_SOBRANTES",
    "NUM_ESCRITOS",
    "BOLETAS_OTRA_ELECCION",
    "SOBRANTES",
    "PERSONAS QUE VOTARON",
    "REPRESENTANTES QUE VOTARON",
    "T VOTARON",
    "V SACADOS",
    "% DE VOTACIÓN",
    "CLAVE ENTIDAD",
    "NOMBRE ENTIDAD",
    "CLAVE DISTRITO",
    "CABECERA DISTRITAL",
    "NOMBRE MUNICIPIO",
    "PADRON HOMBRES",
    "PADRON MUJERES",
    "PADRON NO BINARIO",
    "PADRON ELECTORAL",
    "id",
    "control",
}

# Un conjunto por archivo del IEEZ (opción A, 4 nov): cada hoja se filtra con la lista de su archivo, que
# es la unión de las columnas de sus hojas.
_E3 = {
    "encabezados_ieez2021_gob.txt": "Cómputos 2020-2021 por casilla",
    "encabezados_ieez2021_dip.txt": "Cómputos 2020-2021 por casilla",
    "encabezados_ieez2021_ayu.txt": "Cómputos 2020-2021 por casilla",
    "encabezados_ieez2024_ayu.txt": "Cómputos 2023-2024 por casilla",
    "encabezados_ieez2024_dip.txt": "Cómputos 2023-2024 por casilla",
    "encabezados_derfe_sexo.txt": "Lista nominal por sección y sexo",
    "encabezados_mgs_seccion.txt": "Marco geográfico electoral simplificado",
}


def _encabezados_reales(nombre: str) -> list[str]:
    lineas = (DATOS / nombre).read_text(encoding="utf-8").splitlines()
    return [linea for linea in lineas if linea and not linea.startswith("#")]


def _conjunto_e3(prefijo: str) -> FilaConjunto:
    (conjunto,) = [c for c in leer_conjuntos() if c.nombre.startswith(prefijo)]
    return conjunto


@pytest.mark.parametrize("archivo", sorted(_E3))
def test_los_conjuntos_de_e3_estan_permitidos_y_leen_todo_lo_que_necesitan(archivo: str) -> None:
    conjunto = _conjunto_e3(_E3[archivo])
    assert conjunto.fuente in {"F-18", "F-19"}
    assert conjunto.permitido
    assert conjunto.mecanismo == "M-08"
    resultado = filtrar(
        _encabezados_reales(archivo), permitido=True, campos_permitidos=conjunto.campos_permitidos
    )
    assert resultado.aceptado
    # Lo que falta en una hoja está en otra hoja del mismo archivo (la lista es la unión de sus hojas), y
    # ninguna columna permitida deja de existir en todas.
    hermanas = {c for a, n in _E3.items() if n == _E3[archivo] for c in _encabezados_reales(a)}
    assert set(resultado.faltantes) <= hermanas
    # Todo lo que se descarta está descartado a propósito: ninguna columna de votos se pierde.
    assert set(resultado.descartadas) <= _FUERA_A_PROPOSITO
    # Nada de lo que se lee es (posiblemente) personal; el padrón nunca se lee (R1).
    assert all(clasificar_columna(c) is Sensibilidad.NINGUNA for c in resultado.columnas_a_leer)


def test_de_la_lista_nominal_solo_se_leen_conteos_por_seccion() -> None:
    conjunto = _conjunto_e3("Lista nominal por sección y sexo")
    assert conjunto.campos_permitidos == (
        "CLAVE ENTIDAD",
        "CLAVE DISTRITO",
        "CLAVE MUNICIPIO",
        "SECCION",
        "LISTA HOMBRES",
        "LISTA MUJERES",
        "LISTA NO BINARIO",
        "LISTA NOMINAL",
    )


def test_ine_e_ieez_tienen_licencia_de_libre_uso() -> None:
    licencias = {f.clave: f.licencia for f in leer_fuentes()}
    assert licencias["F-18"].startswith("Libre uso")
    assert "https://" in licencias["F-18"]
    assert licencias["F-19"].startswith("Libre uso")
    assert "https://" in licencias["F-19"]


def test_el_ieez_tiene_un_conjunto_por_archivo_no_por_hoja() -> None:
    """Bronce reconoce un archivo por su huella: el mismo xlsx no puede entrar a dos conjuntos."""
    ieez = [c for c in leer_conjuntos() if c.fuente == "F-19"]
    assert [c.nombre for c in ieez] == ["Cómputos 2020-2021 por casilla", "Cómputos 2023-2024 por casilla"]
    assert all(c.formato == "xlsx" for c in ieez)
