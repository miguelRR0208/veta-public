"""E8, sesión 1: el saldo calculado coincide con los saldos de control de `validacion.md` del prototipo
(criterio de aceptación de E8). Usa los datos reales de `recoleccion/`, que nunca entran al repositorio: se
conecta la carpeta de solo lectura al correr la prueba (`docker compose run -v .../recoleccion:/prototipo:ro
-e VETA_PROTOTIPO=/prototipo`). Sin ella, se omite.
"""

import csv
import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

from veta.entorno.dominio import encuestas as e

VETA = Path(os.environ.get("VETA_PROTOTIPO", "/no-existe")) / "datos" / "veta"

pytestmark = pytest.mark.skipif(
    not (VETA / "validacion.md").is_file(), reason="VETA_PROTOTIPO no apunta a recoleccion/"
)

_CONTROL = re.compile(r"^- (\S+) · (\S+): ([+-]?\d+(?:\.\d+)?)$")


def _control() -> dict[tuple[str, str], Decimal]:
    texto = (VETA / "validacion.md").read_text(encoding="utf-8")
    seccion = texto.split("## Saldo de opinión calculado", 1)[1].split("\n## ", 1)[0]
    return {(m[1], m[2]): Decimal(m[3]) for linea in seccion.splitlines() if (m := _CONTROL.match(linea))}


def _resultados() -> list[e.Resultado]:
    with (VETA / "encuestas_resultados.csv").open(encoding="utf-8-sig", newline="") as f:
        return [
            e.Resultado(
                r["encuesta_id"], r["escenario"], r["actor_o_partido"], r["metrica"], Decimal(r["valor"])
            )
            for r in csv.DictReader(f)
        ]


def test_saldo_calculado_coincide_con_el_control_del_prototipo() -> None:
    control = _control()
    assert control, "validacion.md no trae la sección de saldos de control"
    calculados = {(s.encuesta, s.actor): s.valor for s in e.saldos(_resultados()) if s.origen == "calculado"}
    assert calculados == control


def test_saldo_publicado_solo_donde_no_hay_desglose() -> None:
    rs = _resultados()
    con_desglose = {(r.encuesta, r.escenario, r.actor) for r in rs if r.metrica == e.BUENA} & {
        (r.encuesta, r.escenario, r.actor) for r in rs if r.metrica == e.MALA
    }
    publicados = {(s.encuesta, s.escenario, s.actor) for s in e.saldos(rs) if s.origen == "publicado"}
    esperados = {
        (r.encuesta, r.escenario, r.actor) for r in rs if r.metrica == e.SALDO_PUBLICADO
    } - con_desglose
    assert publicados == esperados
