"""E6, sesión 3 (entre módulos): retirar una fuente removible con su linaje (RT-16, caso Ookla).

Una fuente removible publica un indicador (oro) y un dato citable (calculado). Retirarla lista lo que
depende de ella, borra su plata, sus archivos y lo derivado en cada módulo, y deja intacto lo demás (la EIC
sintética de `sembrar_lectura`). Los conteos esperados salen de los datos de prueba.
"""

import csv
import io
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.ingesta.adaptadores.archivos.almacen import AlmacenEnDisco
from veta.ingesta.adaptadores.archivos.encabezados import LectorEncabezadosArchivo
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Fuente, Version
from veta.ingesta.adaptadores.orm.linaje import Linaje
from veta.ingesta.adaptadores.orm.plata_tabular import DatoTabular
from veta.ingesta.adaptadores.orm.repositorio import RepositorioBronceOrm
from veta.ingesta.adaptadores.orm.repositorio_retiro import RepositorioRetiroOrm, borrar_de_bronce
from veta.ingesta.adaptadores.tareas.procesamiento import procesar
from veta.ingesta.aplicacion.linaje import EVENTO_LINAJE_SOLICITADO
from veta.ingesta.aplicacion.registrar_version import registrar_version
from veta.ingesta.aplicacion.retiro import (
    EVENTO_FUENTE_RETIRADA,
    RetiroInvalido,
    listar_dependencias,
    retirar_fuente,
)
from veta.territorial.adaptadores.orm.destacados import DatoCitable
from veta.territorial.adaptadores.orm.indicadores import Indicador, Metodologia, Tema
from veta.territorial.adaptadores.orm.territorio import Territorio
from veta.territorial.adaptadores.orm.valores import IndicadorValor
from veta.territorial.adaptadores.tareas import linaje_y_retiro
from veta.territorial.tests.integracion.datos_sinteticos import CIFRAS, INDICADORES, sembrar_lectura

pytestmark = pytest.mark.django_db(transaction=True)
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
MUNICIPIOS = [c for c in CIFRAS if len(c) == 5]


@pytest.fixture
def bronce(tmp_path: Path, settings: Any) -> Path:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    return settings.VETA_BRONCE_DIR  # type: ignore[no-any-return]


def _version_removible(bronce: Path, tmp_path: Path) -> Version:
    fuente = Fuente.objects.create(
        clave="F-97",
        institucion="Fuente removible de prueba",
        nivel_id="privado",
        licencia="Uso interno de prueba",
        removible=True,
    )
    conjunto = Conjunto.objects.create(
        fuente=fuente,
        nombre="Velocidad de prueba",
        mecanismo_id="M-08",
        punto_acceso="prueba",
        formato_id="csv",
        ritmo_id="trimestral",
        nivel_territorial_id="municipio",
        permitido=True,
        esquema_esperado={
            "procesador": "tabular",
            "clave": {"columna": "cvegeo", "nivel": "municipio"},
            "columnas": [{"nombre": "mbps", "min": 0}],
        },
    )
    texto = io.StringIO()
    csv.writer(texto, lineterminator="\n").writerows([["cvegeo", "mbps"], *([c, "10"] for c in MUNICIPIOS)])
    archivo = tmp_path / "velocidad.csv"
    archivo.write_text(texto.getvalue(), encoding="utf-8")
    ficha = {
        "fuente": "F-97",
        "conjunto": conjunto.nombre,
        "version": "1",
        "licencia": fuente.licencia,
        "mecanismo": "M-08",
        "fecha_obtencion": "2026-11-06",
    }
    resultado = registrar_version(
        archivo,
        ficha,
        obtenido_por="sistema",
        repo=RepositorioBronceOrm(),
        almacen=AlmacenEnDisco(bronce),
        lector=LectorEncabezadosArchivo(),
        transaccion=transaction.atomic,
    )
    assert resultado.version_id is not None
    assert procesar(resultado.version_id).estado == "completa"
    return Version.objects.get(pk=resultado.version_id)


def test_retirar_fuente_removible_lista_borra_lo_suyo_y_deja_lo_demas(
    bronce: Path, tmp_path: Path, catalogos: None
) -> None:
    sembrar_lectura()
    eic_antes = IndicadorValor.objects.count()
    version = _version_removible(bronce, tmp_path)
    indicador = Indicador.objects.get(clave=INDICADORES[0])
    metodologia = Metodologia.objects.get(indicador=indicador)
    for cvegeo in MUNICIPIOS:
        IndicadorValor.objects.create(
            indicador=indicador,
            territorio=Territorio.objects.get(cvegeo=cvegeo),
            periodo_inicio=date(2026, 6, 30),
            periodo_fin=date(2026, 6, 30),
            periodo_etiqueta="2026",
            metodologia=metodologia,
            valor=Decimal(10),
            origen_id="publicado",
            version=version,
        )
    valor = IndicadorValor.objects.filter(version=version).first()
    assert valor is not None
    tema = Tema.objects.first()
    assert tema is not None
    DatoCitable.objects.create(
        tema=tema, territorio=valor.territorio, indicador_valor=valor, frase="dato de prueba"
    )
    # Llenado hacia atrás del linaje (el dato citable se creó sin pasar por el repositorio).
    linaje_y_retiro.llenar_linaje(EventoDominio(EVENTO_LINAJE_SOLICITADO, {}, "linaje:prueba"))
    assert Linaje.objects.filter(origen_id=version.pk, destino_tipo="oro.dato_citable").count() == 1

    repo = RepositorioRetiroOrm()
    dependencias = listar_dependencias("F-97", repo=repo)
    assert dependencias.versiones == [version.pk]
    assert dependencias.plata["plata.dato_tabular"] == len(MUNICIPIOS)
    assert dependencias.modulos["oro.indicador_valor"] == len(MUNICIPIOS)
    assert dependencias.modulos["oro.dato_citable"] == 1
    assert dependencias.calculado == {"oro.dato_citable": 1}

    with pytest.raises(RetiroInvalido):
        retirar_fuente(
            "F-97", confirmacion="F-9", usuario_id=None, repo=repo, borrar_archivo=borrar_de_bronce
        )
    eic = Version.objects.exclude(pk=version.pk).first()
    assert eic is not None
    with pytest.raises(RetiroInvalido):  # una fuente que no es removible no se retira
        retirar_fuente(
            eic.conjunto.fuente.clave,
            confirmacion=eic.conjunto.fuente.clave,
            usuario_id=None,
            repo=repo,
            borrar_archivo=borrar_de_bronce,
        )

    archivo = bronce / version.ruta
    assert archivo.exists()
    retirar_fuente(
        "F-97",
        confirmacion="F-97",
        usuario_id=None,
        repo=repo,
        borrar_archivo=borrar_de_bronce,
        transaccion=transaction.atomic,
    )
    version.refresh_from_db()
    assert version.estado_id == "retirada"  # el registro queda (RT-02); el archivo y la plata no
    assert not archivo.exists()
    assert not DatoTabular.objects.filter(version=version).exists()
    evento = OutboxOrm.objects.get(evento=EVENTO_FUENTE_RETIRADA)
    assert evento.carga["version_ids"] == [version.pk]

    linaje_y_retiro.al_retirar_fuente(EventoDominio(EVENTO_FUENTE_RETIRADA, evento.carga, "retiro:prueba"))
    assert not IndicadorValor.objects.filter(version=version).exists()
    assert not DatoCitable.objects.exists()
    assert not Linaje.objects.filter(origen_id=version.pk).exists()
    assert IndicadorValor.objects.count() == eic_antes  # lo demás, intacto
    assert listar_dependencias("F-97", repo=repo).versiones == []
