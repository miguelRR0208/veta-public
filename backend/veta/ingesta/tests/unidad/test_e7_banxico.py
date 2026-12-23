"""Unidad: el procesador de las remesas Banxico, cuadro CE166 (E7, Sesión 2, I-061).

Lee el sobre `veta-api-1` del revisor y guarda una fila por serie y trimestre en
`plata.dato_tabular`. Los esperados se calculan desde la respuesta grabada real
(`m02_banxico_historico.json`: 20 series, SE29701 más SE43616 a SE43634), nunca a mano. La puerta
de equivalencias detiene la versión si una serie no tiene municipio sembrado.
"""

import csv
import json
from decimal import Decimal
from pathlib import Path

from veta.ingesta.adaptadores.conjuntos.banxico import CONJUNTO_REMESAS, ProcesadorBanxico

GRABADAS = Path(__file__).resolve().parents[2] / "tests" / "grabadas"
CATALOGOS = Path(__file__).resolve().parents[4] / "catalogos"


def _mapa_equivalencias() -> dict[str, str]:
    with (CATALOGOS / "equivalencias_banxico.csv").open(encoding="utf-8", newline="") as archivo:
        return {fila["clave_externa"]: fila["territorio_clave"] for fila in csv.DictReader(archivo)}


def _sobre(respuesta: dict, ruta: Path) -> Path:
    sobre = {
        "formato": "veta-api-1",
        "api": "banxico",
        "rutas_registros": ["bmx.series", "bmx.series.datos"],
        "consultas": [
            {"url": "https://www.banxico.org.mx/SieAPIRest/service/v1/series", "respuesta": respuesta}
        ],
    }
    ruta.write_text(json.dumps(sobre), encoding="utf-8")
    return ruta


def _respuesta_grabada() -> dict:
    return json.loads((GRABADAS / "m02_banxico_historico.json").read_text(encoding="utf-8"))


def test_lee_la_respuesta_grabada_con_su_equivalencia(tmp_path: Path) -> None:
    respuesta = _respuesta_grabada()
    lote = ProcesadorBanxico(_mapa_equivalencias()).leer(_sobre(respuesta, tmp_path / "sobre.json"))
    series = respuesta["bmx"]["series"]
    total_datos = sum(len(s["datos"]) for s in series)
    assert lote.filas_leidas == total_datos
    assert len(lote.filas) == total_datos  # ningún dato vacío en la grabada
    assert not lote.incidencias
    assert {f.cvegeo for f in lote.filas} <= set(_mapa_equivalencias().values())
    # El total estatal es la entidad 32, con el primer dato de la serie SE29701 de la grabada.
    serie_estatal = next(s for s in series if s["idSerie"] == "SE29701")
    estatal = [f for f in lote.filas if f.cvegeo == "32"]
    assert len(estatal) == len(serie_estatal["datos"])
    assert estatal[0].valores["valores"]["dato"] == Decimal(serie_estatal["datos"][0]["dato"])
    # Una municipal: Genaro Codina (32012) empieza el 2013-01-01 con 0.257637.
    primera = next(f for f in lote.filas if f.cvegeo == "32012")
    assert primera.valores["dimensiones"]["fecha"] == "2013-01-01"
    assert primera.valores["valores"]["dato"] == Decimal("0.257637")


def test_el_total_estatal_es_la_entidad(tmp_path: Path) -> None:
    respuesta = {
        "bmx": {
            "series": [
                {
                    "idSerie": "SE29701",
                    "titulo": "Ingresos por Remesas Familiares Zacatecas",
                    "datos": [{"fecha": "01/01/2013", "dato": "12.5"}],
                }
            ]
        }
    }
    lote = ProcesadorBanxico(_mapa_equivalencias()).leer(_sobre(respuesta, tmp_path / "s.json"))
    assert [f.cvegeo for f in lote.filas] == ["32"]
    assert lote.filas[0].valores["valores"]["dato"] == Decimal("12.5")


def test_una_serie_municipal_sin_equivalencia_detiene_la_version(tmp_path: Path) -> None:
    respuesta = {
        "bmx": {
            "series": [
                {
                    "idSerie": "SE43999",
                    "titulo": "Una serie que nadie sembró",
                    "datos": [{"fecha": "01/01/2013", "dato": "1.0"}],
                }
            ]
        }
    }
    lote = ProcesadorBanxico(_mapa_equivalencias()).leer(_sobre(respuesta, tmp_path / "s.json"))
    assert lote.filas == []
    assert len(lote.incidencias) == 1
    assert "SE43999" in lote.incidencias[0].detalle


def test_no_identificado_se_guarda_aparte_en_la_entidad_sin_chocar_con_el_total(tmp_path: Path) -> None:
    # SE43674 no es un municipio: son las remesas que Banxico no asigna. No lleva equivalencia, no
    # detiene la carga y no pisa el total estatal (misma entidad 32, otra variable).
    respuesta = {
        "bmx": {
            "series": [
                {"idSerie": "SE29701", "datos": [{"fecha": "01/01/2013", "dato": "12.5"}]},
                {"idSerie": "SE43616", "datos": [{"fecha": "01/01/2013", "dato": "0.5"}]},
                {"idSerie": "SE43674", "datos": [{"fecha": "01/01/2013", "dato": "1.25"}]},
            ]
        }
    }
    lote = ProcesadorBanxico(_mapa_equivalencias()).leer(_sobre(respuesta, tmp_path / "s.json"))
    assert not lote.incidencias
    por_clave = {(f.cvegeo, tuple(f.valores["valores"])): f for f in lote.filas}
    total = por_clave[("32", ("dato",))]
    assert total.valores["valores"]["dato"] == Decimal("12.5")  # el total estatal sigue intacto
    residuo = por_clave[("32", ("dato_no_identificado",))]
    assert residuo.valores["valores"]["dato_no_identificado"] == Decimal("1.25")
    assert ("32001", ("dato",)) in por_clave
    assert "SE43674" not in _mapa_equivalencias()  # sigue sin ser un municipio: no se siembra


def test_no_identificado_no_se_confunde_con_el_total_al_comparar_versiones(tmp_path: Path) -> None:
    respuesta = {
        "bmx": {
            "series": [
                {"idSerie": "SE29701", "datos": [{"fecha": "01/01/2013", "dato": "12.5"}]},
                {"idSerie": "SE43674", "datos": [{"fecha": "01/01/2013", "dato": "1.25"}]},
            ]
        }
    }
    procesador = ProcesadorBanxico(_mapa_equivalencias())
    lote = procesador.leer(_sobre(respuesta, tmp_path / "s.json"))
    llaves = procesador.comparables(lote.filas)
    assert len(llaves) == 2  # dos llaves distintas aunque las dos sean de la entidad 32
    assert llaves[("32", "dato|fecha=2013-01-01")] == Decimal("12.5")
    assert llaves[("32", "dato_no_identificado|fecha=2013-01-01")] == Decimal("1.25")


def test_un_dato_vacio_no_es_un_cero(tmp_path: Path) -> None:
    respuesta = {
        "bmx": {
            "series": [
                {
                    "idSerie": "SE43616",
                    "titulo": "Ingresos por Remesas Distribución por Municipio Zacatecas Apozol",
                    "datos": [
                        {"fecha": "01/01/2013", "dato": "0.5"},
                        {"fecha": "01/04/2013", "dato": None},
                        {"fecha": "01/07/2013", "dato": ""},
                    ],
                }
            ]
        }
    }
    lote = ProcesadorBanxico(_mapa_equivalencias()).leer(_sobre(respuesta, tmp_path / "s.json"))
    assert lote.filas_leidas == 3
    assert len(lote.filas) == 1  # solo el dato publicado; los vacíos no se inventan como cero
    assert lote.filas[0].valores["valores"]["dato"] == Decimal("0.5")


def test_el_conjunto_es_el_del_catalogo() -> None:
    assert CONJUNTO_REMESAS == (
        "F-04",
        "Ingresos por remesas por municipio de Zacatecas (cuadro CE166 del SIE)",
    )


def test_sin_mapa_inyectado_se_detiene_en_voz_alta(tmp_path: Path) -> None:
    # Arreglo hexagonal: el procesador ya no lee oro.equivalencia_clave por su cuenta; sin el
    # mapa inyectado por territorial, la versión se detiene en vez de adivinar o leer la base.
    lote = ProcesadorBanxico().leer(_sobre(_respuesta_grabada(), tmp_path / "s.json"))
    assert lote.filas == []
    assert len(lote.incidencias) == 1
    assert "equivalencias" in lote.incidencias[0].detalle


def test_el_proveedor_solo_se_llama_al_leer(tmp_path: Path) -> None:
    # El mapa se resuelve perezoso, al procesar: nada se lee de la base al construir el procesador.
    llamadas: list[int] = []

    def proveedor() -> dict[str, str]:
        llamadas.append(1)
        return _mapa_equivalencias()

    procesador = ProcesadorBanxico(proveedor)
    assert llamadas == []
    lote = procesador.leer(_sobre(_respuesta_grabada(), tmp_path / "s.json"))
    assert llamadas == [1]
    assert lote.filas
    assert not lote.incidencias


def test_el_proveedor_que_falla_detiene_la_version(tmp_path: Path) -> None:
    def proveedor() -> dict[str, str]:
        raise RuntimeError("la base no responde")

    lote = ProcesadorBanxico(proveedor).leer(_sobre(_respuesta_grabada(), tmp_path / "s.json"))
    assert lote.filas == []
    assert len(lote.incidencias) == 1
    assert "equivalencias" in lote.incidencias[0].detalle
