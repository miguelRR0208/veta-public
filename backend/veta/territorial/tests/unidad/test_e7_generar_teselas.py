"""Unidad: generar las teselas PMTiles de E7 (E7, Sesión 3, ADR-004, RT-16).

Con repositorio y herramientas falsos: nada sale a la red ni se ejecuta Tippecanoe de verdad.
El GeoJSON que se escribe lleva solo las propiedades permitidas de la capa; el archivo final
queda en la salida con su huella en el manifiesto de capas, y el linaje apunta a la versión
de origen. Sin geometrías, sin fuente: se detiene en voz alta, no se publica una capa vacía.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from veta.territorial.aplicacion.generar_teselas import (
    CapaGenerada,
    TeselasImposibles,
    actualizar_manifiesto_capas,
    generar_teselas,
)

GEOJSON_PUNTO = '{"type": "Point", "coordinates": [-102.5, 22.7]}'


@dataclass
class RepoFalso:
    localidades: list[dict[str, Any]] = field(default_factory=list)
    cobertura: list[dict[str, Any]] = field(default_factory=list)
    carretera: list[dict[str, Any]] = field(default_factory=list)

    def localidades_de_version(self, version_id: int) -> list[dict[str, Any]]:
        return list(self.localidades)

    def cobertura_de_version(self, version_id: int) -> list[dict[str, Any]]:
        return list(self.cobertura)

    def red_carretera_de_version(self, version_id: int) -> list[dict[str, Any]]:
        return list(self.carretera)


@dataclass
class HerramientasFalsas:
    ordenes: list[list[str]] = field(default_factory=list)
    crear: bool = True

    def ejecutar(self, orden: list[str]) -> None:
        self.ordenes.append(list(orden))
        if self.crear:
            destino = Path(orden[orden.index("-o") + 1])
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(b"PMTILES-FALSO")


@dataclass
class LinajeFalso:
    registros: list[tuple[str, int, tuple[int, ...]]] = field(default_factory=list)

    def registrar(self, destino_tipo: str, destino_id: int, versiones: list[int]) -> None:
        self.registros.append((destino_tipo, destino_id, tuple(versiones)))


def _repo() -> RepoFalso:
    return RepoFalso(
        localidades=[
            {
                "geojson": GEOJSON_PUNTO,
                "propiedades": {
                    "cvegeo": "320010001",
                    "nombre": "Zacatecas",
                    "municipio": "32056",
                    "ambito": "urbana",
                    "poblacion_2020": 138,
                    "Telefono": "4920000000",  # se filtra: nunca sale en la tesela
                },
            }
        ]
    )


def test_genera_la_capa_de_localidades(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    linaje = LinajeFalso()
    salida = tmp_path / "tiles"
    generada = generar_teselas(
        "localidades",
        5,
        repo=_repo(),
        herramientas=herramientas,
        salida=salida,
        trabajo=tmp_path / "trabajo",
        registrar_linaje=linaje.registrar,
    )
    assert isinstance(generada, CapaGenerada)
    assert generada.archivo == "localidades.pmtiles"
    assert (salida / "localidades.pmtiles").read_bytes() == b"PMTILES-FALSO"
    assert len(generada.sha256) == 64 and generada.tamano > 0
    assert generada.version_id == 5
    assert herramientas.ordenes[0][0] == "tippecanoe"
    assert linaje.registros == [("tiles.localidades", 5, (5,))]


class HerramientasQueFallanADuras:
    """Escribe un archivo a medias y luego falla, como un Tippecanoe interrumpido."""

    def ejecutar(self, orden: list[str]) -> None:
        destino = Path(orden[orden.index("-o") + 1])
        destino.write_bytes(b"PARCIAL")
        raise RuntimeError("tippecanoe se interrumpió")


def test_una_falla_de_tippecanoe_no_pisa_la_tesela_publicada(tmp_path: Path) -> None:
    salida = tmp_path / "tiles"
    salida.mkdir()
    (salida / "localidades.pmtiles").write_bytes(b"TESELA-BUENA")
    with pytest.raises(RuntimeError, match="interrumpió"):
        generar_teselas(
            "localidades",
            5,
            repo=_repo(),
            herramientas=HerramientasQueFallanADuras(),
            salida=salida,
            trabajo=tmp_path / "trabajo",
        )
    assert (salida / "localidades.pmtiles").read_bytes() == b"TESELA-BUENA"  # la anterior sigue intacta
    assert sorted(p.name for p in salida.iterdir()) == ["localidades.pmtiles"]  # sin archivos parciales


def test_el_geojson_lleva_solo_propiedades_permitidas(tmp_path: Path) -> None:
    generar_teselas(
        "localidades",
        5,
        repo=_repo(),
        herramientas=HerramientasFalsas(),
        salida=tmp_path / "tiles",
        trabajo=tmp_path / "trabajo",
    )
    geojson = json.loads((tmp_path / "trabajo" / "localidades.geojson").read_text(encoding="utf-8"))
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == 1
    assert geojson["features"][0]["geometry"] == {"type": "Point", "coordinates": [-102.5, 22.7]}
    assert "Telefono" not in geojson["features"][0]["properties"]
    assert geojson["features"][0]["properties"]["cvegeo"] == "320010001"


def test_sin_geometrias_se_detiene_sin_publicar_nada(tmp_path: Path) -> None:
    herramientas = HerramientasFalsas()
    with pytest.raises(TeselasImposibles, match="sin geometrías"):
        generar_teselas(
            "localidades",
            5,
            repo=RepoFalso(),
            herramientas=herramientas,
            salida=tmp_path / "tiles",
            trabajo=tmp_path / "trabajo",
        )
    assert herramientas.ordenes == []
    assert not (tmp_path / "tiles").exists()


def test_red_carretera_sin_fuente_se_detiene(tmp_path: Path) -> None:
    # P-20: la Red Nacional de Caminos 2025 sigue en curso; sin versión cargada no hay tesela.
    with pytest.raises(TeselasImposibles, match="sin geometrías"):
        generar_teselas(
            "red_carretera",
            5,
            repo=_repo(),
            herramientas=HerramientasFalsas(),
            salida=tmp_path / "tiles",
            trabajo=tmp_path / "trabajo",
        )


def test_capa_desconocida_se_detiene(tmp_path: Path) -> None:
    with pytest.raises(TeselasImposibles, match="capa"):
        generar_teselas(
            "satelite",
            5,
            repo=_repo(),
            herramientas=HerramientasFalsas(),
            salida=tmp_path / "tiles",
            trabajo=tmp_path / "trabajo",
        )


def test_manifiesto_de_capas_se_actualiza_sin_borrar_las_demas(tmp_path: Path) -> None:
    salida = tmp_path / "tiles"
    salida.mkdir()
    (salida / "manifiesto_capas.json").write_text(
        json.dumps({"version": 1, "capas": {"cobertura_movil": {"archivo": "cobertura_movil.pmtiles"}}}),
        encoding="utf-8",
    )
    generada = CapaGenerada(
        capa="localidades",
        archivo="localidades.pmtiles",
        sha256="b" * 64,
        tamano=10,
        origen="ITER 2020 (versión 5)",
        version_id=5,
    )
    actualizar_manifiesto_capas(salida, generada)
    manifiesto = json.loads((salida / "manifiesto_capas.json").read_text(encoding="utf-8"))
    assert manifiesto["capas"]["cobertura_movil"]["archivo"] == "cobertura_movil.pmtiles"
    assert manifiesto["capas"]["localidades"]["archivo"] == "localidades.pmtiles"
    assert manifiesto["capas"]["localidades"]["version_id"] == 5


def test_retirar_tesela_borra_el_archivo_y_su_entrada_del_manifiesto(tmp_path: Path) -> None:
    from veta.territorial.aplicacion.generar_teselas import retirar_tesela

    salida = tmp_path / "tiles"
    salida.mkdir()
    (salida / "localidades.pmtiles").write_bytes(b"PMTILES-FALSO")
    (salida / "cobertura_movil.pmtiles").write_bytes(b"PMTILES-FALSO")
    (salida / "manifiesto_capas.json").write_text(
        json.dumps(
            {
                "version": 1,
                "capas": {
                    "localidades": {"archivo": "localidades.pmtiles", "version_id": 5},
                    "cobertura_movil": {"archivo": "cobertura_movil.pmtiles", "version_id": 9},
                },
            }
        ),
        encoding="utf-8",
    )
    quitados: list[tuple[str, list[int]]] = []
    assert (
        retirar_tesela(
            "localidades",
            5,
            salida=salida,
            quitar_linaje=lambda tipo, ids: quitados.append((tipo, ids)),
        )
        is True
    )
    assert not (salida / "localidades.pmtiles").exists()
    assert (salida / "cobertura_movil.pmtiles").exists()  # la otra capa no se toca
    manifiesto = json.loads((salida / "manifiesto_capas.json").read_text(encoding="utf-8"))
    assert "localidades" not in manifiesto["capas"]
    assert "cobertura_movil" in manifiesto["capas"]
    assert quitados == [("tiles.localidades", [5])]


def test_retirar_tesela_de_otra_version_no_borra_nada(tmp_path: Path) -> None:
    from veta.territorial.aplicacion.generar_teselas import retirar_tesela

    salida = tmp_path / "tiles"
    salida.mkdir()
    (salida / "localidades.pmtiles").write_bytes(b"PMTILES-FALSO")
    (salida / "manifiesto_capas.json").write_text(
        json.dumps(
            {
                "version": 1,
                "capas": {
                    "localidades": {"archivo": "localidades.pmtiles", "version_id": 5},
                },
            }
        ),
        encoding="utf-8",
    )
    assert retirar_tesela("localidades", 6, salida=salida) is False
    assert (salida / "localidades.pmtiles").exists()
