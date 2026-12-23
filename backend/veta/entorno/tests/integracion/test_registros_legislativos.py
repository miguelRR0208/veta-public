# ruff: noqa: F811  (el fixture `entorno` se importa de test_recoleccion_prensa)
"""Registros legislativos (IC-11) contra PostGIS: inventario del SITL, texto de la Gaceta y panel.

El sitio se sustituye por un cliente falso que sirve las páginas sintéticas de `prototipo_sitl.json`; nada
sale a la red. Las cuentas esperadas salen de la referencia del prototipo.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from veta.entorno.adaptadores.orm.discurso import DiscursoCambio, DocumentoTexto, Trayectoria
from veta.entorno.adaptadores.orm.recoleccion import DocumentoCrudo, LoteDocumento
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioPrensaOrm
from veta.entorno.adaptadores.orm.repositorio_registros import RepositorioRegistrosOrm
from veta.entorno.adaptadores.tareas import registros as tareas
from veta.entorno.aplicacion import recolectar, registros_oficiales
from veta.entorno.dominio import sitl
from veta.entorno.tests.integracion.test_recoleccion_prensa import entorno  # noqa: F401
from veta.ingesta.aplicacion import red

pytestmark = pytest.mark.django_db(transaction=True)

REF: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parent.parent / "datos" / "prototipo_sitl.json").read_text(encoding="utf-8")
)
H = REF["html"]
HOY = date(2026, 11, 9)
REG = sitl.RegistroLegislativo(
    "candidato_a", "LXII", REF["base_url"], "lxii", REF["dipt"], "arriaga", "eduardo arriaga", True
)
GACETA = "https://gaceta.diputados.gob.mx/Black/Gaceta/Anteriores/62/2013/mar/20130312-II.html"


@dataclass
class _Respuesta:
    url: str
    codigo: int
    cuerpo: bytes | None

    def encabezado(self, nombre: str) -> str | None:
        return None


class SitioFalso:
    def __init__(self, paginas: Mapping[str, str]) -> None:
        self.paginas = dict(paginas)
        self.pedidas: list[str] = []
        self.notas: list[str] = []

    def exigir_permiso(self, url: str) -> None:
        return None

    def obtener(self, url: str, *, encabezados: Mapping[str, str] | None = None) -> _Respuesta:
        self.pedidas.append(url)
        if url in self.paginas:
            return _Respuesta(url, 200, self.paginas[url].encode())
        return _Respuesta(url, 404, b"")

    def enviar(self, url: str, datos: bytes, *, encabezados: Mapping[str, str] | None = None) -> _Respuesta:
        raise AssertionError("El SITL no usa POST")

    def permitido_por_robots(self, url: str) -> bool:
        return True


def _sitio() -> SitioFalso:
    ini = H["pagina_ini"].replace("http://gaceta", "https://gaceta")  # el SITL real enlaza por HTTPS
    indice_pa = f'<a href="proposiciones_por_pernplxii.php?iddipt={REG.dipt}&pert=2">2</a>'
    indice_vo = f'<a href="votaciones_por_pernplxii.php?iddipt={REG.dipt}&pert=5">5</a>'
    return SitioFalso(
        {
            REG.indice("iniciativas"): H["indice_ini"],
            REG.periodo("iniciativas", "1"): ini,
            REG.periodo("iniciativas", "3"): "<table></table>",
            REG.indice("proposiciones"): indice_pa,
            REG.periodo("proposiciones", "2"): H["pagina_pa"],
            REG.indice("votaciones"): indice_vo,
            REG.periodo("votaciones", "5"): H["pagina_votos"],
            GACETA: H["gaceta"],
        }
    )


def _inventariar(sitio: SitioFalso) -> registros_oficiales.ResultadoSitl:
    return registros_oficiales.inventariar(
        REG, sitio, RepositorioRegistrosOrm(), obtenido_por="prueba", usuario_id=None, hoy=HOY
    )


def _gaceta(e: dict[str, Any], sitio: SitioFalso, registro_id: str) -> registros_oficiales.ResultadoGaceta:
    config = e["config"]
    return registros_oficiales.traer_gaceta(
        registro_id,
        {REG.actor: REG},
        sitio,
        RepositorioRegistrosOrm(),
        RepositorioPrensaOrm(),
        config,
        extraer_sin_ancla=lambda pagina: "",
        armar_lotes=recolectar.armar_lotes_con(RepositorioCapturaOrm(), config.parametros, HOY, None),
        obtenido_por="prueba",
        usuario_id=None,
    )


def test_inventario_crea_la_trayectoria_y_no_repite(entorno: dict[str, Any]) -> None:
    esperadas = len(REF["iniciativas"]) + len(REF["puntos"]) + len(REF["votos"])
    r = _inventariar(_sitio())
    assert not r.errores and r.version_id
    assert (r.asuntos, r.votaciones) == (len(REF["iniciativas"]) + len(REF["puntos"]), len(REF["votos"]))
    assert r.conteo.nuevas == esperadas == Trayectoria.objects.count()
    assert Trayectoria.objects.filter(tipo_id="votacion", sentido_voto_id="a_favor").count() == sum(
        v["sentido"] == "A favor" for v in REF["votos"]
    )
    otra = _inventariar(_sitio())
    assert (otra.conteo.nuevas, otra.conteo.sin_cambio) == (0, esperadas)
    assert otra.version_id != r.version_id


def test_un_inventario_a_medias_no_escribe(entorno: dict[str, Any]) -> None:
    sitio = _sitio()
    del sitio.paginas[REG.periodo("votaciones", "5")]
    r = _inventariar(sitio)
    assert r.errores and r.version_id is None and Trayectoria.objects.count() == 0


def test_lo_que_trajo_otro_conjunto_no_se_toca(entorno: dict[str, Any]) -> None:
    r = _inventariar(_sitio())
    otro = red.registrar_corrida(
        "F-40", "Recolección de discurso", "x.json", b"{}", obtenido_por="prueba", ficha={}
    )
    primera = Trayectoria.objects.order_by("registro_id").first()
    assert primera is not None
    Trayectoria.objects.filter(pk=primera.pk).update(primera_version_id=otro, descripcion="otra")
    segunda = _inventariar(_sitio())
    assert segunda.conteo.del_paquete == 1
    assert Trayectoria.objects.get(pk=primera.pk).descripcion == "otra"
    assert r.conteo.nuevas == segunda.conteo.sin_cambio + 1


def test_texto_de_la_gaceta_entra_al_lote_y_lee_la_autoria(entorno: dict[str, Any]) -> None:
    _inventariar(_sitio())
    pieza = Trayectoria.objects.get(fuente_oficial_url__startswith=GACETA)
    assert pieza.autoria_id is None
    sitio = _sitio()
    r = _gaceta(entorno, sitio, pieza.registro_id)
    assert r.estado == "ok", r.mensaje
    assert r.autoria == sitl.AUTORIA_CONTRATO[REF["autorias"]["a_cargo"]]
    pieza.refresh_from_db()
    assert pieza.autoria_id == r.autoria and "por verificar" not in pieza.notas
    assert DiscursoCambio.objects.filter(tabla="trayectoria", clave=pieza.registro_id).exists()
    crudo = DocumentoCrudo.objects.get(doc_id=pieza.registro_id)
    assert (crudo.mecanismo_id, crudo.origen_texto_id) == ("gaceta", "automatico")
    texto = DocumentoTexto.objects.get(documento_crudo=crudo)
    assert LoteDocumento.objects.filter(documento_texto=texto, lote__tipo_id="trayectoria").exists()
    assert r.lotes
    assert _gaceta(entorno, sitio, pieza.registro_id).estado == "ya_existe"


def test_gaceta_sin_texto_suficiente_pdf_o_votacion(entorno: dict[str, Any]) -> None:
    _inventariar(_sitio())
    pieza = Trayectoria.objects.get(fuente_oficial_url__startswith=GACETA)
    sitio = _sitio()
    sitio.paginas[GACETA] = "<a name='Iniciativa5'></a><p>corto</p>"
    assert _gaceta(entorno, sitio, pieza.registro_id).estado == "no_encontrado"
    Trayectoria.objects.filter(pk=pieza.pk).update(fuente_oficial_url=GACETA.replace(".html", ".pdf"))
    assert _gaceta(entorno, sitio, pieza.registro_id).estado == "pdf_manual"
    voto = Trayectoria.objects.filter(tipo_id="votacion").first()
    assert voto is not None and _gaceta(entorno, sitio, voto.registro_id).estado == "sin_texto"
    assert not DocumentoCrudo.objects.filter(mecanismo_id="gaceta").exists()


def test_panel_de_trayectoria(
    entorno: dict[str, Any], cliente_verificado: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    sitio = _sitio()
    monkeypatch.setattr(tareas, "_cliente", lambda espera: sitio)
    monkeypatch.setattr(tareas.semillas, "registros_legislativos", lambda: {REG.clave: REG})
    client = cliente_verificado
    lista = reverse("admin:entorno_trayectoria_changelist")
    pagina = reverse("admin:entorno_trayectoria_inventariar")
    assert client.get(pagina).status_code == 200
    assert client.post(pagina, {"registro": REG.clave}).status_code == 302  # en pruebas corre en el proceso
    assert Trayectoria.objects.count() > 0
    assert client.get(lista).status_code == 200
    pieza = Trayectoria.objects.get(fuente_oficial_url__startswith=GACETA)
    respuesta = client.post(lista, {"action": "traer_gaceta", "_selected_action": [pieza.pk]})
    assert respuesta.status_code == 302
    assert DocumentoCrudo.objects.filter(doc_id=pieza.registro_id).exists()
