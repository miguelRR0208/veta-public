"""Unidad: validación de la configuración de cada mecanismo (E6, RF-G-11, RT-13, R1)."""

from typing import Any

import pytest

from veta.ingesta.dominio.configuracion import validar_configuracion

UUID = "57fbd692-3e5c-4b1b-8621-694cb3a33035"


def _errores(mecanismo: str, config: dict[str, Any], **extra: Any) -> list[str]:
    return validar_configuracion(mecanismo, config, **extra)


def test_m01_exige_url_https_y_no_bloqueada() -> None:
    assert _errores("M-01", {"url": "https://smn.conagua.gob.mx/a.xlsx"}) == []
    assert _errores("M-01", {})
    assert _errores("M-01", {"url": "http://smn.conagua.gob.mx/a.xlsx"})
    errores = _errores("M-01", {"url": "https://www.ieez.org.mx/a.xlsx"}, bloqueados=["ieez.org.mx"])
    assert any("ieez.org.mx" in e for e in errores)


def test_comunes_con_limites() -> None:
    base = {"url": "https://a.mx/a.csv"}
    assert (
        _errores("M-01", {**base, "espera_entre_peticiones_s": 5, "tiempo_espera_s": 60, "max_mb": 10}) == []
    )
    for llave, valor in (("espera_entre_peticiones_s", 0), ("tiempo_espera_s", True), ("max_mb", "10")):
        assert _errores("M-01", {**base, llave: valor}), llave


def test_banxico_exige_series_y_token() -> None:
    config = {"api": "banxico", "series": ["SE29701", "SE43616"]}
    assert _errores("M-02", config, secreto_token="VETA_TOKEN_BANXICO") == []
    assert any("token" in e for e in _errores("M-02", config))
    assert _errores("M-02", {**config, "series": ["29701"]}, secreto_token="VETA_TOKEN_BANXICO")
    assert _errores("M-02", {**config, "series": ["SE1", "SE1"]}, secreto_token="VETA_TOKEN_BANXICO")
    assert _errores("M-02", {**config, "fecha_inicio": "2025-13-01"}, secreto_token="VETA_TOKEN_BANXICO")


def test_inegi_exige_indicadores_area_fuente_y_token() -> None:
    config = {"api": "inegi", "indicadores": ["1002000001"], "area": "00", "fuente": "BISE"}
    assert _errores("M-02", config, secreto_token="VETA_TOKEN_INEGI") == []
    assert _errores("M-02", {**config, "fuente": "OTRA"}, secreto_token="VETA_TOKEN_INEGI")
    assert _errores("M-02", {**config, "area": "Zac"}, secreto_token="VETA_TOKEN_INEGI")
    assert _errores("M-02", config)


def test_datastore_exige_recurso_y_campos_permitidos() -> None:
    config = {"api": "datastore", "resource_id": UUID, "filtros": {"Clave_Ent": "32"}}
    assert _errores("M-02", config, campos_permitidos=("Clave_Ent", "Total")) == []
    assert any("campos permitidos" in e for e in _errores("M-02", config))
    assert _errores("M-02", {**config, "resource_id": "no-es-uuid"}, campos_permitidos=("A",))
    assert _errores("M-02", {**config, "filtros": {"Clave_Ent": True}}, campos_permitidos=("A",))
    assert _errores("M-02", {**config, "limite": 50_000}, campos_permitidos=("A",))


def test_api_desconocida_y_base_bloqueada() -> None:
    assert _errores("M-02", {"api": "otra"})
    config = {"api": "datastore", "resource_id": UUID, "base": "https://ieez.org.mx/api/"}
    assert _errores("M-02", config, campos_permitidos=("A",), bloqueados=["ieez.org.mx"])


@pytest.mark.parametrize(
    ("patron", "valido"),
    [(r"Inclusion_Financiera_(\d{6})\.xlsx$", True), (r"(a)(b)", False), (r"(", False), ("", False)],
)
def test_m04_exige_pagina_y_patron_con_a_lo_mas_un_grupo(patron: str, valido: bool) -> None:
    config = {"pagina": "https://www.cnbv.gob.mx/p.aspx", "patron_enlace": patron}
    assert (_errores("M-04", config) == []) is valido


def test_m04_eleccion() -> None:
    config = {"pagina": "https://a.mx/p", "patron_enlace": r"\.xlsx$", "elegir": "cualquiera"}
    assert _errores("M-04", config)


def test_mecanismos_sin_revisor_no_se_validan_y_config_no_objeto() -> None:
    assert _errores("M-08", {}) == []
    assert validar_configuracion("M-01", ["no", "objeto"]) != []  # type: ignore[arg-type]


def test_m03_exige_paquete_y_motivo() -> None:
    config = {"paquete": "mapas-de-cobertura", "motivo": "P-17: un clic por archivo"}
    assert _errores("M-03", config) == []
    assert _errores("M-03", {**config, "paquete": UUID}) == []
    assert (
        _errores("M-03", {**config, "recurso": r"\.gpkg$", "url_navegador": "https://www.datos.gob.mx/x"})
        == []
    )
    assert any("paquete" in e for e in _errores("M-03", {"motivo": "x"}))
    assert any("motivo" in e for e in _errores("M-03", {"paquete": "mapas"}))
    assert _errores("M-03", {**config, "paquete": "Con Espacios"})
    assert _errores("M-03", {**config, "recurso": "("})
    errores = _errores(
        "M-03", {**config, "url_navegador": "https://www.ieez.org.mx/x"}, bloqueados=["ieez.org.mx"]
    )
    assert any("ieez.org.mx" in e for e in errores)


def test_m05_url_fija_o_pagina_con_patron() -> None:
    assert _errores("M-05", {"url": "https://a.mx/doc.pdf"}) == []
    assert _errores("M-05", {"pagina": "https://a.mx/", "patron_enlace": r"\.pdf$"}) == []
    assert _errores("M-05", {})
    assert _errores("M-05", {"pagina": "https://a.mx/"})
    assert _errores("M-05", {"url": "https://a.mx/doc.pdf", "pagina": "https://a.mx/", "patron_enlace": "x"})
