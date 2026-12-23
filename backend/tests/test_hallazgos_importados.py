"""Transversal (PostGIS real): los hallazgos del paquete entran a una campaña, en borrador y con su evidencia.

Corre la cadena real (`entorno` → `gira`) para dejar los hechos en oro y luego importa los hallazgos a la
campaña elegida con el comando. Datos sintéticos (nada de personas ni medios reales).

Cubre lo que pide E2: conteos de oro contra el archivo, cada hallazgo con evidencia que abre su documento,
idempotencia sin pisar lo que la persona ya tocó, aislamiento entre campañas (RT-05) y el disparador que
rechaza una evidencia inexistente.
"""

import csv
import hashlib
import io
import os
import zipfile
from io import StringIO
from pathlib import Path
from typing import Any

import psycopg
import pytest
from django.apps import apps
from django.core.management import CommandError, call_command
from django.db import IntegrityError, ProgrammingError, transaction
from django.db.utils import InternalError

from veta.compartido.eventos import EventoDominio
from veta.entorno.tests.integracion.test_importacion_discurso import _csv, _miembros, _version
from veta.gira.adaptadores.orm.eventos import Evento
from veta.hallazgos.adaptadores.orm.hallazgo import (
    Hallazgo,
    HallazgoActor,
    HallazgoEvidencia,
    HallazgoMunicipio,
    HallazgoTema,
)
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.tareas.outbox import despachar_outbox
from veta.plataforma.aplicacion import operacion

Conjunto = apps.get_model("ingesta", "Conjunto")
Version = apps.get_model("ingesta", "Version")

pytestmark = pytest.mark.django_db(transaction=True)

COLUMNAS_EVENTO = [
    "evento_id",
    "actor_id",
    "fecha",
    "fecha_es_publicacion",
    "municipio_clave",
    "localidad",
    "tipo",
    "con_quien",
    "doc_id",
    "notas",
]
EVENTO = {
    "evento_id": "ev-0001",
    "actor_id": "actor_a",
    "fecha": "2026-10-14",
    "fecha_es_publicacion": "no",
    "municipio_clave": "32010",
    "localidad": "",
    "tipo": "reunion",
    "con_quien": "",
    "doc_id": "d-1",
    "notas": "",
}
COLUMNAS_HALLAZGO = [
    "hallazgo_id",
    "fecha",
    "oracion",
    "tipo",
    "actores",
    "temas",
    "municipios_clave",
    "evidencia",
    "confianza",
    "caducidad",
    "estado_revision",
    "notas",
]
TODAS_LAS_EVIDENCIAS = "lote_001-001;res_001;ev-0001;enc_a_oct26;cif-001;prop-a-01;t-1"


def _hallazgo(n: int, **cambios: str) -> dict[str, str]:
    return {
        "hallazgo_id": f"h-000{n}",
        "fecha": "2026-10-30",
        "oracion": f"Oración sintética {n}",
        "tipo": "riesgo",
        "actores": "actor_a;actor_b",
        "temas": "agua",
        "municipios_clave": "32010",
        "evidencia": TODAS_LAS_EVIDENCIAS,
        "confianza": "alta",
        "caducidad": "2026-12-15",
        "estado_revision": "borrador",
        "notas": "",
        **cambios,
    }


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Any) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _despachar_todo() -> None:
    for _ in range(6):
        if despachar_outbox().entregados == 0:
            return


def _cargar_paquete(
    conjunto: Any, settings: Any, hallazgos: list[dict[str, str]], obtenido_por: str = "sistema"
) -> int:
    """Deja el paquete (con eventos y hallazgos) en bronce y corre la cadena hasta `gira`."""
    miembros = _miembros()
    miembros["tablas/eventos.csv"] = _csv([EVENTO], COLUMNAS_EVENTO)
    miembros["tablas/hallazgos.csv"] = _csv(hallazgos, COLUMNAS_HALLAZGO)
    v = _version(conjunto, settings, miembros, obtenido_por)
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "fuente.version_cargada", {"version_id": v, "conjunto_id": conjunto.pk}, f"version:{v}"
            )
        )
    _despachar_todo()
    return v


def _importar(campana_id: int, *args: str) -> str:
    salida = StringIO()
    call_command("importar_hallazgos", f"--campana={campana_id}", *args, stdout=salida)
    return salida.getvalue()


def _en_campana(campana_id: int) -> Any:
    return contexto_seguridad(None, [campana_id])


@pytest.fixture
def v(conjunto: Any, settings: Any) -> int:
    return _cargar_paquete(
        conjunto,
        settings,
        [
            _hallazgo(1),
            _hallazgo(2, evidencia="lote_001-002;no-existe-9"),
            _hallazgo(3, evidencia="no-existe-1"),
        ],
    )


# --- lo que entra


def test_los_hallazgos_con_evidencia_entran_en_borrador_con_su_origen_y_su_version(
    v: int, crear_campana: Any
) -> None:
    a = crear_campana("Campaña A")
    resumen = _importar(a.pk)
    assert "Leídos 3, creados 2" in resumen and "detenidos 1" in resumen

    with _en_campana(a.pk):
        hallazgos = {h.hallazgo_id: h for h in Hallazgo.objects.all()}
        assert sorted(hallazgos) == ["h-0001", "h-0002"]
        h = hallazgos["h-0001"]
        assert (h.estado_id, h.origen_id, h.version_id, h.tipo_id, h.confianza_id) == (
            "borrador",
            "importado",
            v,
            "riesgo",
            "alta",
        )
        assert h.revisado_en is None and h.revisado_por is None
        assert HallazgoActor.objects.filter(hallazgo=h).count() == 2
        assert HallazgoTema.objects.filter(hallazgo=h).count() == 1
        assert list(HallazgoMunicipio.objects.filter(hallazgo=h).values_list("cvegeo", flat=True)) == [
            "32010"
        ]


def test_cada_tipo_de_evidencia_se_ubica_en_su_tabla_sin_prefijos_fijados(v: int, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        evidencia = dict(
            HallazgoEvidencia.objects.filter(hallazgo__hallazgo_id="h-0001").values_list(
                "clave", "tipo_evidencia_id"
            )
        )
    assert evidencia == {
        "lote_001-001": "afirmacion",
        "res_001": "encuesta_resultado",
        "ev-0001": "evento",
        "enc_a_oct26": "encuesta",
        "cif-001": "cifra_citada",
        "prop-a-01": "propuesta",
        "t-1": "trayectoria",
    }


def test_la_referencia_de_cada_evidencia_apunta_a_la_fila_que_existe(v: int, crear_campana: Any) -> None:
    from veta.entorno.adaptadores.orm.discurso import Afirmacion

    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        e = HallazgoEvidencia.objects.get(hallazgo__hallazgo_id="h-0001", tipo_evidencia_id="afirmacion")
    assert e.referencia_id == Afirmacion.objects.get(afirmacion_id="lote_001-001").pk
    ev = HallazgoEvidencia  # el evento sale de gira
    with _en_campana(a.pk):
        evento = ev.objects.get(hallazgo__hallazgo_id="h-0001", tipo_evidencia_id="evento")
    assert evento.referencia_id == Evento.objects.get(evento_id="ev-0001").pk


def test_si_solo_parte_de_la_evidencia_existe_el_hallazgo_pasa_con_aviso(v: int, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    salida = _importar(a.pk)
    assert "no-existe-9" in salida and "[avisar]" in salida
    with _en_campana(a.pk):
        assert list(
            HallazgoEvidencia.objects.filter(hallazgo__hallazgo_id="h-0002").values_list("clave", flat=True)
        ) == ["lote_001-002"]


def test_sin_ninguna_evidencia_el_hallazgo_no_entra_y_el_motivo_se_dice(v: int, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    salida = _importar(a.pk)
    assert "[detener]" in salida and "sin evidencia" in salida
    with _en_campana(a.pk):
        assert not Hallazgo.objects.filter(hallazgo_id="h-0003").exists()


# --- repetir no cambia nada y no pisa lo de la persona


def test_repetir_la_importacion_no_duplica_ni_pisa_lo_que_la_persona_cambio(
    v: int, crear_campana: Any
) -> None:
    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        Hallazgo.objects.filter(hallazgo_id="h-0001").update(
            estado_id="revisado", oracion="Corregida por una persona"
        )
        antes = (Hallazgo.objects.count(), HallazgoEvidencia.objects.count())

    segunda = _importar(a.pk)
    assert "creados 0" in segunda and "ya existentes 2" in segunda
    with _en_campana(a.pk):
        assert (Hallazgo.objects.count(), HallazgoEvidencia.objects.count()) == antes
        h = Hallazgo.objects.get(hallazgo_id="h-0001")
        assert (h.estado_id, h.oracion) == ("revisado", "Corregida por una persona")


def test_un_estado_revisado_del_paquete_entra_siempre_como_borrador(
    conjunto: Any, settings: Any, crear_campana: Any
) -> None:
    _cargar_paquete(conjunto, settings, [_hallazgo(1, estado_revision="revisado")])
    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        h = Hallazgo.objects.get()
    assert h.estado_id == "borrador" and "revisado" in h.notas


# --- RT-05


def test_los_hallazgos_de_una_campana_no_se_ven_desde_otra(
    v: int, crear_campana: Any, crear_usuario: Any, conexion_app: psycopg.Connection[Any]
) -> None:
    ua, ub = crear_usuario("operador-a"), crear_usuario("operador-b")
    a = crear_campana("Campaña A", miembros=(ua,))
    b = crear_campana("Campaña B", anio=2030, miembros=(ub,))
    _importar(a.pk)

    def ver(usuario: Any, campana: Any) -> set[int]:
        conexion_app.execute(
            "SELECT set_config('veta.usuario_id', %s, false), set_config('veta.campanas', %s, false)",
            [str(usuario.pk), str(campana.pk)],
        )
        return {f[0] for f in conexion_app.execute("SELECT campana_id FROM campana.hallazgo").fetchall()}

    assert ver(ua, a) == {a.pk}
    assert ver(ub, b) == set()
    with _en_campana(b.pk):
        assert Hallazgo.objects.count() == 0 and HallazgoEvidencia.objects.count() == 0


def test_la_misma_importacion_en_dos_campanas_deja_hallazgos_independientes(
    v: int, crear_campana: Any
) -> None:
    a, b = crear_campana("Campaña A"), crear_campana("Campaña B", anio=2030)
    _importar(a.pk)
    _importar(b.pk)
    with _en_campana(a.pk):
        Hallazgo.objects.update(estado_id="descartado")
    with _en_campana(b.pk):
        assert set(Hallazgo.objects.values_list("estado_id", flat=True)) == {"borrador"}
        assert Hallazgo.objects.count() == 2


# --- el disparador de la evidencia


def test_una_evidencia_que_no_existe_se_rechaza_en_la_base(v: int, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        h = Hallazgo.objects.get(hallazgo_id="h-0001")
        with pytest.raises((IntegrityError, InternalError, ProgrammingError)), transaction.atomic():
            HallazgoEvidencia.objects.create(
                campana_id=a.pk,
                hallazgo=h,
                tipo_evidencia_id="afirmacion",
                referencia_id=9_999_999,
                clave="x",
            )


def test_un_tipo_sin_tabla_de_hechos_todavia_se_rechaza_con_su_motivo(v: int, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    _importar(a.pk)
    with _en_campana(a.pk):
        h = Hallazgo.objects.get(hallazgo_id="h-0001")
        with pytest.raises(Exception, match="todavía no tiene tabla"), transaction.atomic():
            HallazgoEvidencia.objects.create(
                campana_id=a.pk,
                hallazgo=h,
                tipo_evidencia_id="resultado_electoral",
                referencia_id=1,
                clave="x",
            )


# --- el comando


def test_sin_hechos_importados_el_comando_no_hace_nada_y_lo_dice(
    conjunto: Any, settings: Any, crear_campana: Any
) -> None:
    miembros = _miembros()
    miembros["tablas/hallazgos.csv"] = _csv([_hallazgo(1)], COLUMNAS_HALLAZGO)
    version = _version(conjunto, settings, miembros)  # registrada, pero la cadena no ha corrido
    a = crear_campana("Campaña A")
    with pytest.raises(CommandError, match="importados el discurso y los eventos"):
        _importar(a.pk, f"--version-id={version}")
    with _en_campana(a.pk):
        assert Hallazgo.objects.count() == 0


def test_sin_ninguna_version_procesada_el_comando_lo_dice(conjunto: Any, crear_campana: Any) -> None:
    a = crear_campana("Campaña A")
    with pytest.raises(CommandError, match="ninguna versión procesada"):
        _importar(a.pk)


def test_una_campana_que_no_existe_se_dice_sin_dejar_nada(v: int) -> None:
    with pytest.raises(CommandError, match="¿existe"):
        _importar(9_999_999)


def test_un_paquete_sin_tabla_de_hallazgos_detiene_el_comando(
    conjunto: Any, settings: Any, crear_campana: Any
) -> None:
    miembros = _miembros()
    miembros["tablas/eventos.csv"] = _csv([EVENTO], COLUMNAS_EVENTO)
    version = _version(conjunto, settings, miembros)
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "fuente.version_cargada",
                {"version_id": version, "conjunto_id": conjunto.pk},
                f"version:{version}",
            )
        )
    _despachar_todo()
    a = crear_campana("Campaña A")
    with pytest.raises(CommandError, match="detenida"):
        _importar(a.pk)


# --- automático: al llegar un paquete subido por una persona

AvisoOrm = apps.get_model("plataforma", "AvisoOrm")


def _avisos(campana_id: int) -> list[str]:
    with _en_campana(campana_id):
        return list(
            AvisoOrm.objects.filter(campana_id=campana_id, tipo_id="hallazgos_importados").values_list(
                "mensaje", flat=True
            )
        )


def test_al_llegar_el_paquete_los_hallazgos_entran_solos_a_las_campanas_del_usuario_que_lo_pidieron(
    conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any
) -> None:
    yo, otro = crear_usuario("yo"), crear_usuario("otro")
    quiere = crear_campana("Quiere", miembros=(yo,), recibe_hallazgos_del_paquete=True)
    no_quiere = crear_campana("No quiere", anio=2028, miembros=(yo,))
    ajena = crear_campana("Ajena", anio=2029, miembros=(otro,), recibe_hallazgos_del_paquete=True)

    _cargar_paquete(
        conjunto, settings, [_hallazgo(1), _hallazgo(3, evidencia="no-existe-1")], f"usuario:{yo.pk}"
    )

    with _en_campana(quiere.pk):
        assert list(Hallazgo.objects.values_list("hallazgo_id", "estado_id", "origen_id")) == [
            ("h-0001", "borrador", "importado")
        ]
    for campana in (no_quiere, ajena):
        with _en_campana(campana.pk):
            assert Hallazgo.objects.count() == 0
    (aviso,) = _avisos(quiere.pk)
    assert "1 hallazgo" in aviso and "1 no entr" in aviso
    assert _avisos(no_quiere.pk) == [] and _avisos(ajena.pk) == []


def test_entregar_otra_vez_la_cadena_no_duplica_hallazgos_ni_avisos(
    conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any
) -> None:
    yo = crear_usuario("yo")
    campana = crear_campana("Quiere", miembros=(yo,), recibe_hallazgos_del_paquete=True)
    v = _cargar_paquete(conjunto, settings, [_hallazgo(1)], f"usuario:{yo.pk}")
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "gira.eventos_importados", {"version_id": v, "carga_id": 1, "estado": "completa"}, "repetido"
            )
        )
    _despachar_todo()
    with _en_campana(campana.pk):
        assert Hallazgo.objects.count() == 1
    assert len(_avisos(campana.pk)) == 1


def test_un_paquete_de_la_carpeta_de_entrada_no_manda_hallazgos_a_nadie_pero_el_boton_si_puede(
    conjunto: Any, settings: Any, crear_campana: Any, crear_usuario: Any
) -> None:
    yo = crear_usuario("yo")
    campana = crear_campana("Quiere", miembros=(yo,), recibe_hallazgos_del_paquete=True)
    _cargar_paquete(conjunto, settings, [_hallazgo(1)])  # la trajo «sistema»
    with _en_campana(campana.pk):
        assert Hallazgo.objects.count() == 0
    _importar(campana.pk)
    with _en_campana(campana.pk):
        assert Hallazgo.objects.count() == 1


# --- el botón del panel (sin salir de la aplicación)

URL_IMPORTAR = "/admin/hallazgos/hallazgo/importar/"


def _con_campana_activa(cliente: Any, campana_id: int) -> None:
    sesion = cliente.session
    sesion["campana_activa_id"] = campana_id
    sesion.save()


def test_el_boton_del_panel_importa_a_la_campana_activa(
    conjunto: Any, settings: Any, crear_campana: Any, operador: Any, cliente_verificado: Any
) -> None:
    usuario, _ = operador
    campana = crear_campana("Activa", miembros=(usuario,))
    _cargar_paquete(conjunto, settings, [_hallazgo(1), _hallazgo(3, evidencia="no-existe-1")])
    _con_campana_activa(cliente_verificado, campana.pk)

    respuesta = cliente_verificado.post(URL_IMPORTAR, follow=True)

    assert respuesta.status_code == 200
    mensajes = " ".join(str(m) for m in respuesta.context["messages"])
    assert "creados 1" in mensajes and "detenidos 1" in mensajes
    with _en_campana(campana.pk):
        assert list(Hallazgo.objects.values_list("hallazgo_id", flat=True)) == ["h-0001"]

    otra_vez = cliente_verificado.post(URL_IMPORTAR, follow=True)
    assert "creados 0" in " ".join(str(m) for m in otra_vez.context["messages"])


def test_el_boton_pide_una_campana_activa_y_un_paquete_procesado(
    conjunto: Any, settings: Any, crear_campana: Any, operador: Any, cliente_verificado: Any
) -> None:
    usuario, _ = operador
    sin_campana = cliente_verificado.post(URL_IMPORTAR, follow=True)
    assert "campaña activa" in " ".join(str(m) for m in sin_campana.context["messages"])

    campana = crear_campana("Activa", miembros=(usuario,))
    _con_campana_activa(cliente_verificado, campana.pk)
    sin_paquete = cliente_verificado.post(URL_IMPORTAR, follow=True)
    assert "ningún paquete" in " ".join(str(m) for m in sin_paquete.context["messages"])
    with _en_campana(campana.pk):
        assert Hallazgo.objects.count() == 0


def test_el_boton_solo_acepta_post(cliente_verificado: Any) -> None:
    assert cliente_verificado.get(URL_IMPORTAR).status_code == 405


def test_el_boton_exige_segundo_factor(client: Any, catalogos: None) -> None:
    assert client.post(URL_IMPORTAR).status_code == 302  # al inicio de sesión del panel


# --- el paquete real (se omite si no está a la mano)

RUTA_REAL = os.environ.get("VETA_PAQUETE_DISCURSO")


@pytest.mark.skipif(
    not RUTA_REAL or not Path(RUTA_REAL).is_file(), reason="VETA_PAQUETE_DISCURSO no apunta a un paquete"
)
def test_paquete_real_todos_los_hallazgos_entran_y_cada_id_de_evidencia_se_ubica(
    conjunto: Any, settings: Any, crear_campana: Any
) -> None:
    """Criterios de E2 con el paquete real: los conteos salen del archivo, no de cifras escritas a mano."""
    origen = Path(str(RUTA_REAL))
    datos = origen.read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    v = Version.objects.create(
        conjunto=conjunto,
        sha256=sha,
        ruta=destino.name,
        nombre_original=origen.name,
        bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z",
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha={},
    )
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "fuente.version_cargada", {"version_id": v.pk, "conjunto_id": conjunto.pk}, f"version:{v.pk}"
            )
        )
    _despachar_todo()

    with zipfile.ZipFile(origen) as z:
        filas = list(csv.DictReader(io.StringIO(z.read("tablas/hallazgos.csv").decode("utf-8-sig"))))
    ids_citados = {i.strip() for f in filas for i in f["evidencia"].split(";") if i.strip()}

    a = crear_campana("Campaña A")
    salida = _importar(a.pk)
    print(salida)
    assert f"Leídos {len(filas)}, creados {len(filas)}" in salida, salida
    assert "[detener]" not in salida, salida

    with _en_campana(a.pk):
        assert Hallazgo.objects.count() == len(filas)
        assert set(Hallazgo.objects.values_list("estado_id", flat=True)) == {"borrador"}
        sin_evidencia = [
            h.hallazgo_id
            for h in Hallazgo.objects.all()
            if not HallazgoEvidencia.objects.filter(hallazgo=h).exists()
        ]
        assert sin_evidencia == []
        ubicados = set(HallazgoEvidencia.objects.values_list("clave", flat=True))
    assert ubicados == ids_citados, sorted(ids_citados - ubicados)


# --- 9 dic 2026: evidencia de escucha social


def test_un_hallazgo_del_paquete_puede_citar_demanda_y_percepcion(
    conjunto: Any, settings: Any, crear_campana: Any
) -> None:
    from veta.entorno.adaptadores.orm.recoleccion import DemandaCiudadana, Percepcion
    from veta.entorno.tests.integracion.test_importacion_discurso import _percepcion, _senal
    from veta.hallazgos.aplicacion.evidencia import abrir_evidencia

    miembros = _miembros(demanda=[_senal(1)], percepcion=[_percepcion(1)])
    miembros["manifiesto.json"] = '{"contrato": "1.3", "percepcion": {"filas": 1, "sha256": "x"}}'
    miembros["tablas/eventos.csv"] = _csv([EVENTO], COLUMNAS_EVENTO)
    miembros["tablas/hallazgos.csv"] = _csv(
        [_hallazgo(1, evidencia="prensa-2026-0001-d001;prensa-2026-0001-p001")], COLUMNAS_HALLAZGO
    )
    v = _version(conjunto, settings, miembros, "sistema")
    with transaction.atomic():
        operacion.publicar(
            EventoDominio(
                "fuente.version_cargada", {"version_id": v, "conjunto_id": conjunto.pk}, f"version:{v}"
            )
        )
    _despachar_todo()
    a = crear_campana("Campaña A")
    assert "creados 1" in _importar(a.pk)
    senal = DemandaCiudadana.objects.get(clave_paquete="prensa-2026-0001-d001")
    percepcion = Percepcion.objects.get(clave_paquete="prensa-2026-0001-p001")
    with _en_campana(a.pk):
        evidencia = set(
            HallazgoEvidencia.objects.filter(hallazgo__hallazgo_id="h-0001").values_list(
                "tipo_evidencia_id", "referencia_id", "clave"
            )
        )
    assert evidencia == {
        ("demanda_ciudadana", senal.pk, "prensa-2026-0001-d001"),
        ("percepcion", percepcion.pk, "prensa-2026-0001-p001"),
    }
    # El visor las abre por su clave del paquete (o por su llave), sin el texto del fragmento (R5).
    p = abrir_evidencia("percepcion", "prensa-2026-0001-p001")
    assert (p.tipo, p.contexto, p.localizador) == ("percepcion", (), None)
    assert dict(p.datos)["tono"] == "desfavorable" and p.documento is not None
    assert abrir_evidencia("percepcion", str(percepcion.pk)).clave == p.clave
    s = abrir_evidencia("demanda_ciudadana", "prensa-2026-0001-d001")
    assert (s.tipo, s.contexto) == ("demanda_ciudadana", ())
