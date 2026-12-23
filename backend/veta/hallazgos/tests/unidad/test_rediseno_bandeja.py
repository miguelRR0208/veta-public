"""Rediseño de la bandeja (8 dic 2026, decisiones del usuario): datos de la tarjeta por regla, lo confirmado
conserva su estado, devolver a borradores (C-40) y la vigilancia de los hallazgos sin regla."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from veta.hallazgos.aplicacion.vigilancia import AVISO_ATENCION, vigilar
from veta.hallazgos.dominio.conversacion import AtaqueDiscurso, ataques_nuevos
from veta.hallazgos.dominio.hallazgo import (
    BORRADOR,
    REVISADO,
    HallazgoCaducado,
    HallazgoInvalido,
    Vigente,
    conciliar,
    devolver,
    exportable,
)
from veta.hallazgos.dominio.motor import (
    Antecedente,
    CifraDiscurso,
    Contendiente,
    DiferenciaEncuesta,
    Discurso,
    TemaDiscurso,
    extremos,
)
from veta.hallazgos.dominio.vigilancia import (
    EVIDENCIA_RETIRADA,
    INFORMACION_NUEVA,
    Marca,
    Referencia,
    Vigilado,
    decidir,
)
from veta.hallazgos.tests.unidad.test_e9_temas_y_contrastes import _af, _correr, _prop
from veta.hallazgos.tests.unidad.test_motor_aplicacion import VALORES
from veta.plataforma.aplicacion import operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso

HOY = date(2026, 11, 11)
AHORA = datetime(2026, 12, 8, 4, 30, tzinfo=UTC)
CHEMA = Contendiente(1, "Actor A", es_candidato=True)
RIVAL = Contendiente(2, "Actor B", es_candidato=False)
MINERIA = TemaDiscurso(10, "mineria", "Minería", con_ambito=True)


# --- datos de la tarjeta


def test_el_extremo_guarda_sus_municipios_como_lista_y_numeros() -> None:
    [primeros, ultimos] = extremos(VALORES, lugares=1, hoy=HOY, dias=30)
    assert primeros.datos["municipios"] == [
        {"cvegeo": "32001", "municipio": "Municipio 1", "valor": 90, "lugar": 1}
    ]
    assert (primeros.datos["lado"], primeros.datos["total"], primeros.datos["estatal"]) == (
        "primeros",
        3,
        None,
    )
    assert ultimos.datos["municipios"][0]["cvegeo"] == "32003"


def test_tema_disputado_guarda_la_primera_fecha_de_cada_actor_con_toda_la_historia() -> None:
    """La trayectoria (2013) llega antes que la propuesta del rival (2026): «quién llegó primero»."""
    d = Discurso(
        contendientes=(CHEMA, RIVAL),
        temas=(MINERIA,),
        afirmaciones=(_af(1, 1, 10, tipo="propuesta"), _af(2, 2, 10, tipo="propuesta")),
        propuestas=(_prop(3, 2, 10, "propuesta"),),
        cifras=(),
        antecedentes=(Antecedente(1, 10, date(2013, 3, 12), "t-lxii-ini-20130312-6"),),
    )
    h = _correr(d)["tema_disputado:mineria"]
    actores = {a["nombre"]: a for a in h.datos["actores"]}
    assert actores["Actor A"]["primera"] == "2013-03-12"
    assert actores["Actor A"]["primera_origen"] == "trayectoria"
    assert actores["Actor A"]["primera_clave"] == "t-lxii-ini-20130312-6"
    assert actores["Actor B"]["primera_origen"] in {"propuesta", "afirmacion"}
    assert all(a["propone"] and a["habla"] for a in actores.values())


def test_sin_fecha_la_linea_de_tiempo_no_marca_a_nadie() -> None:
    d = Discurso((CHEMA, RIVAL), (MINERIA,), (_af(1, 1, 10),), (), ())
    h = _correr(d)["tema_exclusivo:mineria"]
    assert [a["primera"] for a in h.datos["actores"]] == [None, None]
    assert [a["habla"] for a in h.datos["actores"]] == [True, False]


def test_la_inconsistencia_guarda_sus_cifras_como_lista() -> None:
    cifras = tuple(
        CifraDiscurso(
            n,
            f"cif-00{n}",
            1,
            "empleos",
            Decimal(v),
            None,
            "empleos",
            None,
            None,
            "inconsistente_consigo_mismo",
            f,
            verificada=False,
        )
        for n, v, f in ((1, "36000", date(2026, 2, 18)), (2, "32000", date(2026, 10, 20)))
    )
    d = Discurso((CHEMA, RIVAL), (), (), (), cifras)
    h = _correr(d)["inconsistencia:1:empleos"]
    assert [(c["clave"], c["valor"], c["fecha"]) for c in h.datos["cifras"]] == [
        ("cif-001", 36000, "2026-02-18"),
        ("cif-002", 32000, "2026-10-20"),
    ]
    assert h.datos["consigo_mismo"] is True


def test_candidato_contra_partido_guarda_cada_comparacion() -> None:
    x = DiferenciaEncuesta(
        5, "enc_x", "Casa X", date(2026, 11, 3), Decimal("3"), False, "Cuatro perfiles", 1, "intencion_bruta",
        Decimal("25.8"), "PRI", "Cuatro perfiles", Decimal("12.5"), Decimal("13.3"), "partido", True,
    )  # fmt: skip
    d = Discurso((CHEMA, RIVAL), (), (), (), (), diferencias=(x,))
    h = _correr(d)["candidato_contra_partido:1:enc_x:mas"]
    [c] = h.datos["comparaciones"]
    assert (c["casa"], c["candidato"], c["valor_partido"], c["margen"]) == ("Casa X", 25.8, 12.5, 3)


def test_el_ataque_nuevo_guarda_la_fecha_del_ataque_anterior() -> None:
    def ataque(n: int, f: date) -> AtaqueDiscurso:
        return AtaqueDiscurso(n, f"a-{n}", 1, "morena", "Morena", f, medio_propio=False, verificada=True)

    hs = ataques_nuevos(
        [ataque(1, date(2026, 5, 1)), ataque(2, date(2026, 10, 1))],
        nombres={1: "Actor A"},
        datos_desde={1: date(2026, 1, 1)},
        desde=date(2026, 9, 1),
        hoy=HOY,
        dias_ventana=90,
        dias=30,
    )
    [h] = hs
    assert (h.datos["fecha"], h.datos["ataque_anterior"], h.datos["completo"]) == (
        "2026-10-01",
        "2026-05-01",
        True,
    )


def test_los_datos_no_cambian_la_huella() -> None:
    [a, _] = extremos(VALORES, lugares=1, hoy=HOY, dias=30)
    assert replace(a, datos={}).huella == a.huella


# --- conciliación: lo confirmado conserva su estado


def test_lo_que_la_regla_confirma_se_pone_al_dia_sin_crear_ni_caducar() -> None:
    [a, b] = extremos(VALORES, lugares=1, hoy=HOY, dias=30)
    ultimos = {
        a.clave_regla: Vigente(1, a.huella, REVISADO, caducado=False),
        b.clave_regla: Vigente(2, "x", BORRADOR, False),
    }
    plan = conciliar(ultimos, [a, b], ["extremo_estatal"])
    assert [i for i, _ in plan.confirmar] == [1]
    assert [r for _, r in plan.crear] == [2] and plan.caducar == ((2, "reemplazado"),)


# --- C-40: devolver a borradores y exportar


def test_devolver_regresa_a_borradores_lo_revisado_o_descartado() -> None:
    assert devolver(REVISADO) == BORRADOR
    assert devolver("descartado") == BORRADOR
    with pytest.raises(HallazgoInvalido):
        devolver(BORRADOR)
    with pytest.raises(HallazgoCaducado):
        devolver(REVISADO, caducado=True)


def test_con_marca_de_atencion_no_se_exporta() -> None:
    assert exportable(REVISADO, caducado=False)
    assert not exportable(REVISADO, caducado=False, atencion=INFORMACION_NUEVA)
    assert not exportable(BORRADOR, caducado=False)


# --- vigilancia


def _vigilado(**cambios: object) -> Vigilado:
    base: dict[str, object] = {
        "id": 7, "creado_en": AHORA - timedelta(days=30), "revisado_en": None, "atencion": None,
        "actores": (1,), "temas": (10,),
    }  # fmt: skip
    base.update(cambios)
    return Vigilado(**base)  # type: ignore[arg-type]


NUEVA = Referencia("afirmacion", 99, "lote_009-001")
RETIRADA = Referencia("propuesta", 5, "prop-chema-18")


def test_informacion_nueva_de_su_actor_y_tema_lo_marca() -> None:
    m = decidir(_vigilado(), nuevas=[NUEVA], retiradas=[])
    assert m == Marca(7, INFORMACION_NUEVA, (NUEVA,), 1)


def test_sin_tema_no_se_vigila_por_informacion_nueva() -> None:
    assert decidir(_vigilado(temas=()), nuevas=[NUEVA], retiradas=[]) is None


def test_la_evidencia_retirada_pesa_mas_y_la_marca_no_se_repite() -> None:
    m = decidir(_vigilado(), nuevas=[NUEVA], retiradas=[RETIRADA])
    assert m is not None and m.atencion == EVIDENCIA_RETIRADA
    assert decidir(_vigilado(atencion=INFORMACION_NUEVA), nuevas=[NUEVA], retiradas=[]) is None
    assert decidir(_vigilado(atencion=INFORMACION_NUEVA), nuevas=[], retiradas=[RETIRADA]) is not None
    assert decidir(_vigilado(atencion=EVIDENCIA_RETIRADA), nuevas=[], retiradas=[RETIRADA]) is None


def test_lo_nuevo_se_cuenta_desde_la_ultima_revision() -> None:
    revisado = AHORA - timedelta(days=2)
    assert _vigilado(revisado_en=revisado).desde == revisado
    assert _vigilado().desde == AHORA - timedelta(days=30)


class RepoVigilanciaFalso:
    def __init__(self) -> None:
        self.hallazgos = [_vigilado(), _vigilado(id=8, temas=()), _vigilado(id=9)]
        self.marcadas: list[Marca] = []

    def vigilados(self, campana_id: int) -> list[Vigilado]:
        return self.hallazgos

    def novedades(self, h: Vigilado) -> list[Referencia]:
        return [NUEVA] if h.id in (7, 8) else []

    def retiradas(self, campana_id: int, hallazgo_id: int) -> list[Referencia]:
        return [RETIRADA] if hallazgo_id == 9 else []

    def marcar(self, campana_id: int, marca: Marca, ahora: datetime) -> None:
        self.marcadas.append(marca)


@pytest.fixture
def servicios() -> Iterator[tuple[BitacoraFalsa, AvisosFalsos]]:
    anteriores = operacion.servicios_actuales()
    bitacora, avisos = BitacoraFalsa(), AvisosFalsos()
    operacion.configurar(outbox=OutboxFalso(), bitacora=bitacora, avisos=avisos)
    yield bitacora, avisos
    operacion.restaurar(anteriores)


def test_vigilar_marca_deja_bitacora_y_un_solo_aviso(servicios: tuple[BitacoraFalsa, AvisosFalsos]) -> None:
    bitacora, avisos = servicios
    repo = RepoVigilanciaFalso()
    marcas = vigilar(1, repo=repo, ahora=AHORA)
    assert [(m.hallazgo_id, m.atencion) for m in marcas] == [(7, INFORMACION_NUEVA), (9, EVIDENCIA_RETIRADA)]
    assert repo.marcadas == marcas and len(bitacora.entradas) == 1
    [aviso] = avisos.emitidos
    assert aviso[0] == AVISO_ATENCION and "2 hallazgos" in aviso[1]


def test_vigilar_sin_novedades_no_deja_rastro(servicios: tuple[BitacoraFalsa, AvisosFalsos]) -> None:
    bitacora, avisos = servicios
    repo = RepoVigilanciaFalso()
    repo.hallazgos = [_vigilado(id=11)]
    repo.novedades = lambda h: []  # type: ignore[method-assign]
    assert vigilar(1, repo=repo, ahora=AHORA) == []
    assert not bitacora.entradas and not avisos.emitidos


def test_una_alerta_vieja_recupera_los_datos_de_su_tarjeta_de_sus_valores() -> None:
    from veta.hallazgos.dominio.conversacion import datos_de_alerta

    d = datos_de_alerta(
        {
            "inicio": "2026-11-02",
            "fin": "2026-11-29",
            "conteo": "48",
            "promedio": "14.50",
            "previos": "8, 21",
            "semanas": "4",
            "sujeto": "Actor B",
            "municipio": "Zacatecas",
            "medio_propio": "10",
        }
    )
    assert (d["conteo"], d["promedio"], d["previos"], d["alcance"]) == (48, 14.5, [8, 21], "municipal")
    assert datos_de_alerta({})["conteo"] is None
