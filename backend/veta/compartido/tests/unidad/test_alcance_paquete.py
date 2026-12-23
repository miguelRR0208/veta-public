"""Alcance de un paquete de discurso: qué puede retirar al importarse (4 dic 2026)."""

import pytest

from veta.compartido.alcance_paquete import AlcanceInvalido, AlcancePaquete, leer_alcance

PRESENTES = {"documentos": {"d-1", "d-2"}, "encuestas": {"enc_1"}, "propuestas": set(), "trayectoria": set()}


def test_sin_manifiesto_ni_retirar_el_alcance_son_los_documentos_que_trae() -> None:
    for manifiesto in (None, "", "{}", '{"contrato": "1.3"}'):
        a = leer_alcance(manifiesto, PRESENTES)
        assert a.documentos == {"d-1", "d-2"} and a.retirar == {} and a.ignorados == ()
        assert a.documentos_en_alcance() == {"d-1", "d-2"}


def test_la_lista_retirar_suma_documentos_al_alcance_y_nombra_lo_demas() -> None:
    a = leer_alcance(
        '{"retirar": {"documentos": ["d-9"], "encuestas": ["enc_viejo"], "propuestas": ["prop-1"],'
        ' "trayectoria": [" t-1 "]}}',
        PRESENTES,
    )
    assert a.documentos_en_alcance() == {"d-1", "d-2", "d-9"}
    assert a.retirados("encuestas") == {"enc_viejo"}
    assert a.retirados("propuestas") == {"prop-1"}
    assert a.retirados("trayectoria") == {"t-1"}  # sin espacios


def test_lo_que_se_pide_retirar_y_viene_en_el_paquete_no_se_retira_y_queda_como_aviso() -> None:
    a = leer_alcance('{"retirar": {"documentos": ["d-1", "d-9"], "encuestas": ["enc_1"]}}', PRESENTES)
    assert a.retirados("documentos") == {"d-9"} and a.retirados("encuestas") == frozenset()
    assert a.ignorados == (("documentos", "d-1"), ("encuestas", "enc_1"))


@pytest.mark.parametrize(
    "manifiesto",
    [
        '{"retirar": ["d-1"]}',
        '{"retirar": {"afirmaciones": ["x"]}}',
        '{"retirar": {"documentos": "d-1"}}',
        '{"retirar": {"documentos": [1]}}',
        '{"retirar": {"documentos": [""]}}',
        "{no es json",
    ],
)
def test_una_forma_que_no_se_entiende_detiene_el_archivo(manifiesto: str) -> None:
    with pytest.raises(AlcanceInvalido):
        leer_alcance(manifiesto, PRESENTES)


def test_el_alcance_vacio_no_retira_nada() -> None:
    a = AlcancePaquete()
    assert a.documentos_en_alcance() == frozenset() and a.retirados("documentos") == frozenset()
