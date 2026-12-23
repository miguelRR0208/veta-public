"""E11, sesión 3 (decisión 18): la evidencia `demanda_ciudadana` se abre como la señal de entorno, sin el
texto del fragmento (el visor muestra tema, tipo, fecha y medio)."""

from collections.abc import Collection, Iterator
from datetime import date

import pytest

from veta.entorno.aplicacion import evidencia as entorno
from veta.hallazgos.aplicacion.evidencia import NoEncontrado, abrir_evidencia

DOCUMENTO = entorno.DocumentoLeido(
    "d-1",
    "nota",
    "Sin agua en la colonia",
    date(2026, 10, 3),
    False,
    "https://x",
    "nota",
    "Medio X",
    False,
    True,
)


class LectorFalso:
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, str]] = []

    def ubicar(self, ids: Collection[str]) -> list[entorno.Ubicacion]:
        return []

    def temas(self) -> dict[str, int]:
        return {}

    def evidencia(self, tipo: str, clave: str) -> entorno.EvidenciaLeida | None:
        self.pedidos.append((tipo, clave))
        if clave != "15":
            return None
        return entorno.EvidenciaLeida(
            tipo="senal_ciudadana",
            clave="15",
            resumen="queja: Agua",
            vigente=True,
            fecha=date(2026, 10, 3),
            datos=(("tipo_senal", "queja"), ("tema", "agua"), ("municipio", "32010")),
            documento=DOCUMENTO,
            localizador="§3",
            contexto=(entorno.FragmentoLeido("§3", "Texto del fragmento", False, True),),
        )

    def documento(self, doc_id: str) -> entorno.DocumentoLeido | None:
        return None

    def discurso_municipio(self, cvegeo: str, limite: int) -> entorno.DiscursoMunicipio:
        raise NotImplementedError


@pytest.fixture
def lector() -> Iterator[LectorFalso]:
    falso = LectorFalso()
    entorno.configurar(falso)
    yield falso
    entorno.configurar(None)


def test_la_demanda_se_abre_sin_el_texto_del_fragmento(lector: LectorFalso) -> None:
    e = abrir_evidencia("demanda_ciudadana", "15")
    assert lector.pedidos == [("senal_ciudadana", "15")]
    assert e.tipo == "demanda_ciudadana" and e.clave == "15"
    assert e.documento == DOCUMENTO  # el medio y la fecha sí
    assert e.contexto == () and e.localizador is None
    assert dict(e.datos)["tema"] == "agua"


def test_una_senal_que_no_existe(lector: LectorFalso) -> None:
    with pytest.raises(NoEncontrado):
        abrir_evidencia("demanda_ciudadana", "99")
