"""Corrida de prensa contra PostGIS (E10, sesión 3): buscar, leer, cola manual, plata, lotes y versión.

Fuente falsa (nada sale a la red) con textos sintéticos; los valores esperados salen de los datos de prueba.
"""

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command

from veta.entorno.adaptadores import semillas
from veta.entorno.adaptadores.orm.discurso import DocumentoTexto, Medio
from veta.entorno.adaptadores.orm.recoleccion import (
    BusquedaDiscurso,
    DocumentoCrudo,
    LecturaManual,
    LoteDocumento,
)
from veta.entorno.adaptadores.orm.repositorio_captura import RepositorioCapturaOrm
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioPrensaOrm
from veta.entorno.aplicacion import recolectar
from veta.entorno.dominio.prensa import Descarga, PiezaEncontrada
from veta.entorno.dominio.texto import doc_id_prensa

Actor = apps.get_model("plataforma", "Actor")
Version = apps.get_model("ingesta", "Version")

pytestmark = pytest.mark.django_db(transaction=True)

DESDE, HASTA = date(2026, 11, 2), date(2026, 11, 9)
FECHA = datetime(2026, 11, 3, 12, tzinfo=UTC)
PARRAFOS = [
    "Candidato A recorrió el municipio y habló con productores sobre el precio del frijol este año.",
    "Candidato A dijo que el campo necesita crédito oportuno y caminos en buen estado para sacar la cosecha.",
    "Los productores pidieron apoyo para reparar los bordos antes de que comience la temporada de lluvias.",
    "En la reunión se habló del costo del diésel y de la falta de compradores para la cosecha del ciclo.",
    "Al final del recorrido el grupo visitó una bodega de granos que lleva dos años cerrada sin recursos.",
]
HTML = "<article>" + "".join(f"<p>{p}</p>" for p in PARRAFOS) + "</article>"


def _gn(titulo: str, medio: str, articulo: str) -> PiezaEncontrada:
    return PiezaEncontrada(
        "google_news",
        titulo,
        medio,
        FECHA,
        enlace_agregador=f"https://news.google.com/rss/articles/{articulo}",
    )


GN = [
    _gn("Candidato A con productores", "Diario Uno", "ok"),
    _gn("Candidato A en la capital", "Diario Cerrado", "cerrado"),
    _gn("Candidato A sin enlace", "Diario Uno", "sin"),
]
# Otra nota (texto distinto: con el mismo texto, la regla de boletines la juntaría con la de Google News).
PARRAFOS_WP = [
    "Candidato A presentó en la radio local su idea de un fondo para pozos y presas en las comunidades.",
    "Explicó que el fondo se pagaría con una parte de lo que recauda el estado por la actividad minera.",
    "Varios oyentes llamaron para preguntar cuándo llegaría el agua entubada a sus colonias y escuelas.",
    "El conductor del programa recordó que el tema ya se había discutido en el congreso local sin acuerdos.",
]
WP = PiezaEncontrada(
    "wordpress",
    "Candidato A habla del campo",
    "Diario Uno",
    datetime(2026, 11, 4, 10),
    url="https://uno.example/wp/1",
    html="<article>" + "".join(f"<p>{p}</p>" for p in PARRAFOS_WP) + "</article>",
)
RESOLUCIONES = {
    GN[0].enlace_agregador: "https://uno.example/nota-ok",
    GN[1].enlace_agregador: "https://cerrado.example/nota",
}


class FuenteFalsa:
    def __init__(self) -> None:
        self.extra = ""
        self.descargas: list[str] = []

    def buscar_google_news(self, consulta: str, desde: date, hasta: date) -> list[PiezaEncontrada]:
        return list(GN)

    def resolver_google_news(self, enlace: str) -> str:
        return RESOLUCIONES.get(enlace, "")

    def buscar_wordpress(
        self, sitio: str, medio: str, termino: str, desde: date, hasta: date
    ) -> list[PiezaEncontrada]:
        return [WP]

    def descargar(self, url: str) -> Descarga:
        self.descargas.append(url)
        return Descarga(200, url, HTML.encode(), False)

    def extraer(self, html: bytes | str, url: str) -> str:
        texto = html.decode() if isinstance(html, bytes) else html
        return "\n".join(x.strip() for x in re.split(r"<[^>]+>", texto) if x.strip()) + self.extra


@pytest.fixture
def entorno(catalogos: None, actores_base: dict[str, int], settings: Any, tmp_path: Path) -> dict[str, Any]:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    Actor.objects.filter(clave="candidato_a").update(patrones_busqueda=["candidato a"])
    Medio.objects.create(clave="diario_uno", nombre="Diario Uno", dominio="uno.example", metodo_id="web")
    Medio.objects.create(
        clave="diario_cerrado",
        nombre="Diario Cerrado",
        dominio="cerrado.example",
        metodo_id="web",
        lectura_automatica=False,
    )
    BusquedaDiscurso.objects.create(
        tipo_id="actor",
        mecanismo_id="google_news",
        consulta='"Candidato A"',
        actor_id=actores_base["candidato_a"],
    )
    BusquedaDiscurso.objects.create(
        tipo_id="termino_sitio", mecanismo_id="wordpress", consulta="Candidato A", sitio="uno.example"
    )
    config = recolectar.ConfiguracionRecoleccion(
        parametros=semillas.parametros(),
        limpieza=semillas.limpieza(),
        columnas=semillas.columnas(),
        vocabulario_publico=semillas.vocabulario_publico(),
        reglas_anonimizacion=semillas.reglas_anonimizacion(),
    )
    return {"config": config, "fuente": FuenteFalsa(), "bronce": tmp_path / "bronce"}


def _correr(e: dict[str, Any]) -> recolectar.ResultadoCorrida:
    config = e["config"]
    return recolectar.correr(
        DESDE,
        HASTA,
        repo=RepositorioPrensaOrm(),
        fuente=e["fuente"],
        config=config,
        armar_lotes=recolectar.armar_lotes_con(RepositorioCapturaOrm(), config.parametros, HASTA, None),
        obtenido_por="prueba",
    )


def test_corrida_completa(entorno: dict[str, Any]) -> None:
    assert sum(len(p.split()) for p in PARRAFOS) >= entorno["config"].parametros.min_palabras_texto
    r = _correr(entorno)
    ids = {p.titulo: doc_id_prensa(p.titulo, p.medio) for p in [*GN, WP]}
    tramos = len(recolectar.prensa.tramos(DESDE, HASTA, entorno["config"].parametros.dias_tramo))

    # Versión del conjunto con su manifiesto en bronce.
    version = Version.objects.get(pk=r.version_id)
    assert (version.conjunto.fuente.clave, version.conjunto.nombre) == (
        recolectar.FUENTE,
        recolectar.CONJUNTO,
    )
    manifiesto = json.loads((entorno["bronce"] / version.ruta).read_bytes())
    assert len(manifiesto["piezas"]) == r.encontradas == len(GN) * tramos + 1
    assert r.nuevas == len(ids) == DocumentoCrudo.objects.count()

    estados = dict(DocumentoCrudo.objects.values_list("doc_id", "estado_texto_id"))
    assert estados == {
        ids[GN[0].titulo]: "ok",
        ids[GN[1].titulo]: "bloqueado",
        ids[GN[2].titulo]: "sin_url",
        ids[WP.titulo]: "ok",
    }
    # El medio marcado no se descarga; WordPress trae el cuerpo con la búsqueda.
    assert entorno["fuente"].descargas == [RESOLUCIONES[GN[0].enlace_agregador]]
    ok = DocumentoCrudo.objects.get(doc_id=ids[GN[0].titulo])
    assert ok.robots_permitido is False and ok.sha256 and (entorno["bronce"] / ok.texto_ruta).exists()

    cola = set(LecturaManual.objects.values_list("documento_crudo__doc_id", flat=True))
    assert cola == {ids[GN[1].titulo], ids[GN[2].titulo]} and r.a_lectura_manual == len(cola)

    texto = DocumentoTexto.objects.get(documento_crudo__doc_id=ids[GN[0].titulo])
    assert texto.relevancia["candidato_a"]["nivel"] == "protagonista"
    assert texto.palabras == sum(len(p.split()) for p in PARRAFOS)
    assert texto.fragmentos.count() == len(PARRAFOS) + 1
    assert texto.version_id == r.version_id

    en_lote = set(
        LoteDocumento.objects.filter(solo_titular=False).values_list(
            "documento_texto__documento_crudo__doc_id", flat=True
        )
    )
    assert r.lotes and ids[GN[0].titulo] in en_lote


def test_segunda_corrida_no_duplica_ni_toca_lo_congelado(entorno: dict[str, Any]) -> None:
    _correr(entorno)
    ids = {p.titulo: doc_id_prensa(p.titulo, p.medio) for p in [*GN, WP]}
    antes = list(
        DocumentoTexto.objects.get(documento_crudo__doc_id=ids[GN[0].titulo]).fragmentos.values_list(
            "texto", flat=True
        )
    )
    entorno["fuente"].extra = "\nPárrafo que agregó el medio después de que la nota se leyó en un lote."
    r = _correr(entorno)
    assert r.nuevas == 0 and r.a_lectura_manual == 0
    assert DocumentoCrudo.objects.count() == len(ids) and LecturaManual.objects.count() == 2
    despues = list(
        DocumentoTexto.objects.get(documento_crudo__doc_id=ids[GN[0].titulo]).fragmentos.values_list(
            "texto", flat=True
        )
    )
    assert despues == antes
    assert any(a.startswith(ids[GN[0].titulo]) for a in r.avisos)
    assert r.lotes == []


# ------------------------------------------------------------------- E11: búsquedas de demanda con rotación

PARRAFOS_DEMANDA = [
    "Vecinos de la colonia centro llevan tres semanas sin agua en la red y compran pipas cada fin de semana.",
    "Dijeron que el organismo operador no contesta los reportes y que la presión baja desde la madrugada.",
    "Las escuelas de la zona suspendieron clases un día porque los sanitarios no tenían agua suficiente.",
    "Comerciantes del mercado pidieron un calendario de tandeo para saber cuándo llenar sus tinacos.",
]
DEMANDA = PiezaEncontrada(
    "wordpress",
    "Vecinos sin agua en la colonia centro",
    "Diario Uno",
    datetime(2026, 11, 5, 9),
    url="https://uno.example/wp/agua",
    html="<article>" + "".join(f"<p>{p}</p>" for p in PARRAFOS_DEMANDA) + "</article>",
)


class FuenteDemanda(FuenteFalsa):
    """Las búsquedas de demanda traen una nota que no nombra a ningún actor."""

    def __init__(self) -> None:
        super().__init__()
        self.consultas: list[str] = []

    def buscar_google_news(self, consulta: str, desde: date, hasta: date) -> list[PiezaEncontrada]:
        self.consultas.append(consulta)
        return [] if "Candidato A" in consulta else [DEMANDA]


def test_las_busquedas_de_demanda_rotan_y_su_nota_entra_al_lote(entorno: dict[str, Any]) -> None:
    from veta.entorno.adaptadores.orm.repositorio_recoleccion import RepositorioSemillasOrm
    from veta.entorno.dominio import rotacion
    from veta.entorno.dominio.semillas import SemillaTema, busquedas_demanda

    repo = RepositorioSemillasOrm()
    repo.asegurar_tema(SemillaTema("agua", "Agua", "Agua"))
    municipios = {f"32{n:03d}": f"Municipio {n}" for n in range(1, 13)}
    for s in busquedas_demanda([{"tema": "agua", "consulta": '"{municipio}" agua'}], municipios):
        assert repo.asegurar_busqueda(s, None, True)
    sin_tema = busquedas_demanda([{"tema": "inexistente", "consulta": '"{municipio}" x'}], municipios)[0]
    assert not repo.asegurar_busqueda(sin_tema, None, True)  # el tema no existe: no se crea

    entorno["fuente"] = FuenteDemanda()
    r = _correr(entorno)
    grupos = entorno["config"].parametros.grupos_rotacion_demanda
    claves = sorted(municipios)
    tocan = [c for c in claves if rotacion.toca("municipio_tema", c, claves, HASTA, grupos)]
    tramos = len(recolectar.prensa.tramos(DESDE, HASTA, entorno["config"].parametros.dias_tramo))
    demanda = [q for q in entorno["fuente"].consultas if "Candidato A" not in q]
    assert sorted(set(demanda)) == sorted(f'"{municipios[c]}" agua' for c in tocan)
    assert len(demanda) == len(tocan) * tramos and r.fuera_de_rotacion == len(claves) - len(tocan)

    doc = doc_id_prensa(DEMANDA.titulo, DEMANDA.medio)
    en_lote = set(
        LoteDocumento.objects.filter(solo_titular=False).values_list(
            "documento_texto__documento_crudo__doc_id", flat=True
        )
    )
    assert doc in en_lote  # entra sin nombrar a un actor
