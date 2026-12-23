"""Integración (PostGIS real): modelo de la conversación del Módulo 3 (E9, sesión 1).

- `campana.marca_revision` aislada por campaña (RT-05, ADR-025).
- `oro.anuncio_politico`: fechas en orden, gasto en rango, enlace https y resumen obligatorio.
- `oro.afirmacion_sector`: un sector una vez por afirmación.
- `lectura.discurso_semana` y `lectura.discurso_semana_municipio` cuentan lo mismo que oro, con el medio
  propio aparte (R8); con el paquete real, la suma por actor y tema reproduce «Temas por actor».

Datos sintéticos del paquete de `test_importacion_discurso` (actores y medios ficticios). Los valores
esperados se calculan con lo que quedó en oro.
"""

import ast
import hashlib
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction

from veta.entorno.adaptadores.orm.conversacion import AfirmacionSector, AnuncioPolitico, MarcaRevision, Sector
from veta.entorno.adaptadores.orm.discurso import Afirmacion, AfirmacionMunicipio, TemaDiscurso
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura
from veta.entorno.tests.integracion import test_importacion_discurso as base
from veta.plataforma.aplicacion import seguridad

Actor = apps.get_model("plataforma", "Actor")

pytestmark = pytest.mark.django_db(transaction=True)

TEXTO_D3 = "[titular] Titular tres\n[§1] El agua también se dice en el medio propio.\n"


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return base.Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _importar_dos_semanas(conjunto: Any, settings: Any) -> int:
    """Dos documentos de una semana en un medio independiente y uno de la semana siguiente en medio propio."""
    miembros = base._miembros(
        documentos=[
            base._doc(1),
            base._doc(2),
            base._doc(3, fecha="2026-10-08", medio="Medio P", medio_propio="si", url="https://p.mx/3"),
        ],
        afirmaciones=[
            base._af(1),
            base._af(2, "d-2", localizador="00:00:10", municipios_clave="32010;32056"),
            base._af(3, "d-3", tipo="ataque", blanco="gobierno_estatal"),
            base._af(4, "d-3", actor="actor_b", tema="campo", municipios_clave="32056"),
        ],
        textos={"d-1": base.TEXTO_D1, "d-2": base.TEXTO_D2, "d-3": TEXTO_D3},
    )
    miembros["catalogos/medios.csv"] = base._csv(
        [
            {"medio": "Medio A", "dominio": "a.mx", "medio_propio": "no", "metodo": "wp_api", "notas": ""},
            {"medio": "Medio P", "dominio": "p.mx", "medio_propio": "si", "metodo": "wp_api", "notas": ""},
        ]
    )
    v = base._version(conjunto, settings, miembros)
    assert base.importar_ok(v).estado == "completa"
    refrescar_lectura()
    return v


def _lunes(fecha: date) -> date:
    return fecha - timedelta(days=fecha.weekday())


def _vista(sql: str) -> dict[tuple[Any, ...], tuple[int, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql)
        return {tuple(fila[:-2]): tuple(fila[-2:]) for fila in cur.fetchall()}


# --- lecturas por semana


def test_discurso_semana_cuenta_lo_mismo_que_oro_con_el_medio_propio_aparte(
    conjunto: Any, settings: Any
) -> None:
    _importar_dos_semanas(conjunto, settings)
    esperado: Counter[tuple[Any, ...]] = Counter()
    propio: Counter[tuple[Any, ...]] = Counter()
    for a in Afirmacion.objects.filter(vigente=True).select_related("documento__medio", "actor", "tema"):
        llave = (_lunes(a.documento.fecha), a.actor.clave, a.tema.clave, a.tipo_id)
        esperado[llave] += 1
        propio[llave] += a.documento.medio.es_propio
    vista = _vista(
        "SELECT semana, actor_clave, tema_clave, tipo, afirmaciones, en_medio_propio "
        "FROM lectura.discurso_semana"
    )
    assert len({k[0] for k in esperado}) == 2  # dos semanas distintas
    assert vista == {k: (esperado[k], propio[k]) for k in esperado}


def test_discurso_semana_municipio_cuenta_cada_municipio(conjunto: Any, settings: Any) -> None:
    _importar_dos_semanas(conjunto, settings)
    esperado: Counter[tuple[Any, ...]] = Counter()
    propio: Counter[tuple[Any, ...]] = Counter()
    for am in AfirmacionMunicipio.objects.filter(afirmacion__vigente=True).select_related(
        "afirmacion__documento__medio", "afirmacion__actor", "afirmacion__tema"
    ):
        a = am.afirmacion
        llave = (_lunes(a.documento.fecha), am.cvegeo, a.actor.clave, a.tema.clave)
        esperado[llave] += 1
        propio[llave] += a.documento.medio.es_propio
    vista = _vista(
        "SELECT semana, cvegeo, actor_clave, tema_clave, afirmaciones, en_medio_propio "
        "FROM lectura.discurso_semana_municipio"
    )
    assert vista == {k: (esperado[k], propio[k]) for k in esperado}


def test_una_afirmacion_retirada_sale_de_la_lectura(conjunto: Any, settings: Any) -> None:
    _importar_dos_semanas(conjunto, settings)
    Afirmacion.objects.filter(afirmacion_id="lote_001-004").update(vigente=False)
    refrescar_lectura(["lectura.discurso_semana"])
    with connection.cursor() as cur:
        cur.execute("SELECT coalesce(sum(afirmaciones), 0) FROM lectura.discurso_semana")
        (total,) = cur.fetchone()
    assert total == Afirmacion.objects.filter(vigente=True).count()


# --- marcas de revisión (RT-05)


def _marca(campana: Any, clave: str = "lote_001-001") -> MarcaRevision:
    return MarcaRevision.objects.create(
        campana=campana,
        tipo_id="posible_desinformacion",
        motivo_id="dato_contradicho",
        objeto_tipo="afirmacion",
        objeto_clave=clave,
        nota="El dato no coincide con la fuente oficial.",
    )


def test_una_campana_no_ve_ni_escribe_las_marcas_de_otra(
    crear_campana: Any, operador: tuple[Any, Any]
) -> None:
    usuario = operador[0]
    a = crear_campana("Campaña A", miembros=(usuario,))
    b = crear_campana("Campaña B", anio=2030, miembros=(usuario,))
    with seguridad.con_contexto(usuario.pk, [a.pk]):
        _marca(a)
        assert MarcaRevision.objects.count() == 1
    with seguridad.con_contexto(usuario.pk, [b.pk]):
        assert MarcaRevision.objects.count() == 0
        with pytest.raises(Exception, match="row-level security"), transaction.atomic():
            _marca(a, "lote_001-002")
    with seguridad.con_contexto(usuario.pk, [a.pk]):
        assert MarcaRevision.objects.get().estado_id == "marcada"


def test_la_marca_no_se_repite_y_su_objeto_es_de_la_lista(
    crear_campana: Any, operador: tuple[Any, Any]
) -> None:
    usuario = operador[0]
    a = crear_campana("Campaña A", miembros=(usuario,))
    with seguridad.con_contexto(usuario.pk, [a.pk]):
        _marca(a)
        with pytest.raises(IntegrityError), transaction.atomic():
            _marca(a)
        with pytest.raises(IntegrityError), transaction.atomic():
            MarcaRevision.objects.create(
                campana=a,
                tipo_id="posible_desinformacion",
                motivo_id="otro",
                objeto_tipo="persona",
                objeto_clave="x",
            )
        with pytest.raises(IntegrityError), transaction.atomic():
            MarcaRevision.objects.create(
                campana=a, tipo_id="posible_desinformacion", motivo_id="otro", objeto_tipo="afirmacion",
                objeto_clave="lote_001-003", nota="x" * 1001,
            )  # fmt: skip


# --- anuncios políticos y sectores


def _anuncio(version_id: int, **cambios: Any) -> AnuncioPolitico:
    datos: dict[str, Any] = {
        "anuncio_id": "123456789",
        "actor": Actor.objects.get(clave="actor_b"),
        "anunciante": "Página de B",
        "fecha_inicio": date(2026, 10, 1),
        "fecha_fin": date(2026, 10, 15),
        "gasto_minimo": 1000,
        "gasto_maximo": 4999,
        "resumen": "Invita a un evento sobre el campo.",
        "url_biblioteca": "https://www.facebook.com/ads/library/?id=123456789",
        "capturado_en": date(2026, 10, 20),
        "version_id": version_id,
        **cambios,
    }
    return AnuncioPolitico.objects.create(**datos)


@pytest.mark.parametrize(
    "malo",
    [
        {"fecha_fin": date(2026, 9, 30)},
        {"gasto_minimo": 5000},
        {"gasto_minimo": -1},
        {"url_biblioteca": "http://www.facebook.com/ads/library/?id=1"},
        {"resumen": ""},
    ],
)
def test_el_anuncio_se_valida_en_la_base(conjunto: Any, settings: Any, malo: dict[str, Any]) -> None:
    v = _importar_dos_semanas(conjunto, settings)
    with pytest.raises(IntegrityError), transaction.atomic():
        _anuncio(v, **malo)


def test_un_anuncio_valido_activo_y_sin_gasto_publicado(conjunto: Any, settings: Any) -> None:
    v = _importar_dos_semanas(conjunto, settings)
    a = _anuncio(
        v, fecha_fin=None, gasto_minimo=None, gasto_maximo=None, tema=TemaDiscurso.objects.get(clave="campo")
    )
    a.plataformas.create(plataforma_id="facebook")
    a.plataformas.create(plataforma_id="instagram")
    assert sorted(a.plataformas.values_list("plataforma_id", flat=True)) == ["facebook", "instagram"]
    with pytest.raises(IntegrityError), transaction.atomic():
        a.plataformas.create(plataforma_id="facebook")


def test_un_sector_una_vez_por_afirmacion(conjunto: Any, settings: Any) -> None:
    _importar_dos_semanas(conjunto, settings)
    sector = Sector.objects.create(clave="productores", nombre="Productores del campo")
    af = Afirmacion.objects.get(afirmacion_id="lote_001-004")
    AfirmacionSector.objects.create(afirmacion=af, sector=sector)
    with pytest.raises(IntegrityError), transaction.atomic():
        AfirmacionSector.objects.create(afirmacion=af, sector=sector)


# --- con el paquete real: la lectura reproduce «Temas por actor» de validacion.md

PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")
VALIDACION = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe")) / "datos" / "veta" / "validacion.md"


@pytest.mark.skipif(
    not PAQUETE or not Path(PAQUETE).is_file() or not VALIDACION.is_file(),
    reason="sin VETA_PAQUETE_DISCURSO o sin VETA_PROTOTIPO",
)
def test_con_el_paquete_real_la_lectura_reproduce_temas_por_actor(conjunto: Any, settings: Any) -> None:
    origen = Path(str(PAQUETE))
    datos = origen.read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    v = base.Version.objects.create(
        conjunto=conjunto, sha256=sha, ruta=destino.name, nombre_original=origen.name, bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z", mecanismo_usado_id="M-08", obtenido_por="sistema",
        estado_id="recibida", ficha={},
    )  # fmt: skip
    assert base.importar_ok(v.pk).estado == "completa"
    refrescar_lectura(["lectura.discurso_semana"])
    cuerpo = VALIDACION.read_text(encoding="utf-8").split("## Temas por actor (afirmaciones)", 1)[1]
    control = {
        linea[2:].split(": ", 1)[0]: ast.literal_eval(linea[2:].split(": ", 1)[1])
        for linea in cuerpo.split("\n## ", 1)[0].splitlines()
        if linea.startswith("- ")
    }
    with connection.cursor() as cur:
        cur.execute(
            "SELECT tema_clave, actor_clave, sum(afirmaciones) FROM lectura.discurso_semana GROUP BY 1, 2"
        )
        filas = cur.fetchall()
    vista: dict[str, dict[str, int]] = {}
    for tema, actor, n in filas:
        vista.setdefault(tema, {})[actor] = int(n)
    assert control and vista == control
