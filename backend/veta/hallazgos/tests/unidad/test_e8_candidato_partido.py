"""E8, regla `candidato_contra_partido` (rehecha en la sesión 9): solo lo que supera el margen publicado, un
hallazgo por actor y encuesta y uno general con al menos dos casas en el mismo sentido."""

from datetime import date
from decimal import Decimal

from veta.hallazgos.dominio import motor
from veta.hallazgos.dominio.motor import Contendiente, DiferenciaEncuesta, Discurso, reglas_discurso

HOY = date(2026, 11, 10)


def _dif(
    candidato: str = "33.1",
    partido: str = "26.1",
    *,
    margen: Decimal | None = Decimal("3.4"),
    medio_propio: bool = False,
    actor: int = 1,
    encuesta: tuple[int, str, str] = (7, "enc_a", "Casa A"),
    escenario: str = "base",
    contra: str = "postulacion",
) -> DiferenciaEncuesta:
    c, p = Decimal(candidato), Decimal(partido)
    supera = None if margen is None else abs(c - p) > margen
    return DiferenciaEncuesta(
        encuesta[0], encuesta[1], encuesta[2], date(2026, 10, 3), margen, medio_propio, escenario, actor,
        "intencion_bruta", c, "Partido X", "partidos", p, c - p, contra, supera,
    )  # fmt: skip


def _correr(*difs: DiferenciaEncuesta) -> list:  # type: ignore[type-arg]
    d = Discurso(
        (Contendiente(1, "Candidato A", True), Contendiente(2, "Candidata B", False)), (), (), (), (), difs
    )
    return [
        h
        for h in reglas_discurso(d, desde=HOY, hoy=HOY, minimo_afirmaciones=1, minimo_documentos=1, dias=30)
        if h.regla == "candidato_contra_partido"
    ]


def test_un_hallazgo_por_encuesta_cuando_supera_el_margen() -> None:
    [h] = _correr(_dif())
    assert h.tipo == "contraste" and h.confianza == "media"
    assert "más intención bruta" in h.oracion and "33.1 %" in h.oracion and "26.1 %" in h.oracion
    assert "7 puntos" in (h.base_calculo or "") and "margen publicado 3.4" in (h.base_calculo or "")
    assert [(e.tipo, e.referencia_id) for e in h.evidencia] == [("encuesta", 7)]
    assert h.clave_regla == "candidato_contra_partido:1:enc_a:mas"


def test_dentro_del_margen_o_sin_margen_no_hay_hallazgo() -> None:
    assert _correr(_dif("13.4", "13.2", margen=Decimal("3.7"))) == []
    assert _correr(_dif("19", "13", margen=None)) == []


def test_varios_escenarios_de_la_misma_encuesta_van_en_un_hallazgo() -> None:
    [h] = _correr(_dif("17.8", "12.5", escenario="esc_1"), _dif("19.3", "12.5", escenario="esc_2"))
    assert "«esc_1»" in h.oracion and "«esc_2»" in h.oracion


def test_por_debajo_de_su_coalicion_y_en_medio_propio() -> None:
    [h] = _correr(_dif("17.9", "28.5", actor=2, medio_propio=True))
    assert "menos intención bruta" in h.oracion
    assert h.confianza == "baja" and h.marcas == ("medio_propio",)
    assert _correr(_dif(actor=99)) == []  # fuera de los contendientes


def test_general_con_dos_casas_en_el_mismo_sentido() -> None:
    hs = _correr(
        _dif("22", "17", margen=Decimal("3.1"), encuesta=(1, "enc_k", "Casa K")),
        _dif("33.1", "26.1", encuesta=(2, "enc_m", "Casa M")),
        _dif("13", "13.2", encuesta=(3, "enc_g", "Casa G")),  # dentro del margen: no cuenta
    )
    [general] = [h for h in hs if ":general:" in h.clave_regla]
    assert len(hs) == 3
    assert "2 casas distintas (Casa K y Casa M)" in general.oracion
    assert [e.referencia_id for e in general.evidencia] == [1, 2]
    assert "de 5 a 7 puntos" in (general.base_calculo or "")


def test_general_con_mas_encuestas_que_casas() -> None:
    """El número de casas de la oración tiene que estar en su evidencia aunque no coincida con el de
    encuestas (antes el hallazgo se rechazaba y detenía el evento de encuestas)."""
    hs = _correr(
        _dif("22", "17", margen=Decimal("3.1"), encuesta=(1, "enc_k", "Casa K")),
        _dif("23", "17", margen=Decimal("3.1"), encuesta=(2, "enc_k2", "Casa K")),
        _dif("33.1", "26.1", encuesta=(3, "enc_m", "Casa M")),
    )
    [general] = [h for h in hs if ":general:" in h.clave_regla]
    assert "2 casas distintas (Casa K y Casa M)" in general.oracion
    assert general.valores["num_casas"] == "2" and general.valores["encuestas"] == "3"


def test_sin_general_con_una_sola_casa_o_en_sentidos_contrarios() -> None:
    una = _correr(
        _dif("22", "17", encuesta=(1, "enc_k", "Casa K")),
        _dif("23", "17", encuesta=(2, "enc_k2", "Casa K")),  # otra encuesta de la misma casa
    )
    assert len(una) == 2 and not any(":general:" in h.clave_regla for h in una)
    contrarios = _correr(
        _dif("22", "17", encuesta=(1, "enc_k", "Casa K")),
        _dif("33", "26", encuesta=(2, "enc_m", "Casa M")),
        _dif("10", "20", encuesta=(3, "enc_t", "Casa T")),
    )
    assert len(contrarios) == 3 and not any(":general:" in h.clave_regla for h in contrarios)


def test_la_regla_esta_encendida() -> None:
    assert "candidato_contra_partido" in motor.REGLAS_DISCURSO
    assert motor.MINIMO_CASAS == 2
