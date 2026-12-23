"""Reglas de la extracción de un lote por archivo (C-61): el archivo es de ese lote y no se sale de él."""

import json

import pytest

from veta.entorno.dominio import extraccion_lote as r

LOTE = "prensa-2026-0007"
DOCS = ("p-1", "p-2")


def _lectura(lote: str = LOTE, **extra: object) -> r.LecturaManifiesto:
    datos = json.loads(r.manifiesto(lote, DOCS, "2026-12-10T10:00:00"))
    datos.update(extra)
    return r.leer_manifiesto(json.dumps(datos))


def _tablas(**cambios: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    base = {
        "tablas/afirmaciones.csv": [{"afirmacion_id": f"{LOTE}.a001", "lote_id": LOTE, "doc_id": "p-1"}],
        "tablas/cifras_citadas.csv": [{"cifra_id": f"{LOTE}.c001", "afirmacion_id": f"{LOTE}.a001"}],
        "tablas/demanda.csv": [{"senal_id": f"{LOTE}.d001", "doc_id": "p-2"}],
        "tablas/percepcion.csv": [],
    }
    base.update(cambios)
    return base


def test_manifiesto_ida_y_vuelta() -> None:
    assert _lectura() == r.LecturaManifiesto(LOTE, "", frozenset())
    lectura = _lectura(modelo="m" * 300, leidos_sin_registros=["p-2", " "])
    assert len(lectura.modelo) == r.MAX_MODELO and lectura.sin_registros == {"p-2"}
    assert r.prefijo(LOTE) == f"{LOTE}."


@pytest.mark.parametrize(
    "texto",
    [
        None,
        "",
        "no es json",
        '{"origen": "otro", "lote_id": "x"}',
        '{"origen": "veta_lote"}',
        '{"origen": "veta_lote", "lote_id": "x", "retirar": {"documentos": ["p-9"]}}',
        '{"origen": "veta_lote", "lote_id": "x", "leidos_sin_registros": "p-1"}',
    ],
)
def test_manifiesto_ajeno_incompleto_o_que_retira(texto: str | None) -> None:
    with pytest.raises(r.ExtraccionInvalida):
        r.leer_manifiesto(texto)


def test_una_extraccion_correcta_pasa() -> None:
    r.validar(LOTE, _lectura(), _tablas(), DOCS)


def test_junta_todos_los_errores() -> None:
    malas = _tablas(
        **{
            "tablas/afirmaciones.csv": [
                {"afirmacion_id": "prensa-2026-0007-001", "lote_id": "otro", "doc_id": "p-1"},
                {"afirmacion_id": f"{LOTE}.a002", "lote_id": LOTE, "doc_id": "p-9"},
            ],
            "tablas/cifras_citadas.csv": [{"cifra_id": f"{LOTE}.c001", "afirmacion_id": f"{LOTE}.a009"}],
            "tablas/propuestas.csv": [{"propuesta_id": "x"}],
        }
    )
    lectura = _lectura("prensa-2026-0001", leidos_sin_registros=["p-8"])
    with pytest.raises(r.ExtraccionInvalida) as error:
        r.validar(LOTE, lectura, malas, DOCS, {f"{LOTE}.d001"})
    texto = " | ".join(error.value.errores)
    for esperado in (
        "es del lote «prensa-2026-0001»",
        "trae documentos ajenos: p-8",
        "debe empezar con «prensa-2026-0007.»",
        "lote_id debe ser",
        "el documento «p-9» no es del lote",
        "la afirmación «prensa-2026-0007.a009» no está en afirmaciones.csv",
        "propuestas.csv: debe venir vacía",
        "ya existen en otro documento",
    ):
        assert esperado in texto, esperado


def test_la_cifra_toma_el_documento_de_su_afirmacion() -> None:
    afirmacion_ajena = [{"afirmacion_id": f"{LOTE}.a001", "lote_id": LOTE, "doc_id": "p-9"}]
    with pytest.raises(r.ExtraccionInvalida) as error:
        r.validar(LOTE, _lectura(), _tablas(**{"tablas/afirmaciones.csv": afirmacion_ajena}), DOCS)
    assert any("cifras_citadas.csv" in e and "p-9" in e for e in error.value.errores)


def test_solo_se_da_por_leido_lo_declarado() -> None:
    estados = r.estados_de_documentos(("p-1", "p-2", "p-3"), {"p-1"}, {"p-2"})
    assert estados.marcas == {"p-1": "capturado", "p-2": "sin_afirmaciones"}
    assert estados.sin_declarar == ("p-3",)
    assert r.ids_del_archivo(_tablas())["tablas/afirmaciones.csv"] == {f"{LOTE}.a001"}


def test_tapar_los_nombres_por_revisar() -> None:
    texto = "Dijo Ana Luna y luego Pedro Gil."
    assert r.tapar(texto, [(5, 13), (22, 31), (5, 13), (40, 50)]) == f"Dijo {r.TAPADO} y luego {r.TAPADO}."
    assert r.tapar(texto, []) == texto


def test_la_plantilla_trae_todas_las_tablas_del_contrato() -> None:
    from veta.entorno.dominio.paquete import COLUMNAS_OPCIONALES, COLUMNAS_REQUERIDAS

    for miembro, columnas in {**COLUMNAS_REQUERIDAS, **COLUMNAS_OPCIONALES}.items():
        if miembro.startswith("tablas/"):
            assert set(columnas) <= set(r.COLUMNAS_PLANTILLA[miembro]), miembro
