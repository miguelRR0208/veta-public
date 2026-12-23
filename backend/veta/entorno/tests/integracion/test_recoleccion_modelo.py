"""Tablas de la recolección (E10) contra PostGIS: siembra, restricciones y convivencia con el paquete.

Las semillas de estas pruebas son sintéticas (actores y medios inventados); la siembra real usa
`catalogos/discurso/`, copiada de `recoleccion/config/`.
"""

import csv
import io
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import IntegrityError, transaction

from veta.entorno.adaptadores.orm.discurso import Documento, DocumentoTexto, Medio, TemaDiscurso
from veta.entorno.adaptadores.orm.recoleccion import (
    BusquedaDiscurso,
    DemandaCiudadana,
    DocumentoCrudo,
    LecturaManual,
    LoteCaptura,
    LoteDocumento,
    VideoCola,
)
from veta.entorno.dominio import semillas as reglas_semillas

# Los ayudantes del paquete sintético son los de E2.
from veta.entorno.tests.integracion.test_importacion_discurso import (
    _con_manifiesto,
    _doc,
    _importar,
    _version,
    importar_ok,
)
from veta.plataforma.aplicacion import catalogo_actores

Conjunto = apps.get_model("ingesta", "Conjunto")
Actor = apps.get_model("plataforma", "Actor")

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    """El conjunto del paquete de discurso (F-40), como en las pruebas de E2."""
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _escribir(carpeta: Path, nombre: str, filas: list[dict[str, str]]) -> None:
    salida = io.StringIO()
    w = csv.DictWriter(salida, fieldnames=list(filas[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    (carpeta / nombre).write_text(salida.getvalue(), encoding="utf-8")


@pytest.fixture
def semillas(tmp_path: Path) -> Path:
    _escribir(
        tmp_path,
        "actores.csv",
        [
            {
                "actor": "aspirante_x",
                "nombre": "Aspirante X",
                "rol": "aspirante",
                "partido": "P",
                "patrones": "aspirante x|\\bequis\\b",
                "tipo": "contendiente",
            },
            {
                "actor": "rival_y",
                "nombre": "Rival Y",
                "rol": "rival",
                "partido": "Q",
                "patrones": "rival y",
                "tipo": "contendiente",
            },
            {
                "actor": "retirado_z",
                "nombre": "Retirado Z",
                "rol": "inactivo",
                "partido": "R",
                "patrones": "retirado z",
                "tipo": "contendiente",
            },
        ],
    )
    _escribir(
        tmp_path,
        "medios.csv",
        [
            {
                "medio": "Medio Propio",
                "dominio": "propio.mx",
                "medio_propio": "si",
                "metodo": "wp_api",
                "notas": "",
            },
            {
                "medio": "Diario Uno",
                "dominio": "uno.mx",
                "medio_propio": "no",
                "metodo": "wp_api",
                "notas": "",
            },
            {
                "medio": "Diario Cerrado",
                "dominio": "cerrado.mx",
                "medio_propio": "no",
                "metodo": "bloqueado",
                "notas": "",
            },
        ],
    )
    _escribir(
        tmp_path,
        "busquedas.csv",
        [
            {"actor": "aspirante_x", "consulta": '"Aspirante X"'},
            {"actor": "rival_y", "consulta": '"Rival Y" Zacatecas'},
            {"actor": "retirado_z", "consulta": '"Retirado Z"'},
            {"actor": "fuera_del_catalogo", "consulta": '"Nadie"'},
        ],
    )
    _escribir(tmp_path, "terminos_wp.csv", [{"actor": "aspirante_x", "termino": "Aspirante X"}])
    _escribir(
        tmp_path, "temas.csv", [{"clave": "empleo", "descripcion": "Empleo", "ambito": "Empleo", "nota": ""}]
    )
    return tmp_path


def _sembrar(carpeta: Path) -> str:
    salida = io.StringIO()
    call_command("sembrar_recoleccion", carpeta=str(carpeta), stdout=salida)
    return salida.getvalue()


# ---- siembra


def test_la_siembra_crea_lo_que_falta_y_no_repite(catalogos: None, semillas: Path) -> None:
    _sembrar(semillas)
    medios = reglas_semillas.medios(list(csv.DictReader((semillas / "medios.csv").open(encoding="utf-8"))))
    sitios = [m for m in medios if m.metodo == "wp_api"]
    con_actor = [
        f
        for f in csv.DictReader((semillas / "busquedas.csv").open(encoding="utf-8"))
        if f["actor"] != "fuera_del_catalogo"
    ]
    assert BusquedaDiscurso.objects.filter(mecanismo_id="google_news").count() == len(con_actor)
    assert BusquedaDiscurso.objects.filter(mecanismo_id="wordpress").count() == len(sitios)
    assert Medio.objects.filter(version__isnull=True).count() == len(medios)
    antes = (BusquedaDiscurso.objects.count(), Medio.objects.count(), Actor.objects.count())
    segunda = _sembrar(semillas)
    assert (BusquedaDiscurso.objects.count(), Medio.objects.count(), Actor.objects.count()) == antes
    assert "busquedas_creadas: 0" in segunda and "busquedas_sin_actor: ['fuera_del_catalogo']" in segunda


def test_el_medio_propio_queda_ligado_al_aspirante_y_el_bloqueado_sin_lectura_automatica(
    catalogos: None, semillas: Path
) -> None:
    _sembrar(semillas)
    propio = Medio.objects.get(dominio="propio.mx")
    assert propio.es_propio and propio.propio_de.clave == "aspirante_x"  # type: ignore[union-attr]
    cerrado = Medio.objects.get(dominio="cerrado.mx")
    assert (cerrado.metodo_id, cerrado.lectura_automatica, cerrado.es_propio) == ("google_news", False, False)


def test_los_actores_entran_con_sus_patrones_y_el_retirado_con_busqueda_inactiva(
    catalogos: None, semillas: Path
) -> None:
    _sembrar(semillas)
    assert Actor.objects.get(clave="aspirante_x").patrones_busqueda == ["aspirante x", "\\bequis\\b"]
    assert Actor.objects.get(clave="retirado_z").activo is False
    assert BusquedaDiscurso.objects.get(actor__clave="retirado_z").activa is False


def test_los_patrones_solo_se_completan_si_estan_vacios(catalogos: None, semillas: Path) -> None:
    catalogo_actores.sembrar([catalogo_actores.ActorNuevo("aspirante_x", "Aspirante X", "contendiente")])
    catalogo_actores.sembrar(
        [catalogo_actores.ActorNuevo("rival_y", "Rival Y", "contendiente", ("editado en el panel",))]
    )
    _sembrar(semillas)
    assert Actor.objects.get(clave="aspirante_x").patrones_busqueda == ["aspirante x", "\\bequis\\b"]
    assert Actor.objects.get(clave="rival_y").patrones_busqueda == ["editado en el panel"]
    assert catalogo_actores.patrones_de_busqueda()["rival_y"] == ("editado en el panel",)


def test_el_tema_de_veta_entra_sin_version(catalogos: None, semillas: Path) -> None:
    _sembrar(semillas)
    t = TemaDiscurso.objects.get(clave="empleo")
    assert (t.ambito, t.version_id, t.primera_version_id) == ("Empleo", None, None)


# ---- restricciones


def _falla(**crear: Any) -> None:
    modelo = crear.pop("modelo")
    with pytest.raises(IntegrityError), transaction.atomic():
        modelo.objects.create(**crear)


def test_las_busquedas_exigen_lo_que_su_tipo_necesita(catalogos: None, semillas: Path) -> None:
    _sembrar(semillas)
    _falla(modelo=BusquedaDiscurso, tipo_id="actor", mecanismo_id="google_news", consulta="sin actor")
    _falla(modelo=BusquedaDiscurso, tipo_id="municipio_tema", mecanismo_id="google_news", consulta="agua")
    actor = Actor.objects.get(clave="aspirante_x")
    _falla(modelo=BusquedaDiscurso, tipo_id="actor", mecanismo_id="wordpress", consulta="x", actor=actor)
    _falla(
        modelo=BusquedaDiscurso,
        tipo_id="actor",
        mecanismo_id="google_news",
        consulta='"Aspirante X"',
        actor=actor,
    )  # repetida
    tema = TemaDiscurso.objects.get(clave="empleo")
    BusquedaDiscurso.objects.create(
        tipo_id="municipio_tema",
        mecanismo_id="google_news",
        consulta="empleo Fresnillo",
        cvegeo="32010",
        tema=tema,
    )


def _crudo(doc_id: str, **extra: Any) -> DocumentoCrudo:
    return DocumentoCrudo.objects.create(doc_id=doc_id, mecanismo_id="google_news", titulo="Titular", **extra)


def test_un_original_va_completo_con_su_huella(catalogos: None) -> None:
    _falla(modelo=DocumentoCrudo, doc_id="p-1", mecanismo_id="google_news", titulo="T", sha256="a" * 64)
    _falla(
        modelo=DocumentoCrudo,
        doc_id="p-2",
        mecanismo_id="google_news",
        titulo="T",
        sha256="no-hex",
        texto_ruta="x",
    )
    c = _crudo("p-3")
    assert (c.estado_texto_id, c.intentos, c.sha256) == ("pendiente", 0, None)


def test_el_texto_de_plata_necesita_un_origen(catalogos: None, conjunto: Any, settings: Any) -> None:
    v = _version(conjunto, settings, {"x.txt": "x"})
    _falla(modelo=DocumentoTexto, version_id=v, palabras=0)
    DocumentoTexto.objects.create(version_id=v, palabras=0, documento_crudo=_crudo("p-4"))


def test_un_documento_se_lee_una_sola_vez_y_el_titular_vuelve_con_texto(
    catalogos: None, conjunto: Any, settings: Any
) -> None:
    v = _version(conjunto, settings, {"x.txt": "x"})
    dt = DocumentoTexto.objects.create(version_id=v, palabras=10, documento_crudo=_crudo("p-5"))
    l1 = LoteCaptura.objects.create(lote_id="prensa-2026-0001", tipo_id="prensa", palabras=10)
    l2 = LoteCaptura.objects.create(lote_id="prensa-2026-0002", tipo_id="prensa", palabras=10)
    LoteDocumento.objects.create(lote=l1, documento_texto=dt, orden=1, palabras=0, solo_titular=True)
    LoteDocumento.objects.create(lote=l2, documento_texto=dt, orden=1, palabras=10)
    _falla(modelo=LoteDocumento, lote=l2, documento_texto=dt, orden=2, palabras=10)
    _falla(modelo=LoteDocumento, lote=l1, documento_texto=dt, orden=3, palabras=5, solo_titular=True)
    _falla(modelo=LoteCaptura, lote_id="prensa_001", tipo_id="prensa", palabras=1)


def test_descartar_exige_motivo(catalogos: None) -> None:
    _falla(modelo=LecturaManual, documento_crudo=_crudo("p-6"), estado_id="descartada")
    # Sesión 3: el motivo es de lista cerrada (D-74); el texto libre solo no basta.
    _falla(modelo=LecturaManual, documento_crudo=_crudo("p-8"), estado_id="descartada", motivo="sin tipo")
    LecturaManual.objects.create(
        documento_crudo=_crudo("p-7"), estado_id="no_recuperable", motivo_tipo_id="muro_de_pago"
    )
    _falla(modelo=VideoCola, video_id="yt-a", url="u", tipo_id="entrevista", estado_id="descartado")
    v = VideoCola.objects.create(video_id="yt-b", url="u", tipo_id="entrevista")
    assert (v.estado_id, v.prioridad_id) == ("pendiente", "media")


def test_la_senal_ciudadana_es_municipal_y_sin_nombres(catalogos: None, conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    doc = Documento.objects.get(doc_id="d-1")
    tema = TemaDiscurso.objects.get(clave="agua")
    _falla(modelo=DemandaCiudadana, documento=doc, tipo_id="queja", tema=tema, cvegeo="32", fecha=doc.fecha)
    s = DemandaCiudadana.objects.create(
        documento=doc, tipo_id="queja", tema=tema, cvegeo="32010", fecha=doc.fecha
    )
    assert (s.formulada_por_id, s.origen_registro_id) == ("no_se_sabe", "persona")
    columnas = {f.name for f in DemandaCiudadana._meta.get_fields()}
    assert not columnas & {"nombre", "persona", "usuario", "perfil"}


# ---- convivencia con el paquete (arreglo del 9 nov 2026)


def _medio_veta(clave: str = "medio_a", **extra: Any) -> Medio:
    return Medio.objects.create(clave=clave, nombre="Medio A", dominio="a.mx", es_propio=True, **extra)


def test_el_paquete_no_cambia_un_medio_dado_de_alta_en_veta(
    catalogos: None, conjunto: Any, settings: Any
) -> None:
    m = _medio_veta()
    _importar(conjunto, settings)
    m.refresh_from_db()
    assert (m.es_propio, m.version_id, m.vigente) == (True, None, True)
    assert Medio.objects.filter(clave="medio_a").count() == 1


def test_el_paquete_no_retira_ni_cambia_lo_que_recolecto_veta(
    catalogos: None, conjunto: Any, settings: Any
) -> None:
    otro = Conjunto.objects.exclude(pk=conjunto.pk).first()
    corrida = _version(otro, settings, {"corrida.json": "{}"})
    medio = _medio_veta(version_id=corrida, primera_version_id=corrida)
    comunes = {
        "tipo_id": "prensa",
        "formato_id": "nota",
        "medio": medio,
        "version_id": corrida,
        "primera_version_id": corrida,
    }
    propio = Documento.objects.create(doc_id="p-veta", fecha="2026-11-01", titulo="De VETA", **comunes)
    choca = Documento.objects.create(doc_id="d-1", fecha="2026-11-01", titulo="Mismo id, de VETA", **comunes)
    texto_veta = DocumentoTexto.objects.create(documento=choca, version_id=corrida, palabras=3)

    _importar(conjunto, settings, documentos=[_doc(1), _doc(2), _doc(3)])
    # Retiro por alcance (4 dic 2026): un documento solo se retira si el manifiesto lo pide.
    segundo = _con_manifiesto(
        '{"retirar": {"documentos": ["d-3"]}}',
        documentos=[_doc(2)],
        afirmaciones=[],
        propuestas=[],
        cifras_citadas=[],
        textos={"d-2": "[titular] Titular dos\n[00:00:10] Hablamos del campo.\n"},
        trayectoria=[],
        encuestas=[],
        encuestas_resultados=[],
    )
    importar_ok(_version(conjunto, settings, segundo))
    propio.refresh_from_db()
    choca.refresh_from_db()
    texto_veta.refresh_from_db()
    assert propio.vigente and choca.vigente
    assert (choca.titulo, choca.version_id) == ("Mismo id, de VETA", corrida)
    assert (texto_veta.version_id, texto_veta.palabras, texto_veta.fragmentos.count()) == (corrida, 3, 0)
    # Lo que trajo el paquete sí se retira cuando el paquete lo pide.
    assert Documento.objects.get(doc_id="d-2").vigente and not Documento.objects.get(doc_id="d-3").vigente
