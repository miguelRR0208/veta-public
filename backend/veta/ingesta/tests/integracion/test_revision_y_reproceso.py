"""Integración (PostGIS real), E6 sesión 1: planificador, tareas, revisión, secretos, semillas y reproceso.

Nada sale a la red: el revisor es un falso registrado solo durante la prueba.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.db import transaction

from veta.ingesta.adaptadores.conjuntos.eic2025 import TABLA, ProcesadorEic2025
from veta.ingesta.adaptadores.orm.bronce import Conjunto, Revision, Version
from veta.ingesta.adaptadores.orm.consultas import LectorTerritorioPlataOrm
from veta.ingesta.adaptadores.orm.plata import Carga, MarcaCalidad
from veta.ingesta.adaptadores.orm.plata_eic2025 import TerritorioEic2025
from veta.ingesta.adaptadores.orm.repositorio_plata import RepositorioPlataOrm
from veta.ingesta.adaptadores.orm.repositorio_revision import RepositorioRevisionOrm
from veta.ingesta.adaptadores.orm.semillas import cargar_fuentes_y_conjuntos
from veta.ingesta.adaptadores.secretos import SecretosEntorno
from veta.ingesta.adaptadores.tareas.revision import planificar_revisiones
from veta.ingesta.aplicacion.procesar_version import RegistroProcesadores, procesar_version
from veta.ingesta.aplicacion.revisar_conjuntos import nombre_tarea, revisores
from veta.ingesta.dominio.planificacion import Huella
from veta.ingesta.dominio.reglas import cambio_relativo
from veta.ingesta.puertos.plata import FilaPlata, Lote
from veta.ingesta.puertos.revision import ConfigConjunto, ResultadoRevisor, RevisionHecha
from veta.plataforma.aplicacion.tareas import EstadoTarea, guardar_tarea, leer_tarea, tareas_con_prefijo

pytestmark = pytest.mark.django_db(transaction=True)
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")


def _conjunto(nombre: str, **campos: Any) -> Conjunto:
    fuente = Conjunto.objects.filter(permitido=True).first().fuente  # type: ignore[union-attr]
    datos: dict[str, Any] = {
        "mecanismo_id": "M-01",
        "punto_acceso": "https://ejemplo.invalid/datos.csv",
        "formato_id": "csv",
        "ritmo_id": "mensual",
        "nivel_territorial_id": "municipio",
        "permitido": True,
    }
    datos.update(campos)
    return Conjunto.objects.create(fuente=fuente, nombre=nombre, **datos)


def _version(conjunto: Conjunto, n: int, anterior: Version | None = None, **campos: Any) -> Version:
    return Version.objects.create(
        conjunto=conjunto,
        sha256=f"{n:064x}",
        ruta=f"00/{n:064x}.csv",
        nombre_original=f"v{n}.csv",
        bytes=10,
        fecha_obtencion=datetime(2026, 11, 1, tzinfo=UTC),
        mecanismo_usado_id="M-01",
        obtenido_por="sistema",
        estado_id="recibida",
        version_anterior=anterior,
        ficha={},
        **campos,
    )


@pytest.fixture
def sembrado(catalogos: None) -> None:
    cargar_fuentes_y_conjuntos()


def test_tareas_guardan_sin_datos_personales_y_listan_por_prefijo(catalogos: None) -> None:
    guardar_tarea(EstadoTarea("revisar_conjunto:1", "mensual", error="falló para alguien@ejemplo.mx"))
    guardar_tarea(EstadoTarea("otra", "diaria"))
    tarea = leer_tarea("revisar_conjunto:1")
    assert tarea is not None and "@" not in (tarea.error or "")
    assert [t.nombre for t in tareas_con_prefijo("revisar_conjunto:")] == ["revisar_conjunto:1"]


def test_repositorio_de_revision_arma_la_huella(sembrado: None) -> None:
    c = _conjunto("Conjunto de revisión")
    lm = datetime(2026, 10, 1, tzinfo=UTC)
    _version(c, 1, etag='"abc"', last_modified=lm, fecha_corte=date(2026, 9, 30))
    repo = RepositorioRevisionOrm()
    md = datetime(2026, 10, 5, tzinfo=UTC)
    repo.registrar_revision(RevisionHecha(c.pk, md, "sin_cambios", huella=Huella(metadata_modified=md)))

    config = repo.conjunto(c.pk)

    assert config is not None
    assert config.ultima_huella == Huella('"abc"', lm, md, date(2026, 9, 30))
    assert (config.fecha_corte, config.estado_fuente, config.max_intentos) == (date(2026, 9, 30), "al_dia", 4)
    repo.cambiar_estado_fuente(c.pk, "retrasada")
    assert Conjunto.objects.get(pk=c.pk).estado_fuente_id == "retrasada"


@dataclass
class RevisorFalso:
    llamadas: int = 0

    def revisar(self, conjunto: ConfigConjunto, secreto: str | None) -> ResultadoRevisor:
        self.llamadas += 1
        return ResultadoRevisor(Huella(etag='"x"'), codigo_http=304, criterio="etag")


@pytest.fixture
def revisor() -> Iterator[RevisorFalso]:
    falso = RevisorFalso()
    real = revisores.obtener("M-01")  # el de IngestaConfig.ready(); se devuelve al terminar
    revisores.registrar("M-01", falso)
    yield falso
    if real is not None:
        revisores.registrar("M-01", real)
    else:
        revisores.quitar("M-01")


def test_planificador_encola_y_revisa_una_sola_vez(sembrado: None, revisor: RevisorFalso) -> None:
    c = _conjunto("Conjunto planificado", revision_activa=True)

    assert planificar_revisiones() == 1  # el cluster de pruebas corre la tarea en el mismo proceso
    assert planificar_revisiones() == 0

    assert revisor.llamadas == 1
    assert list(Revision.objects.filter(conjunto=c).values_list("resultado_id", flat=True)) == ["sin_cambios"]
    tarea = leer_tarea(nombre_tarea(c.pk))
    assert tarea is not None and tarea.resultado == "ok" and tarea.referencia_id == c.pk
    assert tarea.proxima_ejecucion is not None
    assert Conjunto.objects.get(pk=c.pk).proxima_revision == tarea.proxima_ejecucion.date()


def test_sin_secreto_queda_en_pausa_y_avisa(sembrado: None, revisor: RevisorFalso, monkeypatch: Any) -> None:
    monkeypatch.delenv("VETA_TOKEN_PRUEBA", raising=False)
    c = _conjunto("Conjunto con token", revision_activa=True, secreto_token="VETA_TOKEN_PRUEBA")

    planificar_revisiones()

    assert revisor.llamadas == 0
    assert Conjunto.objects.get(pk=c.pk).estado_fuente_id == "pausada"
    assert list(AvisoOrm.objects.values_list("tipo_id", flat=True)) == ["configuracion_incompleta"]


def test_secretos_solo_leen_variables_veta_token(monkeypatch: Any) -> None:
    monkeypatch.setenv("VETA_TOKEN_PRUEBA", "valor")
    monkeypatch.setenv("VETA_APP_PASSWORD_X", "no")
    assert SecretosEntorno().obtener("VETA_TOKEN_PRUEBA") == "valor"
    assert SecretosEntorno().obtener("VETA_APP_PASSWORD_X") is None


def test_la_semilla_no_pisa_la_configuracion_del_conjunto(sembrado: None) -> None:
    conjunto = Conjunto.objects.order_by("pk").first()
    assert conjunto is not None
    Conjunto.objects.filter(pk=conjunto.pk).update(punto_acceso="editado en el panel", revision_activa=True)

    cargar_fuentes_y_conjuntos()

    conjunto.refresh_from_db()
    assert (conjunto.punto_acceso, conjunto.revision_activa) == ("editado en el panel", True)


class ProcesadorEicDePrueba(ProcesadorEic2025):
    """Procesador de la EIC con un lote fijo (sin archivo): sirve para reprocesar y comparar."""

    def __init__(self, valores: dict[str, str], version: str = "1") -> None:
        self.valores = valores
        self.version = version

    def leer(self, ruta: Path) -> Lote:
        filas = [
            FilaPlata(
                n,
                cvegeo,
                {
                    "nivel": "municipio",
                    "nombre": cvegeo,
                    "censo_completo": False,
                    "muestra_insuficiente": False,
                    "valores": {"POBTOT": {"valor": valor}},
                },
                TABLA,
            )
            for n, (cvegeo, valor) in enumerate(sorted(self.valores.items()), start=2)
        ]
        return Lote(len(filas), filas, [], {f.fila_origen: {} for f in filas}, ("CVEGEO", "POBTOT"))


def _procesar(version: Version, procesador: ProcesadorEicDePrueba) -> str:
    registro = RegistroProcesadores()
    registro.registrar((version.conjunto.fuente.clave, version.conjunto.nombre), procesador)
    return procesar_version(
        version.pk,
        repo=RepositorioPlataOrm(),
        procesadores=registro,
        raiz_bronce=Path("/no-se-lee"),
        transaccion=transaction.atomic,
    ).estado


def test_reprocesar_deja_vigente_la_carga_nueva_y_las_consultas_la_leen(sembrado: None) -> None:
    v = _version(_conjunto("EIC de prueba", mecanismo_id="M-08"), 1)
    assert _procesar(v, ProcesadorEicDePrueba({"32001": "100"})) == "completa"
    assert _procesar(v, ProcesadorEicDePrueba({"32001": "100"})) == "existente"
    assert _procesar(v, ProcesadorEicDePrueba({"32001": "101"}, version="2")) == "completa"

    cargas = list(Carga.objects.filter(version=v).order_by("pk").values_list("procesador_version", "vigente"))
    assert cargas == [("1", False), ("2", True)]
    (leido,) = LectorTerritorioPlataOrm().territorios_eic(v.pk)
    assert leido.valores["POBTOT"]["valor"] == "101"


def test_cambio_brusco_contra_la_version_anterior_queda_marcado(sembrado: None) -> None:
    c = _conjunto("EIC comparada", mecanismo_id="M-08")
    anterior = {"32001": "100", "32002": "100"}
    nuevo = {"32001": "250", "32002": "110"}
    v1 = _version(c, 11, fecha_corte=date(2025, 1, 1))
    v2 = _version(c, 12, anterior=v1, fecha_corte=date(2026, 1, 1))
    _procesar(v1, ProcesadorEicDePrueba(anterior))
    _procesar(v2, ProcesadorEicDePrueba(nuevo))

    umbral = c.umbral_cambio_brusco
    esperados = {
        cv for cv in nuevo if (cambio_relativo(Decimal(anterior[cv]), Decimal(nuevo[cv])) or umbral) >= umbral
    }
    marcadas = MarcaCalidad.objects.filter(tipo_id="cambio_brusco", carga__version=v2)
    ids = {t.pk: t.cvegeo for t in TerritorioEic2025.objects.filter(version=v2)}
    assert {ids[m.fila_id] for m in marcadas} == esperados
    assert set(marcadas.values_list("columna", flat=True)) == {"POBTOT"}
