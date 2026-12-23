"""Integración (PostGIS real): la opción «recibir los hallazgos del paquete» de una campaña (4 nov).

Cuando llega un paquete de discurso, sus hallazgos entran solos, en borrador, a las campañas del usuario que
lo trajo que tengan la opción activada. La consulta respeta la seguridad por fila: un usuario solo ve las
campañas de las que es miembro activo. Los hallazgos son una interpretación y no todas los quieren.
"""

from typing import Any

import pytest

from veta.plataforma.adaptadores.admin.panel import FormularioCampana
from veta.plataforma.adaptadores.orm.campana import Miembro
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad
from veta.plataforma.aplicacion.destinos import campanas_que_reciben_hallazgos

pytestmark = pytest.mark.django_db(transaction=True)


def test_por_defecto_una_campana_no_recibe_hallazgos(crear_campana: Any) -> None:
    assert crear_campana("A").recibe_hallazgos_del_paquete is False


def test_devuelve_solo_las_campanas_activas_del_usuario_con_la_opcion(
    crear_campana: Any, crear_usuario: Any
) -> None:
    yo, otro = crear_usuario("yo"), crear_usuario("otro")
    con_opcion = crear_campana("Con opción", miembros=(yo,), recibe_hallazgos_del_paquete=True)
    crear_campana("Sin opción", anio=2028, miembros=(yo,))
    crear_campana("Ajena", anio=2029, miembros=(otro,), recibe_hallazgos_del_paquete=True)
    crear_campana(
        "Cerrada", anio=2030, miembros=(yo,), recibe_hallazgos_del_paquete=True, estado_id="cerrada"
    )

    assert campanas_que_reciben_hallazgos(yo.pk) == [con_opcion.pk]


def test_un_miembro_dado_de_baja_ya_no_recibe(crear_campana: Any, crear_usuario: Any) -> None:
    yo = crear_usuario("yo")
    campana = crear_campana("A", miembros=(yo,), recibe_hallazgos_del_paquete=True)
    with contexto_seguridad(None, [campana.pk]):
        Miembro.objects.filter(campana=campana, usuario=yo).update(activo=False)
    assert campanas_que_reciben_hallazgos(yo.pk) == []


def test_sin_campanas_devuelve_una_lista_vacia(crear_usuario: Any, catalogos: None) -> None:
    assert campanas_que_reciben_hallazgos(crear_usuario("solo").pk) == []


def test_el_formulario_del_panel_muestra_la_opcion_al_editar_y_no_al_crear(crear_campana: Any) -> None:
    campana = crear_campana("A")
    assert "recibe_hallazgos_del_paquete" in FormularioCampana(instance=campana).fields
    assert "recibe_hallazgos_del_paquete" not in FormularioCampana().fields
