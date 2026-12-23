"""Unidad: datos de la sesión (GET /api/sesion) con un lector falso."""

from veta.plataforma.aplicacion.sesion import datos_de_sesion
from veta.plataforma.dominio.campana import ResumenCampana

A = ResumenCampana(
    id=1, nombre="Campaña A", cargo="gubernatura", cve_ent="32", anio=2027, etapa="campana", estado="activa"
)
B = ResumenCampana(
    id=2, nombre="Bandera B", cargo="gubernatura", cve_ent="32", anio=2033, etapa="campana", estado="cerrada"
)


class LectorFalso:
    def __init__(self, campanas: list[ResumenCampana]) -> None:
        self.campanas = campanas
        self.pedidas: list[int] = []

    def campanas_de(self, usuario_id: int) -> list[ResumenCampana]:
        self.pedidas.append(usuario_id)
        return list(self.campanas)


def test_lista_las_campanas_del_usuario_ordenadas_por_nombre_y_marca_la_activa() -> None:
    lector = LectorFalso([A, B])
    datos = datos_de_sesion(usuario_id=7, nombre_usuario="operador", campana_activa_id=1, lector=lector)
    assert lector.pedidas == [7]
    assert datos.usuario_id == 7
    assert datos.nombre_usuario == "operador"
    assert [c.id for c in datos.campanas] == [2, 1]
    assert datos.campana_activa == A


def test_sin_campana_activa() -> None:
    datos = datos_de_sesion(
        usuario_id=7, nombre_usuario="operador", campana_activa_id=None, lector=LectorFalso([A])
    )
    assert datos.campana_activa is None


def test_la_activa_debe_estar_entre_las_del_usuario() -> None:
    datos = datos_de_sesion(
        usuario_id=7, nombre_usuario="operador", campana_activa_id=99, lector=LectorFalso([A])
    )
    assert datos.campana_activa is None
