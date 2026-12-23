"""E8, sesión 1: la vista `lectura.serie_encuesta` calcula el saldo igual que el dominio, el paquete no
pisa el estado que fijó VETA y una trayectoria verificada necesita su fuente oficial."""

import hashlib
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection

from veta.entorno.adaptadores.orm.discurso import CifraCitada, Encuesta, Trayectoria
from veta.entorno.adaptadores.orm.lectura import refrescar_lectura
from veta.entorno.dominio import encuestas as e
from veta.entorno.tests.integracion import test_importacion_discurso as base

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return base.Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _r(i: int, escenario: str, actor: str, metrica: str, valor: str) -> dict[str, str]:
    return {
        "resultado_id": f"res_e8_{i}",
        "encuesta_id": base.ENCUESTA["encuesta_id"],
        "escenario": escenario,
        "actor_o_partido": actor,
        "metrica": metrica,
        "valor": valor,
        "nota": "",
    }


OPINION = [
    _r(1, "evaluacion", "actor_a", "opinion_buena", "62"),
    _r(2, "evaluacion", "actor_a", "opinion_mala", "14"),
    _r(3, "evaluacion", "actor_a", "conocimiento", "28"),
    _r(4, "opinion", "actor_b", "saldo_publicado", "15"),
]


def test_la_vista_trae_el_saldo_que_calcula_el_dominio(conjunto: Any, settings: Any) -> None:
    filas = [*base.RESULTADOS, *OPINION]
    base._importar(conjunto, settings, encuestas_resultados=filas)
    refrescar_lectura(["lectura.serie_encuesta"])
    with connection.cursor() as cur:
        cur.execute(
            "SELECT encuesta_clave, escenario, actor_clave, valor, origen, tipo_fecha, grupo "
            "FROM lectura.serie_encuesta WHERE metrica = 'saldo' ORDER BY 1, 2, 3"
        )
        vista = cur.fetchall()
        cur.execute("SELECT count(*) FROM lectura.serie_encuesta WHERE metrica = 'saldo_publicado'")
        assert cur.fetchone() == (0,)
    resultados = [
        e.Resultado(f["encuesta_id"], f["escenario"], f["actor_o_partido"], f["metrica"], Decimal(f["valor"]))
        for f in filas
    ]
    esperados = [(s.encuesta, s.escenario, s.actor, s.valor, s.origen) for s in e.saldos(resultados)]
    assert [tuple(v[:5]) for v in vista] == esperados
    assert {(v[5], v[6]) for v in vista} == {("levantamiento", "opinion")}


def test_por_omision_el_estado_viene_del_paquete(conjunto: Any, settings: Any) -> None:
    base._importar(conjunto, settings)
    assert CifraCitada.objects.get().estado_origen_id == "paquete"
    assert Encuesta.objects.get().coincide_medio_id == "por_verificar"
    assert Trayectoria.objects.get().estado_verificacion_id == "verificado"


def test_el_paquete_no_pisa_el_estado_que_fijo_veta(conjunto: Any, settings: Any) -> None:
    base._importar(conjunto, settings)
    oficial = Decimal(11)
    CifraCitada.objects.update(estado_id="coincide", estado_origen_id="calculado", valor_oficial=oficial)
    miembros = base._miembros(cifras_citadas=[{**base.CIFRA, "notas": "corregida"}])
    base.importar_ok(base._version(conjunto, settings, miembros))
    c = CifraCitada.objects.get()
    assert (c.estado_id, c.valor_oficial, c.notas) == ("coincide", oficial, "corregida")


def test_trayectoria_verificada_sin_fuente_oficial_se_rechaza(conjunto: Any, settings: Any) -> None:
    base._importar(conjunto, settings)
    Trayectoria.objects.update(estado_verificacion_id="por_verificar_fuente", fuente_oficial_url=None)
    with pytest.raises(IntegrityError):
        Trayectoria.objects.update(estado_verificacion_id="verificado")


# --- con los datos reales: el paquete del prototipo y el control de saldos de su `validacion.md`

PAQUETE = os.environ.get("VETA_PAQUETE_DISCURSO")
VALIDACION = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe")) / "datos" / "veta" / "validacion.md"


@pytest.mark.skipif(
    not PAQUETE or not Path(PAQUETE).is_file() or not VALIDACION.is_file(),
    reason="sin VETA_PAQUETE_DISCURSO o sin VETA_PROTOTIPO",
)
def test_con_el_paquete_real_el_saldo_de_la_vista_coincide_con_el_control(
    conjunto: Any, settings: Any
) -> None:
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
    refrescar_lectura(["lectura.serie_encuesta"])
    seccion = VALIDACION.read_text(encoding="utf-8").split("## Saldo de opinión calculado", 1)[1]
    seccion = seccion.split("\n## ", 1)[0]
    patron = re.compile(r"^- (\S+) · (\S+): ([+-]?\d+(?:\.\d+)?)$")
    control = {(m[1], m[2]): Decimal(m[3]) for linea in seccion.splitlines() if (m := patron.match(linea))}
    with connection.cursor() as cur:
        cur.execute(
            "SELECT encuesta_clave, actor_clave, valor FROM lectura.serie_encuesta "
            "WHERE metrica = 'saldo' AND origen = 'calculado'"
        )
        vista = {(a, b): valor for a, b, valor in cur.fetchall()}
    assert control and vista == control
