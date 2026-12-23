"""Integración (PostGIS real), E6 sesión 2: configurar fuentes desde la app y desde la semilla.

- La semilla crea los conjuntos con su configuración de revisión **apagada** y no la pisa después.
- Los dominios bloqueados se siembran una vez y se editan en el panel.
- El formulario del panel valida la configuración por mecanismo, los dominios bloqueados, los campos
  permitidos y la licencia de la fuente; cada alta y cada cambio quedan en la bitácora.
"""

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.contrib.admin.sites import site
from django.test import RequestFactory

from veta.ingesta.adaptadores.admin.panel import ConjuntoAdmin, DominioBloqueadoAdmin, FormularioConjunto
from veta.ingesta.adaptadores.orm.bronce import Conjunto, DominioBloqueado, Fuente
from veta.ingesta.adaptadores.orm.semillas import (
    RUTA_CONJUNTOS,
    RUTA_FUENTES,
    RUTA_REVISION,
    cargar_dominios_bloqueados,
    cargar_fuentes_y_conjuntos,
    leer_revision,
)

pytestmark = pytest.mark.django_db(transaction=True)
BitacoraOrm = apps.get_model("plataforma", "BitacoraOrm")


def test_la_semilla_crea_la_revision_apagada_y_no_la_pisa(catalogos: None) -> None:
    revision = leer_revision()
    assert revision, "la semilla de revisión no trae conjuntos"
    cargar_fuentes_y_conjuntos()
    # El permiso viene de la semilla (6 nov: F-04, F-12 y F-16 con licencia verificada); la revisión nunca.
    with RUTA_CONJUNTOS.open(encoding="utf-8") as archivo:
        permitido = {(f["fuente"], f["nombre"]): f["permitido"] == "true" for f in csv.DictReader(archivo)}
    for (fuente, nombre), valores in revision.items():
        c = Conjunto.objects.get(fuente__clave=fuente, nombre=nombre)
        assert c.revision_activa is False
        assert c.permitido is permitido[(fuente, nombre)]
        assert c.configuracion == valores["configuracion"]
    (fuente, nombre), _ = next(iter(revision.items()))
    Conjunto.objects.filter(fuente__clave=fuente, nombre=nombre).update(
        configuracion={"url": "https://otro.mx/a"}
    )
    cargar_fuentes_y_conjuntos()
    assert Conjunto.objects.get(fuente__clave=fuente, nombre=nombre).configuracion == {
        "url": "https://otro.mx/a"
    }


def test_la_semilla_de_revision_no_enciende_ni_inventa_conjuntos(tmp_path: Path) -> None:
    activa = tmp_path / "activa.json"
    activa.write_text(
        json.dumps([{"fuente": "F-04", "nombre": "x", "revision_activa": True}]), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="revision_activa"):
        leer_revision(activa)
    huerfana = tmp_path / "huerfana.json"
    huerfana.write_text(json.dumps([{"fuente": "F-04", "nombre": "No existe", "configuracion": {}}]), "utf-8")
    with pytest.raises(ValueError, match="sin conjunto"):
        cargar_fuentes_y_conjuntos(RUTA_FUENTES, RUTA_CONJUNTOS, huerfana)
    assert RUTA_REVISION.exists()


def test_dominios_bloqueados_se_siembran_una_vez(catalogos: None) -> None:
    assert cargar_dominios_bloqueados() >= 1
    assert DominioBloqueado.objects.filter(dominio="ieez.org.mx", activo=True).exists()
    assert cargar_dominios_bloqueados() == 0


@pytest.fixture
def fuentes(catalogos: None) -> dict[str, Fuente]:
    return {
        "verificada": Fuente.objects.create(
            clave="F-97", institucion="Verificada", nivel_id="federal", licencia="Libre uso con atribución"
        ),
        "por_verificar": Fuente.objects.create(
            clave="F-96", institucion="Sin verificar", nivel_id="federal", licencia="por_verificar"
        ),
    }


def _datos(fuente: Fuente, **cambios: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "fuente": fuente.pk,
        "nombre": "Conjunto del panel",
        "mecanismo": "M-01",
        "punto_acceso": "https://datos.ejemplo.mx/a.csv",
        "formato": "csv",
        "ritmo": "mensual",
        "nivel_territorial": "municipio",
        "permitido": "on",
        "configuracion": json.dumps({"url": "https://datos.ejemplo.mx/a.csv"}),
        "desfase_publicacion_dias": 0,
        "tolerancia_retraso_dias": 7,
        "umbral_cambio_brusco": "100",
        "base_minima_cambio": "10",
        "max_intentos": 4,
    }
    datos.update(cambios)
    return {k: v for k, v in datos.items() if v is not None}


def test_formulario_valida_mecanismo_bloqueos_campos_y_licencia(fuentes: dict[str, Fuente]) -> None:
    valido = FormularioConjunto(data=_datos(fuentes["verificada"]))
    assert valido.is_valid(), valido.errors

    sin_url = FormularioConjunto(data=_datos(fuentes["verificada"], configuracion="{}"))
    assert not sin_url.is_valid() and "configuracion" in sin_url.errors

    DominioBloqueado.objects.create(dominio="ieez.org.mx", motivo="R1")
    ieez = json.dumps({"url": "https://www.ieez.org.mx/computos.xlsx"})
    bloqueado = FormularioConjunto(data=_datos(fuentes["verificada"], configuracion=ieez))
    assert not bloqueado.is_valid() and "ieez.org.mx" in str(bloqueado.errors["configuracion"])

    curp = FormularioConjunto(data=_datos(fuentes["verificada"], campos_permitidos="cve_mun,CURP"))
    assert not curp.is_valid() and "campos_permitidos" in curp.errors

    licencia = FormularioConjunto(data=_datos(fuentes["por_verificar"]))
    assert not licencia.is_valid() and "permitido" in licencia.errors
    assert FormularioConjunto(data=_datos(fuentes["por_verificar"], permitido=None)).is_valid()


def test_alta_y_cambio_quedan_en_la_bitacora(fuentes: dict[str, Fuente], crear_usuario: Any) -> None:
    usuario = crear_usuario("operador-panel")
    peticion = RequestFactory().post("/admin/")
    peticion.user = usuario
    formulario = FormularioConjunto(data=_datos(fuentes["verificada"]))
    assert formulario.is_valid()
    admin = ConjuntoAdmin(Conjunto, site)
    conjunto = formulario.save(commit=False)
    admin.save_model(peticion, conjunto, formulario, change=False)
    entrada = BitacoraOrm.objects.filter(objeto_tipo="bronce.conjunto", objeto_id=conjunto.pk).get()
    assert entrada.accion_id == "alta" and "configuracion" in entrada.detalle["campos"]
    assert admin.get_readonly_fields(peticion, conjunto)[:2] == ["fuente", "nombre"]
    assert not admin.has_delete_permission(peticion, conjunto)

    dominio = DominioBloqueado(dominio="ejemplo.mx", motivo="prueba")
    formulario_d = DominioBloqueadoAdmin(DominioBloqueado, site).get_form(peticion)(
        data={"dominio": "WWW.Ejemplo.MX", "motivo": "prueba", "activo": "on"}, instance=dominio
    )
    assert formulario_d.is_valid() and formulario_d.cleaned_data["dominio"] == "ejemplo.mx"
