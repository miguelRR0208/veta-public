"""Revisión de hallazgos (E5, sesión 2; R7): dominio y casos de uso con falsos.

Decisiones del 5 nov: corregir = otra oración, tipo o confianza con la misma evidencia (nace revisado, con
origen `persona`, y hereda la clave y la huella de la regla para que la regla no lo pise); reemplazar = otro
hallazgo existente toma el lugar del anterior (así se resuelven a mano los repetidos entre el paquete y las
reglas). Lo caducado queda como rastro: no se revisa, corrige ni reemplaza.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from veta.hallazgos.aplicacion.motor import EVENTO_CADUCADO
from veta.hallazgos.aplicacion.revision import (
    NoEncontrado,
    corregir_hallazgo,
    descartar_hallazgo,
    reemplazar_hallazgo,
    revisar_hallazgo,
)
from veta.hallazgos.dominio.hallazgo import (
    DESCARTADO,
    REEMPLAZADO,
    REVISADO,
    Correccion,
    EnRevision,
    HallazgoCaducado,
    HallazgoInvalido,
    Reemplazo,
    SinEvidencia,
    calcular_huella,
    corregir,
    descartar,
    reemplazar,
    revisar,
)
from veta.plataforma.aplicacion import operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso

HOY = date(2026, 11, 5)
AHORA = datetime(2026, 11, 5, 12, tzinfo=UTC)
ORACION = (
    "El municipio con el valor más alto de «Agua» en el estado es Uno (90 %, lugar 1 de 3) (INEGI, 2025)."
)


def _h(**cambios: object) -> EnRevision:
    base = EnRevision(
        id=10,
        hallazgo_id="r-00010",
        estado="borrador",
        caducado=False,
        evidencias=2,
        oracion=ORACION,
        tipo="extremo_estatal",
        confianza="alta",
        comparable=None,
        marcas=(),
        valores={"x.valor": "90", "x.lugar": "1", "total": "3", "periodo": "2025"},
        caducidad=date(2027, 5, 4),
        clave_regla="extremo_estatal:I-050:primeros",
        huella_regla=None,
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


# --- dominio


def test_revisar_y_descartar_piden_que_siga_vigente() -> None:
    assert revisar("borrador", evidencias=1) == REVISADO
    assert descartar("revisado") == DESCARTADO
    with pytest.raises(SinEvidencia):
        revisar("borrador", evidencias=0)
    with pytest.raises(HallazgoCaducado):
        revisar("borrador", evidencias=1, caducado=True)
    with pytest.raises(HallazgoCaducado):
        descartar("borrador", caducado=True)


def test_la_huella_es_la_de_la_regla_si_se_guardo_y_si_no_la_de_lo_que_dice() -> None:
    h = _h()
    assert h.huella == calcular_huella(h.tipo, h.oracion, h.confianza, h.comparable, h.marcas)
    assert _h(huella_regla="abc").huella == "abc"


def test_corregir_conserva_la_huella_de_la_regla() -> None:
    h = _h()
    c = corregir(h, oracion="  Uno tiene el valor más alto de «Agua»:  90 %, lugar 1 de 3 (2025). ", hoy=HOY)
    assert c == Correccion(
        oracion="Uno tiene el valor más alto de «Agua»: 90 %, lugar 1 de 3 (2025).",
        tipo="extremo_estatal",
        confianza="alta",
        huella_regla=h.huella,
    )
    # Un hallazgo que no salió de una regla no lleva huella de regla.
    assert corregir(_h(clave_regla=None), oracion="Otra redacción", hoy=HOY).huella_regla is None
    assert corregir(h, oracion=ORACION, confianza="media", hoy=HOY).confianza == "media"


@pytest.mark.parametrize(
    ("cambios", "oracion", "error"),
    [
        ({}, "Uno tiene 95 %", HallazgoInvalido),  # número que no está en la evidencia
        ({}, "   ", HallazgoInvalido),
        ({}, ORACION, HallazgoInvalido),  # no cambia nada
        ({"evidencias": 0}, "Otra", SinEvidencia),
        ({"caducado": True}, "Otra", HallazgoCaducado),
    ],
)
def test_corregir_rechaza(cambios: dict[str, object], oracion: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        corregir(_h(**cambios), oracion=oracion, hoy=HOY)


def test_corregir_rechaza_tipo_y_confianza_fuera_de_catalogo() -> None:
    with pytest.raises(HallazgoInvalido):
        corregir(_h(), oracion="Otra", tipo="opinion", hoy=HOY)
    with pytest.raises(HallazgoInvalido):
        corregir(_h(), oracion="Otra", confianza="total", hoy=HOY)


def test_un_hallazgo_sin_valores_admite_los_numeros_de_su_oracion_original() -> None:
    importado = _h(valores={}, oracion="Tres actores hablan de agua en 2025", clave_regla=None)
    assert corregir(importado, oracion="En 2025 hablan de agua", hoy=HOY).oracion == "En 2025 hablan de agua"
    with pytest.raises(HallazgoInvalido):
        corregir(importado, oracion="En 2026 hablan de agua", hoy=HOY)


def test_reemplazar_pasa_la_clave_de_la_regla_al_sustituto() -> None:
    viejo, nuevo = _h(), _h(id=3, hallazgo_id="h-0003", clave_regla=None)
    assert reemplazar(viejo, nuevo) == Reemplazo(viejo.clave_regla, viejo.huella)
    assert reemplazar(replace(viejo, clave_regla=None), nuevo) == Reemplazo(None, None)


@pytest.mark.parametrize(
    ("viejo", "nuevo"),
    [
        ({}, {"id": 10}),  # a sí mismo
        ({"caducado": True}, {}),
        ({}, {"caducado": True}),
        ({}, {"estado": "descartado"}),
        ({}, {"reemplaza_id": 1}),
        ({}, {"clave_regla": "cambio_fuerte:I-050"}),  # los dos de regla
    ],
)
def test_reemplazar_rechaza(viejo: dict[str, object], nuevo: dict[str, object]) -> None:
    sustituto = _h(id=3, hallazgo_id="h-0003", clave_regla=None)
    with pytest.raises(HallazgoInvalido):
        reemplazar(_h(**viejo), replace(sustituto, **nuevo))  # type: ignore[arg-type]


# --- casos de uso


class RepoFalso:
    def __init__(self, *hallazgos: EnRevision) -> None:
        self.hallazgos = {h.hallazgo_id: h for h in hallazgos}
        self.estados: list[tuple[int, str, int | None]] = []
        self.correcciones: list[tuple[int, Correccion]] = []
        self.reemplazos: list[tuple[int, int, Reemplazo]] = []

    def leer(self, campana_id: int, hallazgo_id: str) -> EnRevision | None:
        return self.hallazgos.get(hallazgo_id)

    def cambiar_estado(
        self, campana_id: int, id_: int, estado: str, usuario_id: int | None, ahora: datetime
    ) -> None:
        self.estados.append((id_, estado, usuario_id))

    def guardar_correccion(
        self,
        campana_id: int,
        original: EnRevision,
        correccion: Correccion,
        *,
        hoy: date,
        usuario_id: int | None,
        ahora: datetime,
    ) -> str:
        self.correcciones.append((original.id, correccion))
        return "p-00001"

    def guardar_reemplazo(
        self,
        campana_id: int,
        viejo: EnRevision,
        nuevo: EnRevision,
        reemplazo: Reemplazo,
        *,
        usuario_id: int | None,
        ahora: datetime,
    ) -> None:
        self.reemplazos.append((viejo.id, nuevo.id, reemplazo))


@pytest.fixture
def servicios() -> Iterator[tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos]]:
    anteriores = operacion.servicios_actuales()
    outbox, bitacora, avisos = OutboxFalso(), BitacoraFalsa(), AvisosFalsos()
    operacion.configurar(outbox=outbox, bitacora=bitacora, avisos=avisos)
    yield outbox, bitacora, avisos
    operacion.restaurar(anteriores)


Servicios = tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos]


def test_revisar_y_descartar_dejan_bitacora_de_revision_sin_el_texto(servicios: Servicios) -> None:
    _, bitacora, _ = servicios
    repo = RepoFalso(_h())
    assert revisar_hallazgo(1, "r-00010", repo=repo, usuario_id=5, ahora=AHORA) == REVISADO
    assert descartar_hallazgo(1, "r-00010", repo=repo, usuario_id=5, ahora=AHORA) == DESCARTADO
    assert repo.estados == [(10, REVISADO, 5), (10, DESCARTADO, 5)]
    assert [(e.accion, e.objeto_id, e.usuario_id, e.campana_id) for e in bitacora.entradas] == [
        ("revision", 10, 5, 1),
        ("revision", 10, 5, 1),
    ]
    assert [e.detalle for e in bitacora.entradas] == [
        {"accion": "revisar", "hallazgo": "r-00010"},
        {"accion": "descartar", "hallazgo": "r-00010"},
    ]


def test_un_hallazgo_de_otra_campana_o_inexistente_no_se_encuentra(servicios: Servicios) -> None:
    with pytest.raises(NoEncontrado):
        revisar_hallazgo(1, "r-99999", repo=RepoFalso(), usuario_id=5, ahora=AHORA)


def test_corregir_guarda_publica_el_caducado_y_no_avisa(servicios: Servicios) -> None:
    outbox, bitacora, avisos = servicios
    repo = RepoFalso(_h())
    nuevo = corregir_hallazgo(
        1,
        "r-00010",
        oracion="Uno tiene el valor más alto (90 %)",
        repo=repo,
        usuario_id=5,
        hoy=HOY,
        ahora=AHORA,
    )
    assert nuevo == "p-00001" and repo.correcciones[0][0] == 10
    assert [(e.nombre, e.carga) for e in outbox.eventos] == [
        (EVENTO_CADUCADO, {"campana_id": 1, "hallazgo_id": 10, "motivo": REEMPLAZADO})
    ]
    assert bitacora.entradas[0].detalle == {"accion": "corregir", "hallazgo": "r-00010", "correccion": nuevo}
    assert avisos.emitidos == []  # lo hizo la persona: no hace falta avisarle


def test_corregir_invalido_no_guarda_nada(servicios: Servicios) -> None:
    outbox, bitacora, _ = servicios
    repo = RepoFalso(_h())
    with pytest.raises(HallazgoInvalido):
        corregir_hallazgo(
            1, "r-00010", oracion="Uno tiene 99 %", repo=repo, usuario_id=5, hoy=HOY, ahora=AHORA
        )
    assert (repo.correcciones, outbox.eventos, bitacora.entradas) == ([], [], [])


def test_reemplazar_con_otro_hallazgo_de_la_campana(servicios: Servicios) -> None:
    outbox, bitacora, _ = servicios
    viejo, nuevo = _h(), _h(id=3, hallazgo_id="h-0003", clave_regla=None)
    repo = RepoFalso(viejo, nuevo)
    reemplazar_hallazgo(1, "r-00010", por="h-0003", repo=repo, usuario_id=5, ahora=AHORA)
    assert repo.reemplazos == [(10, 3, Reemplazo(viejo.clave_regla, viejo.huella))]
    assert [e.carga["hallazgo_id"] for e in outbox.eventos] == [10]
    assert bitacora.entradas[0].detalle == {"accion": "reemplazar", "hallazgo": "r-00010", "por": "h-0003"}
    with pytest.raises(NoEncontrado):
        reemplazar_hallazgo(1, "r-00010", por="h-9999", repo=repo, usuario_id=5, ahora=AHORA)
