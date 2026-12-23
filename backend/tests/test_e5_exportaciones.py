"""Transversal (PostGIS real y Chromium): exportaciones por la API (E5, sesión 3; RT-08, R7, RT-05, IC-17).

Datos sintéticos de `datos_sinteticos` (tres municipios, dos indicadores) con los hallazgos que produce el
motor; las tareas corren en el mismo proceso (Django-Q en modo síncrono), así que el archivo ya está al
pedir su estado. Necesita la SPA compilada (`pnpm build`). Cubre:

- contrato de `POST /api/exportaciones` (202, encolada), estado, registro y descarga con su huella;
- el PDF del resumen municipal: una carta con la marca, el destinatario y lo revisado; el PNG de 390 px × 3;
- R7: un borrador no sale; sin nada revisado no hay entregable de hallazgos;
- la bitácora `exportacion` y el registro en `operacion.exportacion`;
- RT-05: otra campaña no ve, no consulta ni descarga lo exportado.
"""

import hashlib
import io
import json
import re
import struct
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from django.db import transaction
from django.test import Client
from django.utils import timezone
from pypdf import PdfReader

from veta.entregables.adaptadores.orm.exportacion import Exportacion
from veta.entregables.dominio.entregable import marca
from veta.hallazgos.adaptadores.orm.hallazgo import Hallazgo, HallazgoMunicipio
from veta.hallazgos.adaptadores.orm.repositorio_motor import RepositorioMotorOrm
from veta.hallazgos.aplicacion.motor import DATOS, correr_reglas
from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.adaptadores.web.middleware import CLAVE_SESION_CAMPANA
from veta.territorial.adaptadores.orm.campana import IndicadorNecesidad
from veta.territorial.adaptadores.orm.indicadores import Indicador
from veta.territorial.tests.integracion.datos_sinteticos import INDICADORES, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)


def _en(campana_id: int) -> Any:
    return contexto_seguridad(None, [campana_id])


def _activar(cliente: Client, campana_id: int) -> None:
    sesion = cliente.session
    sesion[CLAVE_SESION_CAMPANA] = campana_id
    sesion.save()


def _pedir(cliente: Client, **datos: Any) -> Any:
    return cliente.post("/api/exportaciones", data=json.dumps(datos), content_type="application/json")


def _pdf(contenido: bytes) -> list[str]:
    return [re.sub(r"\s+", " ", p.extract_text() or "") for p in PdfReader(io.BytesIO(contenido)).pages]


def _descargar(cliente: Client, exportacion: dict[str, Any]) -> bytes:
    respuesta = cliente.get(exportacion["descarga"])
    assert respuesta.status_code == 200, respuesta.content[:200]
    return b"".join(respuesta.streaming_content)  # type: ignore[attr-defined]


@pytest.fixture
def campanas(
    cliente_verificado: Client,
    operador: tuple[Any, Any],
    crear_campana: Callable[..., Any],
    settings: Any,
    tmp_path: Path,
) -> Iterator[tuple[Client, Any, Any, list[Hallazgo]]]:
    settings.VETA_EXPORTACIONES_DIR = tmp_path
    sembrar_lectura()
    a, b = crear_campana("Campaña A"), crear_campana("Campaña B", anio=2030)
    for campana in (a, b):
        with _en(campana.pk):
            Miembro.objects.create(campana=campana, usuario=operador[0], rol_id="operador")
            for clave in INDICADORES:
                IndicadorNecesidad.objects.create(
                    campana=campana, indicador=Indicador.objects.get(clave=clave)
                )
    with _en(a.pk), transaction.atomic():
        correr_reglas(a.pk, repo=RepositorioMotorOrm(), hoy=timezone.localdate(), familias=(DATOS,))
    with _en(a.pk):
        hallazgos = list(Hallazgo.objects.filter(caducado_en__isnull=True).order_by("hallazgo_id"))
    assert len(hallazgos) >= 2, "los datos sintéticos deben dar al menos dos hallazgos"
    _activar(cliente_verificado, a.pk)
    for h in hallazgos[:1]:  # uno revisado; los demás, en borrador
        assert cliente_verificado.post(f"/api/hallazgos/{h.hallazgo_id}/revisar").status_code == 200
    yield cliente_verificado, a, b, hallazgos


def test_resumen_municipal_en_pdf_y_png_con_marca_huella_y_bitacora(
    campanas: tuple[Client, Any, Any, list[Hallazgo]], operador: tuple[Any, Any]
) -> None:
    cliente, a, _, hallazgos = campanas
    revisado = hallazgos[0]
    with _en(a.pk):
        cvegeo = HallazgoMunicipio.objects.filter(hallazgo=revisado).values_list("cvegeo", flat=True).first()
    assert cvegeo is not None

    pedida = _pedir(
        cliente, tipo="resumen_municipal", formato="pdf", destinatario="Equipo de gira", cvegeo=cvegeo
    )
    assert pedida.status_code == 202, pedida.content
    assert (pedida.json()["estado"], pedida.json()["descarga"]) == ("encolada", None)
    exportacion = cliente.get(f"/api/exportaciones/{pedida.json()['id']}").json()
    assert exportacion["estado"] == "lista", exportacion["error"]
    contenido = _descargar(cliente, exportacion)
    assert (hashlib.sha256(contenido).hexdigest(), len(contenido)) == (
        exportacion["sha256"],
        exportacion["bytes"],
    )

    paginas = _pdf(contenido)
    assert len(paginas) == 1
    texto = paginas[0]
    assert marca("Campaña A", timezone.localdate()) in texto
    assert "Para: Equipo de gira" in texto
    assert exportacion["fuentes"] and all(f.split(" · ")[0] in texto for f in exportacion["fuentes"])
    assert re.sub(r"\s+", " ", revisado.oracion)[:40] in texto

    with _en(a.pk):
        fila = Exportacion.objects.get(pk=exportacion["id"])
        entradas = list(BitacoraOrm.objects.filter(accion_id="exportacion", objeto_id=fila.pk))
    assert (fila.creado_por, fila.destinatario, fila.parametros) == (
        operador[0].pk,
        "Equipo de gira",
        {"cvegeo": cvegeo},
    )
    assert [e.detalle for e in entradas] == [
        {"tipo": "resumen_municipal", "formato": "pdf", "sha256": fila.sha256}
    ]

    png = _pedir(cliente, tipo="resumen_municipal", formato="png", destinatario="Candidato", cvegeo=cvegeo)
    imagen = _descargar(cliente, cliente.get(f"/api/exportaciones/{png.json()['id']}").json())
    assert imagen[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">I", imagen[16:20])[0] == 390 * 3

    registro = cliente.get("/api/exportaciones").json()
    assert [(r["id"], r["tipo"], r["formato"]) for r in registro] == [
        (png.json()["id"], "resumen_municipal", "png"),
        (exportacion["id"], "resumen_municipal", "pdf"),
    ]


def test_solo_salen_hallazgos_revisados_y_vigentes(campanas: tuple[Client, Any, Any, list[Hallazgo]]) -> None:
    cliente, a, _, hallazgos = campanas
    revisados, borrador = hallazgos[:1], hallazgos[1]
    con_borrador = _pedir(
        cliente,
        tipo="hallazgos",
        formato="pdf",
        destinatario="Equipo",
        hallazgos=[revisados[0].hallazgo_id, borrador.hallazgo_id],
    )
    assert con_borrador.status_code == 422 and borrador.hallazgo_id in con_borrador.json()["detail"]
    with _en(a.pk):
        assert not Exportacion.objects.exists()  # lo inválido no se registra

    todos = _pedir(cliente, tipo="hallazgos", formato="pdf", destinatario="Equipo")
    texto = " ".join(
        _pdf(_descargar(cliente, cliente.get(f"/api/exportaciones/{todos.json()['id']}").json()))
    )
    for h in revisados:
        assert re.sub(r"\s+", " ", h.oracion)[:40] in texto
    assert re.sub(r"\s+", " ", borrador.oracion)[:40] not in texto


def test_sin_revisados_no_hay_entregable_de_hallazgos(
    campanas: tuple[Client, Any, Any, list[Hallazgo]],
) -> None:
    cliente, _, b, _ = campanas
    _activar(cliente, b.pk)
    respuesta = _pedir(cliente, tipo="hallazgos", formato="png", destinatario="Equipo")
    assert respuesta.status_code == 422


@pytest.mark.parametrize(
    ("datos", "codigo"),
    [
        ({"tipo": "diagnostico", "formato": "png", "destinatario": "Equipo"}, 422),
        ({"tipo": "resumen_municipal", "formato": "pdf", "destinatario": "", "cvegeo": "32001"}, 422),
        ({"tipo": "resumen_municipal", "formato": "pdf", "destinatario": "Equipo", "cvegeo": "32999"}, 404),
        ({"tipo": "escenarios", "formato": "pdf", "destinatario": "Equipo", "escenario_id": 999}, 404),
        ({"tipo": "diagnostico", "formato": "pdf", "destinatario": "Equipo"}, 404),  # sin cálculo de E4
    ],
)
def test_solicitudes_invalidas(
    campanas: tuple[Client, Any, Any, list[Hallazgo]], datos: dict[str, Any], codigo: int
) -> None:
    cliente, a, _, _ = campanas
    assert _pedir(cliente, **datos).status_code == codigo
    with _en(a.pk):
        assert not Exportacion.objects.exists()


def test_rt05_otra_campana_no_ve_ni_descarga(campanas: tuple[Client, Any, Any, list[Hallazgo]]) -> None:
    cliente, a, b, _ = campanas
    pedida = _pedir(cliente, tipo="hallazgos", formato="pdf", destinatario="Equipo")
    hecha = cliente.get(f"/api/exportaciones/{pedida.json()['id']}").json()
    assert hecha["estado"] == "lista"
    _activar(cliente, b.pk)
    assert cliente.get("/api/exportaciones").json() == []
    assert cliente.get(f"/api/exportaciones/{hecha['id']}").status_code == 404
    assert cliente.get(f"/api/exportaciones/{hecha['id']}/archivo").status_code == 404
    with _en(b.pk):
        assert not Exportacion.objects.exists()
    with _en(a.pk):
        assert Exportacion.objects.count() == 1


def test_sin_campana_activa_no_se_exporta(cliente_verificado: Client) -> None:
    assert cliente_verificado.get("/api/exportaciones").status_code == 403
    respuesta = _pedir(cliente_verificado, tipo="hallazgos", formato="pdf", destinatario="Equipo")
    assert respuesta.status_code == 403
