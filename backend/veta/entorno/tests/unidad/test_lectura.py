"""Unidad: reglas del modo lectura (9 dic 2026). Datos sintéticos; los esperados salen de los datos."""

from datetime import date
from decimal import Decimal

from veta.entorno.aplicacion import conversacion as conv
from veta.entorno.aplicacion import lectura as lec
from veta.entorno.aplicacion.consultas_verificacion import CifraConFuente
from veta.entorno.dominio import conversacion as c
from veta.entorno.puertos.consultas_verificacion import CifraLeida
from veta.entorno.puertos.conversacion import DetalleMencion

DIA = date(2026, 11, 2)


def _d(clave: str, tipo: str = "vision", forma: str = "parafrasis", dias: int = 0) -> DetalleMencion:
    return DetalleMencion(
        clave, "actor_a", tipo, "agua", forma, f"texto {clave}", "§1", "verificado", "d-1", "T", "Medio",
        False, "https://x.mx", date.fromordinal(DIA.toordinal() + dias),
    )  # fmt: skip


def test_la_frase_con_sustancia_va_primero_luego_la_cita_directa_y_lo_reciente() -> None:
    frases = [
        _d("vision-directa", forma="cita_directa", dias=5),
        _d("dato", "dato_citado"),
        _d("ataque", "ataque", "cita_directa"),
    ]
    assert [f.clave for f in lec.con_sustancia(frases)] == ["ataque", "dato", "vision-directa"]


def _cifra(
    cid: str, af: str, dato: str, valor: str, estado: str = "inconsistente_consigo_mismo", **cotejo: object
) -> CifraConFuente:
    x = CifraLeida(
        cid, af, "d-1", DIA, "https://x.mx", False, dato, Decimal(valor), None, "empleos", None, None, None,
        estado, "paquete", None, None, None, None, dict(cotejo),
    )  # fmt: skip
    return CifraConFuente(x, ())


def test_las_versiones_se_agrupan_por_el_dato_y_por_las_ligas_del_cotejo() -> None:
    cifras = [
        _cifra("1", "a1", "empleos_perdidos", "4000"),
        _cifra("2", "a2", "empleos_perdidos", "2500"),
        _cifra("3", "a3", "otra_clave", "4100", inconsistente_con=["1"]),  # ligada por el cotejo
        _cifra("4", "a4", "colaboradores", "200"),
        _cifra("5", "a5", "colaboradores", "200"),  # el mismo valor dos veces: no son versiones distintas
        _cifra("6", "a6", "otro", "9", estado="coincide"),
    ]
    datos = lec.versiones_de_datos(cifras, {})
    assert [(d.clave, d.valores_distintos, len(d.versiones)) for d in datos] == [("empleos_perdidos", 3, 3)]


def _temas() -> conv.Temas:
    celda = lambda afirm, props, concrecion=None: c.Celda(afirm, afirm, 0, props, (), concrecion)  # noqa: E731
    fila = lambda tema, celdas, excluido=False: conv.FilaTema(tema, tema.title(), True, excluido, (), celdas)  # noqa: E731
    return conv.Temas(
        conv.Periodo(DIA, DIA), "actor_a", ("actor_a", "actor_b"),
        (
            fila("agua", {"actor_a": celda(3, 0), "actor_b": celda(2, 1, "propuesta")}),
            fila("campo", {"actor_a": celda(5, 2, "propuesta"), "actor_b": celda(1, 0)}),
            fila("salud", {"actor_a": celda(1, 1, "idea_general"), "actor_b": celda(1, 1, "propuesta")}),
            fila("alianza_politica", {"actor_b": celda(4, 1, "propuesta")}, excluido=True),
        ),
        (), c.Comparabilidad(True, (), ""), 3,
    )  # fmt: skip


def test_temas_donde_le_ganan_la_propuesta_y_los_que_solo_el_propone_sin_los_excluidos() -> None:
    te_ganan, solo = lec.temas_de_propuesta(_temas(), "actor_a")
    assert [(t.tema, t.quienes) for t in te_ganan] == [("agua", (("actor_b", "propuesta"),))]
    assert [t.tema for t in solo] == ["campo"]
