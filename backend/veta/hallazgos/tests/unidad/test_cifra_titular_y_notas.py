"""Regla `cifra_titular` (decisión AD) y notas privadas de la campaña (E5, sesión 2)."""

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal

import pytest

from veta.compartido.cifras import frase_cifra, numeros_sin_sustento
from veta.hallazgos.aplicacion.notas import NoEncontrado, borrar_nota, crear_nota, editar_nota
from veta.hallazgos.dominio.hallazgo import Evidencia
from veta.hallazgos.dominio.motor import REGLAS_DATOS, DatoCitableRevisado, cifras_titulares
from veta.hallazgos.dominio.nota import MAXIMO, NotaInvalida, validar_nota
from veta.plataforma.aplicacion import operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso

HOY = date(2026, 11, 5)


def _dato(**cambios: object) -> DatoCitableRevisado:
    frase, valores = frase_cifra(
        territorio="Municipio Uno",
        indicador="Viviendas con internet",
        unidad="porcentaje",
        valor=Decimal("75.7"),
        periodo="2025",
        fuente="INEGI, EIC 2025",
        anterior=(Decimal("48.1"), "2020"),
    )
    base: dict[str, object] = {
        "dato_id": 4,
        "tema_id": 9,
        "cvegeo": "32010",
        "frase": frase,
        "valores": valores,
        "valor_id": 70,
        "anterior_id": 60,
        "indicador": "Viviendas con internet",
        "cv": None,
        "marcas": (),
    }
    return DatoCitableRevisado(**(base | cambios))  # type: ignore[arg-type]


def test_una_cifra_titular_por_dato_citable_revisado() -> None:
    assert "cifra_titular" in REGLAS_DATOS
    [h] = cifras_titulares([_dato()], hoy=HOY, dias=180)
    assert (h.regla, h.tipo, h.clave_regla) == ("cifra_titular", "cifra_titular", "cifra_titular:9:32010")
    assert h.oracion == _dato().frase and numeros_sin_sustento(h.oracion, h.valores) == []
    assert h.evidencia == (Evidencia("indicador_valor", 60, "60"), Evidencia("indicador_valor", 70, "70"))
    assert (h.confianza, h.caducidad, h.municipios) == ("alta", HOY + timedelta(days=180), ("32010",))
    assert h.base_calculo and "revisado" in h.base_calculo


def test_la_cifra_titular_hereda_la_confianza_y_las_marcas_del_valor() -> None:
    [h] = cifras_titulares(
        [_dato(cv=Decimal("20"), marcas=("estimado",), anterior_id=None)], hoy=HOY, dias=30
    )
    assert (h.confianza, h.marcas, len(h.evidencia)) == ("media", ("estimado",), 1)
    # La entidad no es municipio: no se liga a municipios.
    assert cifras_titulares([_dato(cvegeo="32")], hoy=HOY, dias=30)[0].municipios == ()
    # Precisión baja: no hay cifra titular.
    assert cifras_titulares([_dato(cv=Decimal("31"))], hoy=HOY, dias=30) == []


# --- notas


def test_validar_nota() -> None:
    assert validar_nota("  Revisar con el equipo  ", "territorio", "32010") == (
        "Revisar con el equipo",
        "territorio",
        "32010",
    )
    assert validar_nota("Suelta", None, None) == ("Suelta", None, None)
    for texto, tipo, clave in [
        ("", None, None),
        ("x" * (MAXIMO + 1), None, None),
        ("Texto", "persona", "1"),
        ("Texto", "actor", None),
        ("Texto", None, "PAN"),
    ]:
        with pytest.raises(NotaInvalida):
            validar_nota(texto, tipo, clave)


class RepoNotas:
    def __init__(self) -> None:
        self.notas: dict[int, tuple[str, str | None, int | None]] = {}
        self.ligables = {("territorio", "32010"): 77}

    def resolver(self, campana_id: int, ligada_tipo: str, ligada_clave: str) -> int | None:
        return self.ligables.get((ligada_tipo, ligada_clave))

    def crear(
        self,
        campana_id: int,
        texto: str,
        ligada_tipo: str | None,
        ligada_id: int | None,
        usuario_id: int | None,
    ) -> int:
        nuevo = len(self.notas) + 1
        self.notas[nuevo] = (texto, ligada_tipo, ligada_id)
        return nuevo

    def editar(self, campana_id: int, nota_id: int, texto: str, usuario_id: int | None) -> bool:
        if nota_id not in self.notas:
            return False
        _, tipo, ligada = self.notas[nota_id]
        self.notas[nota_id] = (texto, tipo, ligada)
        return True

    def borrar(self, campana_id: int, nota_id: int) -> bool:
        return self.notas.pop(nota_id, None) is not None


@pytest.fixture
def bitacora() -> Iterator[BitacoraFalsa]:
    anteriores = operacion.servicios_actuales()
    falsa = BitacoraFalsa()
    operacion.configurar(outbox=OutboxFalso(), bitacora=falsa, avisos=AvisosFalsos())
    yield falsa
    operacion.restaurar(anteriores)


def test_crear_editar_y_borrar_una_nota_con_bitacora_sin_el_texto(bitacora: BitacoraFalsa) -> None:
    repo = RepoNotas()
    nota = crear_nota(
        1, texto="Ver con el equipo", ligada_tipo="territorio", ligada_clave="32010", repo=repo, usuario_id=5
    )
    assert repo.notas[nota] == ("Ver con el equipo", "territorio", 77)
    editar_nota(1, nota, texto="Visto", repo=repo, usuario_id=5)
    assert repo.notas[nota][0] == "Visto"
    borrar_nota(1, nota, repo=repo, usuario_id=5)
    assert repo.notas == {}
    assert [(e.accion, e.objeto_tipo, e.objeto_id) for e in bitacora.entradas] == [
        ("alta", "campana.nota", nota),
        ("cambio", "campana.nota", nota),
        ("baja", "campana.nota", nota),
    ]
    assert all("Visto" not in str(e.detalle) and "equipo" not in str(e.detalle) for e in bitacora.entradas)


def test_una_nota_ligada_a_algo_que_no_existe_no_se_guarda(bitacora: BitacoraFalsa) -> None:
    repo = RepoNotas()
    with pytest.raises(NoEncontrado):
        crear_nota(1, texto="Texto", ligada_tipo="territorio", ligada_clave="99999", repo=repo, usuario_id=5)
    with pytest.raises(NoEncontrado):
        editar_nota(1, 42, texto="Texto", repo=repo, usuario_id=5)
    with pytest.raises(NoEncontrado):
        borrar_nota(1, 42, repo=repo, usuario_id=5)
    assert repo.notas == {} and bitacora.entradas == []
