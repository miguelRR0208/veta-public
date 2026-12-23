"""Unidad: configuración del DENUE por API, método Cuantificar (E7, Sesión 3, Q6, R4).

Cuantificar no lleva texto de búsqueda: pide las áreas (claves municipales de 5 dígitos),
las actividades y el estrato, y devuelve solo conteos. La `condicion` de BuscarAreaAct ya
no existe: si aparece, la validación la rechaza (no se guarda una clave que la API ya no
usa). Las áreas son las 58 claves de Zacatecas; una clave de entidad o de localidad se
rechaza aquí, aunque la API del INEGI las admita: VETA cuenta por municipio.
"""

from veta.ingesta.dominio.configuracion import validar_configuracion

AREAS = [f"320{n:02d}" for n in range(1, 59)]


def _base(**cambios: object) -> dict[str, object]:
    configuracion: dict[str, object] = {
        "api": "denue",
        "areas": list(AREAS),
        "actividad": "0",
        "estrato": "0",
    }
    configuracion.update(cambios)
    return configuracion


def _errores(configuracion: dict) -> list[str]:
    return validar_configuracion("M-02", configuracion, secreto_token="VETA_TOKEN_DENUE")


def test_configuracion_valida_de_zacatecas() -> None:
    assert _errores(_base()) == []


def test_sin_areas_o_con_areas_que_no_son_municipios_se_detiene() -> None:
    assert any("reas" in e for e in _errores(_base(areas=[])))
    assert any("reas" in e for e in _errores(_base(areas=["32"])))  # entidad, no municipio
    assert any("reas" in e for e in _errores(_base(areas=["320010001"])))  # localidad
    assert any("reas" in e for e in _errores(_base(areas=["32001", "32001"])))  # repetida
    assert any("reas" in e for e in _errores(_base(areas=["32001", "3200A"])))  # no son dígitos
    assert any("reas" in e for e in _errores(_base(areas="32001")))  # no es una lista


def test_actividad_y_estrato_siguen_las_reglas_de_la_api() -> None:
    assert _errores(_base(actividad="111,112")) == []
    assert any("actividad" in e for e in _errores(_base(actividad="1")))
    assert any("actividad" in e for e in _errores(_base(actividad="1234567")))
    assert any("estrato" in e for e in _errores(_base(estrato="8")))
    assert any("estrato" in e for e in _errores(_base(estrato="")))


def test_condicion_de_buscarareaact_ya_no_existe() -> None:
    errores = _errores(_base(condicion="farmacias"))
    assert any("condicion" in e for e in errores)


def test_sin_nombre_de_token_se_detiene() -> None:
    errores = validar_configuracion("M-02", _base())
    assert any("token" in e for e in errores)


def test_api_que_no_es_denue_no_pasa_por_aqui() -> None:
    # Sin «api»: la configuración se detiene antes de validar ningún método; el DENUE no se valida.
    errores = validar_configuracion("M-02", {k: v for k, v in _base().items() if k != "api"})
    assert not any("reas" in e or "actividad" in e for e in errores)
    assert any("«api»" in e for e in errores)
