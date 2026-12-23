"""Integración (PostGIS real y disco temporal): los eventos del paquete entran a oro, de punta a punta.

Datos sintéticos. La versión de bronce se crea directamente (un módulo no importa los adaptadores de
otro) y se corre el suscriptor real de `gira`, que escucha `discurso.documentos_importados`.
"""

import csv
import hashlib
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command

from veta.compartido.eventos import EventoDominio
from veta.gira.adaptadores.orm.eventos import Evento, EventoActor, EventoCambio
from veta.gira.adaptadores.tareas.importacion import al_importar_documentos, importar
from veta.gira.aplicacion.importar_eventos import ResultadoImportacion
from veta.plataforma.aplicacion import catalogo_actores
from veta.plataforma.aplicacion.catalogo_actores import ActorNuevo
from veta.plataforma.aplicacion.eventos import suscriptores

Version = apps.get_model("ingesta", "Version")
Conjunto = apps.get_model("ingesta", "Conjunto")
Cuarentena = apps.get_model("ingesta", "Cuarentena")
Validacion = apps.get_model("ingesta", "Validacion")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")

pytestmark = pytest.mark.django_db(transaction=True)

COLUMNAS = [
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


def _ev(n: int, **cambios: str) -> dict[str, str]:
    base = {
        "evento_id": f"ev-000{n}",
        "actor_id": "actor_a",
        "fecha": f"2026-10-0{n}",
        "fecha_es_publicacion": "no",
        "municipio_clave": "32010",
        "localidad": "",
        "tipo": "reunion",
        "con_quien": "",
        "doc_id": "d-1",
        "notas": "",
    }
    return {**base, **cambios}


def _csv(filas: list[dict[str, str]], columnas: list[str]) -> str:
    salida = io.StringIO()
    w = csv.DictWriter(salida, fieldnames=columnas, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    return salida.getvalue()


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    catalogo_actores.sembrar(
        [
            ActorNuevo("actor_a", "Actor A", "contendiente"),
            ActorNuevo("actor_b", "Actor B", "contendiente"),
            ActorNuevo("partido_x", "Partido X", "partido_coalicion"),
        ]
    )
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _version(
    conjunto: Any,
    settings: Any,
    eventos: list[dict[str, str]],
    extra: str = "",
    docs: tuple[str, ...] = ("d-1", "d-2"),
) -> int:
    miembros = {
        "tablas/eventos.csv": _csv(eventos, COLUMNAS),
        "tablas/documentos.csv": _csv([{"doc_id": d} for d in docs], ["doc_id"]),
        "manifiesto.json": "{" + extra + "}",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    datos = buffer.getvalue()
    sha = hashlib.sha256(datos).hexdigest()
    ruta = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos)
    return int(
        Version.objects.create(
            conjunto=conjunto,
            sha256=sha,
            ruta=ruta.name,
            nombre_original="p.zip",
            bytes=len(datos),
            fecha_obtencion="2026-11-04T00:00:00Z",
            mecanismo_usado_id="M-08",
            obtenido_por="sistema",
            estado_id="recibida",
            ficha={},
        ).pk
    )


def _importar(
    conjunto: Any, settings: Any, eventos: list[dict[str, str]], extra: str = ""
) -> tuple[int, ResultadoImportacion]:
    v = _version(conjunto, settings, eventos, extra)
    return v, importar(v)


def test_el_suscriptor_de_gira_escucha_la_importacion_de_documentos() -> None:
    nombres = [n for n, _ in suscriptores.suscriptores("discurso.documentos_importados")]
    assert "gira.importar_eventos" in nombres


def test_los_eventos_entran_con_su_fecha_municipio_y_documento(conjunto: Any, settings: Any) -> None:
    _, r = _importar(
        conjunto,
        settings,
        [_ev(1, localidad="Plaza de Armas", fecha_es_publicacion="si"), _ev(2, municipio_clave="")],
    )
    assert (r.estado, r.filas_leidas, r.filas_cargadas) == ("completa", 2, 2)
    e = Evento.objects.select_related("actor").get(evento_id="ev-0001")
    assert (
        e.actor.clave,
        str(e.fecha),
        e.fecha_es_publicacion,
        e.cvegeo,
        e.localidad,
        e.tipo_id,
        e.doc_id,
    ) == (
        "actor_a",
        "2026-10-01",
        True,
        "32010",
        "Plaza de Armas",
        "reunion",
        "d-1",
    )
    assert Evento.objects.get(evento_id="ev-0002").cvegeo is None
    assert e.version_id == e.primera_version_id and e.vigente is True


def test_con_quien_solo_guarda_actores_del_catalogo(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings, [_ev(1, con_quien="Actor B; Una Persona Cualquiera; Partido X (partido)")])
    assert sorted(EventoActor.objects.values_list("actor__clave", flat=True)) == ["actor_b", "partido_x"]
    assert "Cualquiera" not in str(list(Validacion.objects.values_list("detalle", flat=True)))
    assert Validacion.objects.filter(accion_id="avisar", detalle__contains="con_quien").count() == 1


def test_la_carga_queda_registrada_y_se_publica_el_evento_que_sigue(conjunto: Any, settings: Any) -> None:
    v, r = _importar(conjunto, settings, [_ev(1)])
    evento = OutboxOrm.objects.get(evento="gira.eventos_importados")
    assert evento.carga == {"version_id": v, "carga_id": r.carga_id, "estado": "completa"}
    assert Version.objects.get(pk=v).estado_id == "procesada"


def test_reimportar_la_misma_version_no_cambia_nada(conjunto: Any, settings: Any) -> None:
    v, primera = _importar(conjunto, settings, [_ev(1)])
    segunda = importar(v)
    assert (segunda.repetida, segunda.carga_id) == (True, primera.carga_id)
    assert (
        Evento.objects.count() == 1
        and OutboxOrm.objects.filter(evento="gira.eventos_importados").count() == 1
    )


def test_un_paquete_nuevo_con_los_mismos_eventos_no_cambia_ninguna_fila(conjunto: Any, settings: Any) -> None:
    v1, _ = _importar(conjunto, settings, [_ev(1)])
    _importar(conjunto, settings, [_ev(1)], extra='"otra": "huella"')
    assert EventoCambio.objects.count() == 0 and Evento.objects.get().version_id == v1


def test_un_evento_corregido_se_actualiza_por_su_id_y_conserva_el_valor_anterior(
    conjunto: Any, settings: Any
) -> None:
    v1, _ = _importar(conjunto, settings, [_ev(1)])
    v2, _ = _importar(
        conjunto, settings, [_ev(1, fecha="2026-10-09", municipio_clave="32056")], extra='"v": 2'
    )
    e = Evento.objects.get()
    assert (str(e.fecha), e.cvegeo, e.version_id, e.primera_version_id) == ("2026-10-09", "32056", v2, v1)
    cambio = EventoCambio.objects.get()
    assert cambio.antes == {"fecha": "2026-10-01", "cvegeo": "32010"} and cambio.despues == {
        "fecha": "2026-10-09",
        "cvegeo": "32056",
    }


def test_lo_que_ya_no_viene_queda_no_vigente_y_si_vuelve_se_reactiva(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings, [_ev(1), _ev(2)])
    _importar(conjunto, settings, [_ev(1)], extra='"v": 2')
    assert Evento.objects.get(evento_id="ev-0002").vigente is False
    _importar(conjunto, settings, [_ev(1), _ev(2)], extra='"v": 3')
    assert Evento.objects.get(evento_id="ev-0002").vigente is True
    assert EventoCambio.objects.filter(clave="ev-0002").count() == 2


def test_un_paquete_sin_el_documento_de_un_evento_no_lo_retira(conjunto: Any, settings: Any) -> None:
    """4 dic 2026: solo se retiran los eventos de los documentos que el paquete trae o retira."""
    _importar(conjunto, settings, [_ev(1), _ev(2, doc_id="d-2")])
    importar(_version(conjunto, settings, [_ev(2, doc_id="d-2")], extra='"v": 2', docs=("d-2",)))
    assert Evento.objects.get(evento_id="ev-0001").vigente is True  # su documento (d-1) no venía
    retira = '"retirar": {"documentos": ["d-1"]}'
    importar(_version(conjunto, settings, [_ev(2, doc_id="d-2")], extra=retira, docs=("d-2",)))
    assert Evento.objects.get(evento_id="ev-0001").vigente is False
    assert Evento.objects.get(evento_id="ev-0002").vigente is True


def test_una_visita_registrada_en_veta_sobrevive_a_un_paquete_que_no_la_trae(
    conjunto: Any, settings: Any
) -> None:
    """E11: el paquete solo sincroniza y retira lo importado; un id suyo que choque se ignora."""
    v1, _ = _importar(conjunto, settings, [_ev(1)])
    primero = Evento.objects.get(evento_id="ev-0001")
    propia = Evento.objects.create(
        evento_id="v-2026-0001",
        actor_id=primero.actor_id,
        fecha="2026-10-05",
        fecha_es_publicacion=False,
        cvegeo="32056",
        tipo_id="reunion",
        doc_id="d-2",
        version_id=v1,
        primera_version_id=v1,
        origen_registro_id="persona",
    )
    _importar(conjunto, settings, [_ev(2), _ev(3, evento_id="v-2026-0001")], extra='"v": 2')
    propia.refresh_from_db()
    assert (propia.vigente, propia.cvegeo, propia.version_id, str(propia.fecha)) == (
        True,
        "32056",
        v1,
        "2026-10-05",
    )
    assert Evento.objects.get(evento_id="ev-0001").vigente is False
    assert not EventoCambio.objects.filter(clave="v-2026-0001").exists()
    assert Evento.objects.filter(origen_registro_id="importado").count() == 2


def test_un_evento_invalido_se_detiene_con_su_motivo_y_los_demas_pasan(conjunto: Any, settings: Any) -> None:
    _, r = _importar(
        conjunto, settings, [_ev(1), _ev(2, tipo="fiesta"), _ev(3, doc_id="d-99"), _ev(4, actor_id="nadie")]
    )
    assert (r.estado, r.filas_detenidas, r.filas_cargadas) == ("parcial", 3, 1)
    assert Evento.objects.count() == 1
    motivos = sorted(Validacion.objects.filter(accion_id="detener").values_list("columna", flat=True))
    assert motivos == ["actor_id", "doc_id", "tipo"]
    assert Cuarentena.objects.count() == 3


def test_lo_detenido_conserva_su_version_anterior(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings, [_ev(1)])
    _importar(conjunto, settings, [_ev(1, tipo="fiesta")], extra='"v": 2')
    e = Evento.objects.get()
    assert e.vigente is True and e.tipo_id == "reunion"


def test_el_suscriptor_real_importa_desde_el_evento_de_la_cadena(conjunto: Any, settings: Any) -> None:
    v = _version(conjunto, settings, [_ev(1)])
    al_importar_documentos(
        EventoDominio(
            "discurso.documentos_importados", {"version_id": v, "carga_id": 1, "estado": "completa"}, "x"
        )
    )
    assert Evento.objects.count() == 1


def test_un_paquete_sin_la_tabla_de_eventos_detiene_la_carga(conjunto: Any, settings: Any) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("tablas/documentos.csv", "doc_id\nd-1\n")
    datos = buffer.getvalue()
    sha = hashlib.sha256(datos).hexdigest()
    ruta = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos)
    v = Version.objects.create(
        conjunto=conjunto,
        sha256=sha,
        ruta=ruta.name,
        nombre_original="p.zip",
        bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z",
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha={},
    )
    r = importar(v.pk)
    assert r.estado == "detenida" and Evento.objects.count() == 0
    assert not OutboxOrm.objects.filter(evento="gira.eventos_importados").exists()


def test_las_visitas_cuentan_los_eventos_donde_el_candidato_acompana(conjunto: Any, settings: Any) -> None:
    """Decisión del 5 nov: una visita es un evento del candidato o uno en el que aparece como acompañante."""
    from datetime import date

    from veta.gira.adaptadores.orm.cobertura import RepositorioCoberturaOrm
    from veta.gira.dominio.cobertura import Periodo

    _importar(
        conjunto,
        settings,
        [
            _ev(1),
            _ev(2, actor_id="actor_b", con_quien="Actor A"),
            _ev(3, con_quien="Actor A; Actor B"),
            _ev(4, actor_id="actor_b"),
            _ev(5, actor_id="actor_b", con_quien="Actor A", municipio_clave="32017"),
        ],
    )
    Actor = apps.get_model("plataforma", "Actor")
    candidato = Actor.objects.get(clave="actor_a").pk
    esperadas: dict[str, int] = {}
    for e in Evento.objects.filter(vigente=True):
        acompana = EventoActor.objects.filter(evento=e, actor_id=candidato).exists()
        if e.cvegeo and (e.actor_id == candidato or acompana):
            esperadas[e.cvegeo] = esperadas.get(e.cvegeo, 0) + 1
    periodo = Periodo(date(2026, 10, 1), date(2026, 10, 9))
    hechos = RepositorioCoberturaOrm().hechos([candidato], "32", periodo)[candidato]
    assert {k: v.visitas for k, v in hechos.por_municipio.items()} == esperadas
    assert esperadas == {"32010": 3, "32017": 1}


def test_las_visitas_de_un_actor_son_las_suyas_y_donde_acompana(conjunto: Any, settings: Any) -> None:
    """E9 (giras de los rivales): mismo criterio de visita que la cobertura, por actor y periodo."""
    from datetime import date

    from veta.gira.adaptadores.orm.lector import LectorGiraOrm
    from veta.gira.adaptadores.orm.lectura import refrescar_lectura
    from veta.gira.aplicacion import lectura

    _importar(
        conjunto,
        settings,
        [
            _ev(1, actor_id="actor_b"),
            _ev(2, con_quien="Actor B", municipio_clave="32017"),
            _ev(3),
            _ev(4, actor_id="actor_b", fecha_es_publicacion="si"),
            _ev(5, actor_id="actor_b", municipio_clave=""),
        ],
    )
    refrescar_lectura()
    Actor = apps.get_model("plataforma", "Actor")
    b = Actor.objects.get(clave="actor_b").pk
    esperadas = {
        e.evento_id: e
        for e in Evento.objects.filter(vigente=True, cvegeo__isnull=False).exclude(cvegeo="")
        if e.actor_id == b or EventoActor.objects.filter(evento=e, actor_id=b).exists()
    }
    assert esperadas
    r = lectura.visitas_del_actor("actor_b", lector=LectorGiraOrm())
    assert {v.evento_id for v in r.visitas} == set(esperadas) and r.total == len(esperadas)
    assert {v.evento_id for v in r.visitas if v.acompana} == {
        k for k, e in esperadas.items() if e.actor_id != b
    }
    assert dict(r.municipios) == {
        c: sum(1 for e in esperadas.values() if e.cvegeo == c) for c in {e.cvegeo for e in esperadas.values()}
    }
    assert r.con_fecha_de_publicacion == sum(e.fecha_es_publicacion for e in esperadas.values())
    corto = lectura.visitas_del_actor("actor_b", date(2026, 10, 2), date(2026, 10, 3), lector=LectorGiraOrm())
    assert {v.evento_id for v in corto.visitas} == {
        k for k, e in esperadas.items() if date(2026, 10, 2) <= e.fecha <= date(2026, 10, 3)
    }
