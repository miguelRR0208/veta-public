"""Unidad: lectura de eventos y visitas de gira, con un lector falso (patrón de ADR-039)."""

from collections.abc import Collection
from datetime import date

import pytest

from veta.gira.aplicacion import lectura
from veta.gira.aplicacion.lectura import ClaveNoValida, NoEncontrado
from veta.gira.puertos.lectura import EventoLeido, Ubicacion, VisitasActor, VisitasMunicipio


class Falso:
    def __init__(self) -> None:
        self.pedidos: list[Collection[str]] = []

    def ubicar(self, ids: Collection[str]) -> list[Ubicacion]:
        self.pedidos.append(ids)
        return [Ubicacion("evento", 1, "ev-1"), Ubicacion("evento", 2, "ev-2")]

    def evento(self, evento_id: str) -> EventoLeido | None:
        return None

    def visitas_municipio(self, cvegeo: str) -> VisitasMunicipio:
        return VisitasMunicipio(cvegeo, 0, 0, 0, None, None)

    def visitas_actor(self, actor: str, desde: date | None, hasta: date | None) -> VisitasActor:
        return VisitasActor(actor, 0, (), 0, None, None)


def test_ubicar_agrupa_por_id() -> None:
    r = lectura.ubicar_evidencia({"ev-1", "ev-2"}, lector=Falso())
    assert {k: [u.referencia_id for u in v] for k, v in r.items()} == {"ev-1": [1], "ev-2": [2]}


def test_ubicar_sin_ids_no_consulta_nada() -> None:
    f = Falso()
    assert lectura.ubicar_evidencia([], lector=f) == {}
    assert f.pedidos == []


def test_un_evento_que_no_existe_se_dice() -> None:
    with pytest.raises(NoEncontrado, match="ev-9"):
        lectura.leer_evento("ev-9", lector=Falso())


def test_las_visitas_de_un_municipio_exigen_una_clave_de_cinco_digitos() -> None:
    assert lectura.visitas_del_municipio("32010", lector=Falso()).cvegeo == "32010"
    for mala in ("32", "3201x", "320101", ""):
        with pytest.raises(ClaveNoValida):
            lectura.visitas_del_municipio(mala, lector=Falso())


def test_sin_lector_configurado_se_avisa_con_claridad(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lectura, "_lector", None)
    with pytest.raises(RuntimeError, match="sin configurar"):
        lectura.leer_evento("ev-1")


def test_las_visitas_de_un_actor_exigen_su_clave_y_un_periodo_en_orden() -> None:
    assert lectura.visitas_del_actor("actor_b", lector=Falso()).actor == "actor_b"
    for mala in ("Actor B", "", "1actor", "actor-b"):
        with pytest.raises(ClaveNoValida):
            lectura.visitas_del_actor(mala, lector=Falso())
    with pytest.raises(ClaveNoValida, match="antes de empezar"):
        lectura.visitas_del_actor("actor_b", date(2026, 10, 9), date(2026, 10, 1), lector=Falso())
