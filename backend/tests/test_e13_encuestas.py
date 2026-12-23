"""E13, sesión 5: las encuestas (ENCIG, ENVIPE, ENOE) llegan de bronce a oro con su precisión, la cifra
nacional va a `oro.indicador_referencia` y la API de «Mi estado» la entrega junto a cada serie (la marca
gris).

Con los tabulados reales del INEGI (se saltan sin `VETA_DATOS_PUBLICOS`); las cifras esperadas se leyeron de
los mismos archivos (README de `inegi/encig`, `inegi/envipe` e `inegi/enoe`).
"""

import os
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.db import transaction
from django.test import Client

from tests.test_e13_estado_fuentes import _cargar, _valores
from veta.compartido.cifras import numeros_sin_sustento
from veta.ingesta.adaptadores.conjuntos.estado import (
    CONJUNTO_ENCIG,
    CONJUNTO_ENCIG_CORRUPCION,
    CONJUNTO_ENOE,
    CONJUNTO_ENVIPE,
)
from veta.territorial.adaptadores.orm.consultas_estado import LectorEstadoOrm
from veta.territorial.adaptadores.orm.estado import EstadoLectura
from veta.territorial.adaptadores.orm.lectura import refrescar_lectura
from veta.territorial.adaptadores.orm.repositorio_lecturas_estado import RepositorioLecturasOrm
from veta.territorial.adaptadores.orm.semillas_estado import cargar_estado
from veta.territorial.adaptadores.orm.valores import IndicadorReferencia, IndicadorValor
from veta.territorial.aplicacion.lecturas_estado import actualizar_lecturas

pytestmark = pytest.mark.django_db(transaction=True)

DATOS = Path(os.environ.get("VETA_DATOS_PUBLICOS", "/no-existe")) / "inegi"
CONFIANZA = DATOS / "encig/tabulados/encig_confianza_instituciones.xlsx"
PREVALENCIA = DATOS / "envipe/tabulados/envipe_prevalencia_entidad.xlsx"
ENOE = DATOS / "enoe/tabulados/enoe_indicadores_estrategicos_zac.xlsx"
SECCION_IV = DATOS / "encig/tabulados/2025"
FRECUENCIA = DATOS / "encig/tabulados/encig_frecuencia_corrupcion.xlsx"
RESUMEN_ANTICORRUPCION = (
    "Lo más alto en 2025: inseguridad y delincuencia, 75.6 %; en segundo lugar, corrupción, 55.8 %. "
    "Percibe corrupción frecuente o muy frecuente: 86.7 % en 2025, frente a 82.9 % en 2023."
)
sin_datos = pytest.mark.skipif(not CONFIANZA.is_file(), reason="sin VETA_DATOS_PUBLICOS")


@pytest.fixture
def base(catalogos: None, settings: Any, tmp_path: Path) -> Path:
    from django.core.management import call_command

    settings.VETA_ENTIDADES = ["32"]
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    call_command("cargar_indicadores")
    return tmp_path


def _r(valor: Decimal | None, decimales: int) -> Decimal:
    assert valor is not None, "se esperaba una cifra"
    return round(valor, decimales)


def _referencia(clave: str) -> dict[str, IndicadorReferencia]:
    return {r.periodo_etiqueta: r for r in IndicadorReferencia.objects.filter(indicador__clave=clave)}


@sin_datos
def test_confianza_llega_con_su_precision_y_la_cifra_nacional_aparte(base: Path, settings: Any) -> None:
    _cargar(CONFIANZA, CONJUNTO_ENCIG, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    valor = IndicadorValor.objects.get(indicador__clave="I-160.CONF_GOBERNATURA", periodo_etiqueta="2025")
    v, cv, inferior, superior = valor.valor, valor.cv, valor.limite_inferior, valor.limite_superior
    assert v is not None and cv is not None and inferior is not None and superior is not None
    assert _r(v, 2) == Decimal("22.39") and _r(cv, 3) == Decimal("7.377")
    assert inferior < v < superior
    assert "censo_completo" not in (valor.marcas or [])  # es una estimación de encuesta
    nacional = _referencia("I-160.CONF_GOBERNATURA")
    assert _r(nacional["2025"].valor, 2) == Decimal("40.43")
    assert set(_valores("I-160.CONF_GOBERNATURA")) == {"2017", "2019", "2021", "2023", "2025"}
    # La cifra nacional no es un territorio: nada de «00» en oro.
    assert not IndicadorValor.objects.filter(territorio__cvegeo="00").exists()


@sin_datos
def test_un_cv_de_30_o_mas_queda_marcado_como_precision_baja(base: Path, settings: Any) -> None:
    _cargar(CONFIANZA, CONJUNTO_ENCIG, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    for v in IndicadorValor.objects.filter(indicador__clave__startswith="I-160.").exclude(cv=None):
        assert ("precision_baja" in (v.marcas or [])) is (_r(v.cv, 6) >= 30), (
            v.indicador_id,
            v.periodo_etiqueta,
        )


@sin_datos
def test_la_seccion_de_anticorrupcion_trae_la_marca_nacional(
    base: Path, settings: Any, cliente_verificado: Client
) -> None:
    _cargar(CONFIANZA, CONJUNTO_ENCIG, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    refrescar_lectura()
    cargar_estado()
    respuesta = cliente_verificado.get("/api/estado/secciones/anticorrupcion")
    assert respuesta.status_code == 200, respuesta.content[:300]
    confianza = {t["clave"]: t for t in respuesta.json()["tarjetas"]}["confianza"]
    reciente = confianza["variantes"][0]
    assert reciente["periodo"] == "2025" and len(confianza["categorias"]) == 25
    (serie,) = reciente["series"]
    assert len(serie["referencia"]) == len(serie["datos"]) == 25
    i = next(n for n, c in enumerate(confianza["categorias"]) if c.startswith("Gobernatura"))
    assert Decimal(serie["datos"][i]).quantize(Decimal("0.01")) == Decimal("22.39")
    assert Decimal(serie["referencia"][i]).quantize(Decimal("0.01")) == Decimal("40.43")
    indice = cliente_verificado.get("/api/estado/indice").json()
    titular = next(t for t in indice["temas"] if t["clave"] == "anticorrupcion")["titular"]
    assert titular["indicador"] == "I-160.CONF_GOBERNATURA"
    assert Decimal(titular["referencia"]).quantize(Decimal("0.01")) == Decimal("40.43")


@sin_datos
def test_la_prevalencia_de_la_envipe_llega_por_anio_de_referencia(base: Path, settings: Any) -> None:
    _cargar(PREVALENCIA, CONJUNTO_ENVIPE, "2026-04-30", Path(settings.VETA_BRONCE_DIR))
    total = _valores("I-164.PREV_TOTAL")
    assert _r(total["2025"], 1) == Decimal("15733.2") and "2010" in total
    assert _r(_referencia("I-164.PREV_TOTAL")["2025"].valor, 1) == Decimal("23472.5")


@sin_datos
def test_la_enoe_llega_por_trimestre_y_nunca_se_suman(base: Path, settings: Any) -> None:
    _cargar(ENOE, CONJUNTO_ENOE, "2026-06-30", Path(settings.VETA_BRONCE_DIR))
    desocupacion = _valores("I-166.DESOCUPACION_TOTAL")
    assert len(desocupacion) == 10 and min(desocupacion) == "2024-T1" and max(desocupacion) == "2026-T2"
    assert desocupacion["2026-T2"] == Decimal("2.441056")
    assert _valores("I-166.INFORMALIDAD_TOTAL")["2026-T2"] == Decimal("61.245204")
    assert _referencia("I-166.DESOCUPACION_TOTAL")["2026-T2"].valor == Decimal("2.653521")


@sin_datos
def test_las_oraciones_de_anticorrupcion_salen_de_los_tabulados_reales(
    base: Path, settings: Any, tmp_path: Path
) -> None:
    """E13, sesión 6: el resumen del tema con los archivos reales; ningún número sin sustento (R11)."""
    paquete = tmp_path / "IV_corrupcion_encig2025.zip"
    with zipfile.ZipFile(paquete, "w") as z:
        for tipo in ("est", "cv", "int"):
            nombre = f"IV_corrupcion_encig2025_{tipo}.xlsx"
            z.write(SECCION_IV / nombre, nombre)
    _cargar(paquete, CONJUNTO_ENCIG_CORRUPCION, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    _cargar(FRECUENCIA, CONJUNTO_ENCIG, "2025-12-16", Path(settings.VETA_BRONCE_DIR))
    refrescar_lectura()
    cargar_estado()
    with transaction.atomic():
        actualizar_lecturas(lector=LectorEstadoOrm(), repo=RepositorioLecturasOrm())
    resumen = EstadoLectura.objects.get(tema__clave="anticorrupcion", vigente=True)
    assert resumen.texto == RESUMEN_ANTICORRUPCION
    assert numeros_sin_sustento(resumen.texto, resumen.valores) == []
    problemas = EstadoLectura.objects.get(tarjeta__clave="problemas", vigente=True)
    assert problemas.revisada_en is None and problemas.periodo == "2025"


@sin_datos
def test_la_seccion_iv_entra_como_zip_con_sus_tres_archivos(
    base: Path, settings: Any, tmp_path: Path
) -> None:
    paquete = tmp_path / "IV_corrupcion_encig2025.zip"
    with zipfile.ZipFile(paquete, "w") as z:
        for tipo in ("est", "cv", "int"):
            nombre = f"IV_corrupcion_encig2025_{tipo}.xlsx"
            z.write(SECCION_IV / nombre, nombre)
    _cargar(paquete, CONJUNTO_ENCIG_CORRUPCION, "2025-12-31", Path(settings.VETA_BRONCE_DIR))
    corrupcion = IndicadorValor.objects.get(
        indicador__clave__startswith="I-163.", indicador__nombre__icontains="corrup"
    )
    assert _r(corrupcion.valor, 2) == Decimal("55.80") and _r(corrupcion.cv, 3) == Decimal("3.138")
    assert _r(corrupcion.limite_inferior, 2) == Decimal("52.92")
    assert IndicadorReferencia.objects.filter(indicador__clave__startswith="I-163.").count() == 11
