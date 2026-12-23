"""Unidad: las semillas de la Sesión 3 de E7 son coherentes entre sí (DENUE por Cuantificar).

- El DENUE en `conjuntos.csv` pide solo las tres columnas de Cuantificar (`AG`, `AE`, `Total`)
  y su nivel más fino es el municipio: ya no hay registros ni datos personales (Q6, R4).
- Su configuración en `revision_conjuntos.json` trae las 58 claves municipales de Zacatecas
  (32001-32058, calculadas, no escritas a mano), sin `area` ni `condicion`, y valida.
- La respuesta grabada es la del método `Cuantificar` de la documentación oficial del INEGI
  (https://www.inegi.org.mx/servicios/api_denue.html): solo conteos, sin datos personales.
  La grabada vieja de BuscarAreaAct ya no tiene entrada en `especificaciones.json` (sus
  archivos quedan huérfanos en el repo y se borran en la Sesión 4).
"""

import csv
import json
from pathlib import Path

from veta.ingesta.dominio.configuracion import validar_configuracion

CATALOGOS = Path(__file__).resolve().parents[1] / "catalogos"
GRABADAS = Path(__file__).resolve().parents[1] / "veta" / "ingesta" / "tests" / "grabadas"
MUNICIPIOS = [f"320{n:02d}" for n in range(1, 59)]
DENUE = "Directorio Estadístico Nacional de Unidades Económicas (DENUE), Zacatecas"


def _conjuntos() -> list[dict[str, str]]:
    with (CATALOGOS / "conjuntos.csv").open(encoding="utf-8", newline="") as archivo:
        return [{k: (v or "").strip() for k, v in fila.items()} for fila in csv.DictReader(archivo)]


def _denue_conjunto() -> dict[str, str]:
    return next(c for c in _conjuntos() if c["nombre"] == DENUE)


def _denue_revision() -> dict:
    with (CATALOGOS / "revision_conjuntos.json").open(encoding="utf-8") as archivo:
        return next(e for e in json.load(archivo) if e["nombre"] == DENUE)


def test_denue_pide_solo_las_columnas_de_cuantificar() -> None:
    conjunto = _denue_conjunto()
    assert conjunto["fuente"] == "F-01" and conjunto["mecanismo"] == "M-02"
    assert conjunto["campos_permitidos"] == "AG;AE;Total"
    assert conjunto["nivel_territorial"] == "municipio"
    assert conjunto["nivel_mas_fino"] == "municipio"  # Cuantificar cuenta por municipio, no por localidad
    assert conjunto["permitido"] == "true" and conjunto["requiere_token"] == "true"


def test_denue_configura_las_58_areas_y_valida() -> None:
    revision = _denue_revision()
    configuracion = revision["configuracion"]
    assert configuracion["api"] == "denue"
    assert configuracion["areas"] == MUNICIPIOS
    assert "area" not in configuracion and "condicion" not in configuracion
    assert revision["secreto_token"] == "VETA_TOKEN_DENUE"
    assert validar_configuracion("M-02", configuracion, secreto_token="VETA_TOKEN_DENUE") == []


def test_denue_grabada_es_cuantificar_sin_datos_personales() -> None:
    with (GRABADAS / "especificaciones.json").open(encoding="utf-8") as archivo:
        especificaciones = json.load(archivo)
    nombres = {e["nombre"] for e in especificaciones}
    assert "m02_denue_cuantificar" in nombres
    assert "m02_denue_buscar_area_act" not in nombres
    especificacion = next(e for e in especificaciones if e["nombre"] == "m02_denue_cuantificar")
    assert "/Cuantificar/111,112/01001,01005/0/" in especificacion["url"]
    assert especificacion["token"] == "VETA_TOKEN_DENUE"
    with (GRABADAS / "m02_denue_cuantificar.json").open(encoding="utf-8") as archivo:
        respuesta = json.load(archivo)
    assert isinstance(respuesta, list) and respuesta
    for fila in respuesta:
        assert set(fila) == {"AE", "AG", "Total"}  # solo conteos: nada personal
        assert fila["Total"].isdigit()
    totales = {(f["AE"], f["AG"]): int(f["Total"]) for f in respuesta}
    assert totales == {("111", "01001"): 0, ("111", "01005"): 0, ("112", "01001"): 4, ("112", "01005"): 1}
