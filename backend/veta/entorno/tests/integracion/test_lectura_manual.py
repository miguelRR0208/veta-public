# ruff: noqa: F811  (el fixture `entorno` se importa de test_recoleccion_prensa)
"""Cola de lectura manual contra PostGIS (E10, sesión 3): pegar, descartar, relectura y panel.

Parte de una corrida con la fuente falsa de `test_recoleccion_prensa` (nada sale a la red). Textos sintéticos.
"""

from datetime import date
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from veta.entorno.adaptadores.orm.discurso import DocumentoTexto
from veta.entorno.adaptadores.orm.recoleccion import DocumentoCrudo, LecturaManual, LoteCaptura, LoteDocumento
from veta.entorno.adaptadores.orm.repositorio_prensa import RepositorioLecturaManualOrm
from veta.entorno.adaptadores.tareas.recoleccion import procesar_recoleccion
from veta.entorno.aplicacion import lectura_manual as casos
from veta.entorno.dominio.texto import doc_id_prensa
from veta.entorno.tests.integracion.test_recoleccion_prensa import GN, _correr, entorno  # noqa: F401
from veta.ingesta.aplicacion import red

pytestmark = pytest.mark.django_db(transaction=True)

PEGADO = "\n".join(
    [
        "Candidato A visitó la presa del municipio y escuchó a los regantes sobre el reparto del agua.",
        "Los regantes explicaron que el canal principal pierde la mitad del agua por fugas que nadie repara.",
        "Candidato A dijo que el mantenimiento de los canales debe tener un presupuesto propio cada año.",
        "La reunión terminó con un recorrido por las compuertas, que llevan años sin servicio.",
    ]
)
HOY = date(2026, 11, 9)


def _lectura(doc_id: str) -> LecturaManual:
    return LecturaManual.objects.get(documento_crudo__doc_id=doc_id)


def test_pegar_guarda_el_original_y_entra_al_siguiente_lote(entorno: dict[str, Any]) -> None:
    _correr(entorno)
    doc_id = doc_id_prensa(GN[2].titulo, GN[2].medio)  # sin URL: está en la cola
    lectura = _lectura(doc_id)
    resultado = casos.pegar(RepositorioLecturaManualOrm(), lectura.pk, PEGADO, usuario_id=None)
    assert resultado.aviso is None

    crudo = DocumentoCrudo.objects.get(doc_id=doc_id)
    assert (crudo.estado_texto_id, crudo.origen_texto_id) == ("manual", "manual")
    assert red.leer_original(crudo.texto_ruta or "") == PEGADO.encode()
    lectura.refresh_from_db()
    assert lectura.estado_id == "pegada"

    procesado = procesar_recoleccion(hoy=HOY)
    texto = DocumentoTexto.objects.get(documento_crudo=crudo)
    assert texto.palabras == len(PEGADO.split())
    assert LoteDocumento.objects.filter(documento_texto=texto, solo_titular=False).exists()
    assert procesado["lotes"]

    with pytest.raises(casos.LecturaInvalida):
        casos.pegar(RepositorioLecturaManualOrm(), lectura.pk, PEGADO, usuario_id=None)


def test_descartar_pide_motivo_y_la_nota_no_vuelve(entorno: dict[str, Any]) -> None:
    _correr(entorno)
    lectura = _lectura(doc_id_prensa(GN[1].titulo, GN[1].medio))
    repo = RepositorioLecturaManualOrm()
    with pytest.raises(casos.LecturaInvalida):
        casos.cerrar(repo, lectura.pk, casos.DESCARTADA, "", usuario_id=None)
    casos.cerrar(repo, lectura.pk, casos.DESCARTADA, "no_relevante", "  nota de agenda  ", usuario_id=None)
    lectura.refresh_from_db()
    assert (lectura.estado_id, lectura.motivo_tipo_id, lectura.motivo) == (
        "descartada",
        "no_relevante",
        "nota de agenda",
    )
    antes = LecturaManual.objects.count()
    _correr(entorno)
    assert LecturaManual.objects.count() == antes
    lectura.refresh_from_db()
    assert lectura.estado_id == "descartada"


@pytest.mark.parametrize("lote_abierto", [True, False])
def test_relectura_solo_saca_del_lote_abierto_sin_capturas(
    entorno: dict[str, Any], lote_abierto: bool
) -> None:
    _correr(entorno)
    doc_id = doc_id_prensa(GN[0].titulo, GN[0].medio)  # leída y en un lote
    fila = LoteDocumento.objects.get(documento_texto__documento_crudo__doc_id=doc_id, solo_titular=False)
    if not lote_abierto:
        LoteCaptura.objects.filter(pk=fila.lote_id).update(estado_id="capturado")
    lectura = LecturaManual.objects.create(documento_crudo=DocumentoCrudo.objects.get(doc_id=doc_id))

    resultado = casos.pegar(RepositorioLecturaManualOrm(), lectura.pk, PEGADO, usuario_id=None)
    sigue = LoteDocumento.objects.filter(pk=fila.pk).exists()
    procesar_recoleccion(hoy=HOY)
    fragmentos = list(
        DocumentoTexto.objects.get(documento_crudo__doc_id=doc_id).fragmentos.values_list("texto", flat=True)
    )
    if lote_abierto:
        assert resultado.aviso is None and not sigue
        assert fragmentos[1:] == PEGADO.splitlines()
    else:
        assert resultado.aviso and sigue
        assert fragmentos[1:] != PEGADO.splitlines()


def test_panel_lista_atiende_y_descarta(entorno: dict[str, Any], cliente_verificado: Client) -> None:
    _correr(entorno)
    lista = cliente_verificado.get(reverse("admin:entorno_lecturamanual_changelist"))
    assert lista.status_code == 200 and "Abrir nota" in lista.content.decode()

    sin_url = _lectura(doc_id_prensa(GN[2].titulo, GN[2].medio))
    url = reverse("admin:entorno_lecturamanual_atender", args=[sin_url.pk])
    assert cliente_verificado.get(url).status_code == 200
    vacio = cliente_verificado.post(url, {"accion": "guardar", "texto": "  "})
    assert vacio.status_code == 200
    respuesta = cliente_verificado.post(url, {"accion": "guardar_siguiente", "texto": PEGADO})
    assert respuesta.status_code == 302
    sin_url.refresh_from_db()
    assert sin_url.estado_id == "pegada"

    bloqueada = _lectura(doc_id_prensa(GN[1].titulo, GN[1].medio))
    url = reverse("admin:entorno_lecturamanual_atender", args=[bloqueada.pk])
    cliente_verificado.post(url, {"accion": "no_recuperable", "motivo_tipo": "muro_de_pago"})
    bloqueada.refresh_from_db()
    assert (bloqueada.estado_id, bloqueada.motivo_tipo_id) == ("no_recuperable", "muro_de_pago")
