"""Unidad: representación de los modelos y validaciones de semillas que ocurren antes de tocar la base."""

from pathlib import Path

import pytest

from veta.plataforma.adaptadores.orm.campana import Campana, Miembro
from veta.plataforma.adaptadores.orm.catalogos import DomCargo
from veta.plataforma.adaptadores.orm.semillas import cargar_dominios


def test_str_de_catalogo_es_su_nombre() -> None:
    assert str(DomCargo(clave="gubernatura", nombre="Gubernatura")) == "Gubernatura"


def test_str_de_campana_es_su_nombre() -> None:
    assert str(Campana(nombre="Campaña A")) == "Campaña A"


def test_str_de_miembro_muestra_usuario_y_campana_sin_datos_personales() -> None:
    assert str(Miembro(campana_id=3, usuario_id=8)) == "8 en 3"


def test_semillas_rechazan_un_catalogo_sin_modelo(tmp_path: Path) -> None:
    ruta = tmp_path / "dominios.csv"
    ruta.write_text("catalogo,clave,nombre,orden\ndom_inexistente,x,X,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dom_inexistente"):
        cargar_dominios(ruta)


def test_str_de_bitacora_muestra_accion_y_objeto_sin_detalle() -> None:
    from veta.plataforma.adaptadores.orm.operacion import BitacoraOrm

    fila = BitacoraOrm(accion_id="cambio", objeto_tipo="campana", objeto_id=3, detalle={"x": "secreto"})
    assert str(fila) == "cambio campana:3"
    assert str(BitacoraOrm(accion_id="acceso")) == "acceso"


def test_str_de_outbox_muestra_evento_y_clave() -> None:
    from veta.plataforma.adaptadores.orm.operacion import OutboxOrm

    assert str(OutboxOrm(evento="fuente.version_cargada", clave_idempotencia="sha:1")) == (
        "fuente.version_cargada [sha:1]"
    )
