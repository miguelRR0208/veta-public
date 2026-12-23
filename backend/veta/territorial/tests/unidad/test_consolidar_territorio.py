"""Unidad: consolidar el catálogo territorial desde la plata del Marco Geoestadístico (IC-15), con falsos.

Solo actúa con versiones del Marco; guarda entidades y municipios con su padre, y es idempotente (mismas
claves, mismas filas: actualiza, no duplica).
"""

from dataclasses import dataclass, field
from typing import Any

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import EntidadLeida, MunicipioLeido
from veta.territorial.aplicacion.consolidar_territorio import Operacion, consolidar_territorio

GEOM = b"\x01"  # la geometría no se interpreta aquí; pasa tal cual al repositorio


@dataclass
class LectorFalso:
    es_marco: bool = True

    def es_marco_geoestadistico(self, version_id: int) -> bool:
        return self.es_marco

    def territorio_del_marco(self, version_id: int) -> tuple[list[EntidadLeida], list[MunicipioLeido]]:
        return (
            [EntidadLeida("32", "Zacatecas", GEOM)],
            [
                MunicipioLeido("32001", "32", "001", "Apozol", GEOM),
                MunicipioLeido("32010", "32", "010", "Fresnillo", GEOM),
            ],
        )


@dataclass
class RepoFalso:
    entidades: dict[str, dict[str, Any]] = field(default_factory=dict)
    municipios: dict[str, dict[str, Any]] = field(default_factory=dict)

    def guardar_entidad(self, cve_ent: str, nombre: str, geom_wkb: bytes, version_id: int) -> None:
        self.entidades[cve_ent] = {"nombre": nombre, "version": version_id}

    def guardar_municipio(
        self, cvegeo: str, cve_ent: str, cve_mun: str, nombre: str, geom_wkb: bytes, version_id: int
    ) -> None:
        self.municipios[cvegeo] = {
            "cve_ent": cve_ent,
            "cve_mun": cve_mun,
            "nombre": nombre,
            "version": version_id,
        }


class OperacionFalsa(Operacion):
    def __init__(self) -> None:
        self.eventos: list[EventoDominio] = []

    def publicar(self, evento: EventoDominio) -> bool:
        self.eventos.append(evento)
        return True


def test_consolida_entidades_y_municipios_y_avisa() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()

    r = consolidar_territorio(7, lector=LectorFalso(), repo=repo, operacion=operacion)

    assert r is not None
    assert (r.entidades, r.municipios) == (1, 2)
    assert repo.entidades == {"32": {"nombre": "Zacatecas", "version": 7}}
    assert repo.municipios["32010"] == {
        "cve_ent": "32",
        "cve_mun": "010",
        "nombre": "Fresnillo",
        "version": 7,
    }
    (evento,) = operacion.eventos
    assert (evento.nombre, evento.carga, evento.clave_idempotencia) == (
        "oro.territorio_actualizado",
        {"version_id": 7, "entidades": 1, "municipios": 2},
        "territorio:7",
    )


def test_una_version_que_no_es_del_marco_se_ignora() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()

    r = consolidar_territorio(7, lector=LectorFalso(es_marco=False), repo=repo, operacion=operacion)

    assert r is None
    assert repo.municipios == {}
    assert operacion.eventos == []


def test_consolidar_dos_veces_da_lo_mismo() -> None:
    repo, operacion = RepoFalso(), OperacionFalsa()
    consolidar_territorio(7, lector=LectorFalso(), repo=repo, operacion=operacion)
    consolidar_territorio(7, lector=LectorFalso(), repo=repo, operacion=operacion)
    assert len(repo.municipios) == 2
