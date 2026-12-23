"""Unidad: lectura de evidencia y discurso de entorno, con un lector falso (patrón de ADR-039)."""

from collections.abc import Collection

import pytest

from veta.entorno.aplicacion import evidencia
from veta.entorno.aplicacion.evidencia import ClaveNoValida, NoEncontrado
from veta.entorno.puertos.evidencia import DiscursoMunicipio, DocumentoLeido, EvidenciaLeida, Ubicacion


class Falso:
    def __init__(self) -> None:
        self.pedidos: list[Collection[str]] = []

    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]:
        self.pedidos.append(ids)
        return [
            Ubicacion("afirmacion", 1, "a-1"),
            Ubicacion("propuesta", 2, "a-1"),
            Ubicacion("cifra_citada", 3, "c-1"),
        ]

    def temas(self) -> dict[str, int]:
        return {"agua": 5}

    def evidencia(self, tipo: str, clave: str) -> EvidenciaLeida | None:
        return EvidenciaLeida(tipo, clave, "resumen", True) if clave == "existe" else None

    def documento(self, doc_id: str) -> DocumentoLeido | None:
        return None

    def discurso_municipio(self, cvegeo: str, limite: int) -> DiscursoMunicipio:
        return DiscursoMunicipio(cvegeo, limite, 0, 0, 0, None, None)


def test_ubicar_agrupa_por_id_y_conserva_las_tablas_en_las_que_esta() -> None:
    f = Falso()
    r = evidencia.ubicar_evidencia({"a-1", "c-1"}, lector=f)
    assert sorted(u.tipo for u in r["a-1"]) == ["afirmacion", "propuesta"]
    assert [u.tipo for u in r["c-1"]] == ["cifra_citada"]


def test_ubicar_sin_ids_no_consulta_nada() -> None:
    f = Falso()
    assert evidencia.ubicar_evidencia(set(), lector=f) == {}
    assert f.pedidos == []


def test_leer_evidencia_rechaza_tipos_que_no_son_de_entorno_y_ids_que_no_existen() -> None:
    f = Falso()
    assert evidencia.leer_evidencia("afirmacion", "existe", lector=f).clave == "existe"
    with pytest.raises(NoEncontrado, match="no es un tipo"):
        evidencia.leer_evidencia("evento", "existe", lector=f)
    with pytest.raises(NoEncontrado, match="No existe"):
        evidencia.leer_evidencia("afirmacion", "otro", lector=f)


def test_el_discurso_de_un_municipio_exige_una_clave_de_cinco_digitos() -> None:
    f = Falso()
    assert evidencia.discurso_del_municipio("32010", limite=7, lector=f).afirmaciones == 7
    for mala in ("32", "3201x", "320101", ""):
        with pytest.raises(ClaveNoValida):
            evidencia.discurso_del_municipio(mala, lector=f)


def test_sin_lector_configurado_se_avisa_con_claridad(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evidencia, "_lector", None)
    with pytest.raises(RuntimeError, match="sin configurar"):
        evidencia.temas_de_discurso()
