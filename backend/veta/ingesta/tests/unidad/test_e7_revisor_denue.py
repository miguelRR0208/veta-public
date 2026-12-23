"""Unidad: el revisor del DENUE por API, método Cuantificar (E7, Sesión 3, Q6, R4).

Usa la respuesta de ejemplo de la documentación oficial del INEGI (método `Cuantificar`,
conteos por área y actividad), servida por un cliente falso: ninguna llamada sale a la red.
El token nunca queda en lo que se guarda. Cuantificar no trae fecha de publicación: la
fecha de corte de la versión es la fecha de la revisión, y sin referencia comparable el
revisor siempre descarga (bronce descarta lo repetido por su huella, como dice la
planificación de E6).
"""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from veta.ingesta.adaptadores.red.cliente import ClienteHttp, Respuesta
from veta.ingesta.adaptadores.red.revisores import RevisorApi, _revisar_denue, borrar_temporal
from veta.ingesta.dominio.planificacion import Huella
from veta.ingesta.puertos.revision import ConfigConjunto, ErrorRevision

GRABADAS = Path(__file__).resolve().parents[2] / "tests" / "grabadas"
SECRETO = "TOKEN-DE-EJEMPLO"
# Las áreas del ejemplo grabado (Aguascalientes, de la página oficial del INEGI). La
# configuración real de Zacatecas (las 58 claves 32001-32058) se verifica en el test de
# semillas; aquí lo que se prueba es el revisor, no el catálogo.
AREAS = ["01001", "01005"]


class ClienteFalso(ClienteHttp):
    """Sirve la respuesta grabada en la única llamada a Cuantificar."""

    def __init__(self, respuesta: list[dict]) -> None:
        super().__init__(agente="VETA-pruebas")
        self.respuesta = respuesta
        self.urls: list[str] = []

    def obtener(
        self,
        url: str,
        *,
        encabezados: Mapping[str, str] | None = None,
        destino: Path | None = None,
    ) -> Respuesta:
        self.urls.append(url)
        return Respuesta(url=url, codigo=200, cuerpo=json.dumps(self.respuesta).encode())

    def ocultar(self, texto: str) -> str:
        return texto.replace(SECRETO, "[token]")


# El ejemplo oficial del INEGI pide las actividades 111 y 112: una fila por actividad y área. La
# configuración real de Zacatecas usa «0» (todas), y con «0» se espera una fila por área.
ACTIVIDADES_DEL_EJEMPLO = "111,112"


def _conjunto(
    ultima_huella: Huella | None = None, actividad: str = ACTIVIDADES_DEL_EJEMPLO
) -> ConfigConjunto:
    return ConfigConjunto(
        id=13,
        fuente="F-01",
        nombre="Directorio Estadístico Nacional de Unidades Económicas (DENUE), Zacatecas",
        mecanismo="M-02",
        ritmo="semestral",
        permitido=True,
        revision_activa=True,
        punto_acceso="https://www.inegi.org.mx/app/api/denue/v1/consulta/",
        estado_fuente="activa",
        configuracion={"api": "denue", "areas": AREAS, "actividad": actividad, "estrato": "0"},
        secreto_token="VETA_TOKEN_DENUE",
        ultima_huella=ultima_huella,
    )


def _ejemplo() -> list[dict]:
    return json.loads((GRABADAS / "m02_denue_cuantificar.json").read_text(encoding="utf-8"))


def test_revisa_cuantificar_y_guarda_el_sobre() -> None:
    cliente = ClienteFalso(_ejemplo())
    resultado = _revisar_denue(cliente, _conjunto(), SECRETO)
    assert resultado.archivo is not None
    assert resultado.criterio == "sin_referencia"  # Cuantificar no trae fecha con qué comparar
    assert resultado.huella.ultimo_dato is None
    assert resultado.archivo.fecha_corte == date.today()  # la fecha de corte es el día de la revisión
    try:
        sobre = json.loads(resultado.archivo.ruta.read_text(encoding="utf-8"))
        assert sobre["formato"] == "veta-api-1"
        assert sobre["api"] == "denue"
        assert sobre["consultas"][0]["respuesta"] == _ejemplo()
        url = sobre["consultas"][0]["url"]
        assert SECRETO not in url and "[token]" in url
        assert url.endswith("/Cuantificar/111,112/01001,01005/0/[token]")
    finally:
        borrar_temporal(resultado.archivo.ruta)
    assert len(cliente.urls) == 1  # una sola llamada: ya no se pagina por establecimientos
    assert "Nombre" not in json.dumps(_ejemplo())  # la respuesta no trae datos personales


def test_sin_referencia_siempre_descarga_y_bronce_descarta_lo_repetido() -> None:
    cliente = ClienteFalso(_ejemplo())
    resultado = _revisar_denue(cliente, _conjunto(Huella()), SECRETO)
    assert resultado.archivo is not None  # sin fecha no hay "sin cambio": se descarga y bronce deduplica


def test_el_revisor_api_enruta_el_denue() -> None:
    cliente = ClienteFalso(_ejemplo())
    resultado = RevisorApi()._revisar(cliente, _conjunto(), SECRETO)
    assert resultado.archivo is not None
    borrar_temporal(resultado.archivo.ruta)


def _jerarquia() -> list[dict]:
    # La forma real con la actividad «0»: sector, subsector y rama de cada área, que suman lo mismo.
    filas: list[dict] = []
    for area, total in (("01001", "4"), ("01005", "1")):
        for ae in ("11", "112", "1121"):
            filas.append({"AE": ae, "AG": area, "Total": total})
    return filas


def test_con_la_actividad_cero_acepta_la_jerarquia_completa() -> None:
    cliente = ClienteFalso(_jerarquia())
    resultado = _revisar_denue(cliente, _conjunto(actividad="0"), SECRETO)
    assert resultado.archivo is not None
    try:
        sobre = json.loads(resultado.archivo.ruta.read_text(encoding="utf-8"))
        assert sobre["consultas"][0]["respuesta"] == _jerarquia()  # se guarda tal como llegó
        assert SECRETO not in sobre["consultas"][0]["url"]
    finally:
        borrar_temporal(resultado.archivo.ruta)


def test_con_la_actividad_cero_sin_nivel_de_sector_detiene_la_revision() -> None:
    # El ejemplo oficial (actividades 111 y 112) no trae sector: con «0» no se puede contar sin duplicar.
    cliente = ClienteFalso(_ejemplo())
    try:
        _revisar_denue(cliente, _conjunto(actividad="0"), SECRETO)
    except ErrorRevision as error:
        assert "sector" in str(error)
        assert SECRETO not in str(error)
    else:
        raise AssertionError("debía detenerse")


def test_con_la_actividad_cero_niveles_que_no_cuadran_detienen_la_revision() -> None:
    descuadrada = [*_jerarquia(), {"AE": "113", "AG": "01001", "Total": "9"}]
    try:
        _revisar_denue(ClienteFalso(descuadrada), _conjunto(actividad="0"), SECRETO)
    except ErrorRevision as error:
        assert "no cuadran" in str(error)
    else:
        raise AssertionError("debía detenerse")


def test_respuesta_que_no_es_conteo_se_detiene() -> None:
    cliente = ClienteFalso([{"Nombre": "TIENDA DE EJEMPLO", "Telefono": "4920000000"}])
    try:
        _revisar_denue(cliente, _conjunto(), SECRETO)
    except ErrorRevision as error:
        assert "AE" in str(error) or "AG" in str(error) or "Total" in str(error)
    else:
        raise AssertionError("el revisor aceptó una respuesta que no es de Cuantificar")
