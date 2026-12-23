"""Unidad: cobertura por municipio y actor (D-26; decisión I; E11) y su caso de uso con repositorio falso."""

from collections.abc import Iterator, Sequence
from datetime import date, timedelta

import pytest

from veta.gira.aplicacion.cobertura import EVENTO_COBERTURA, actualizar_cobertura
from veta.gira.dominio.cobertura import (
    AmbitosDelActor,
    Cobertura,
    CoberturaInvalida,
    HechosActor,
    HechosMunicipio,
    Periodo,
    calcular,
    clasificar,
    conteo,
    dias_desde,
    periodo,
    prioritarios,
)
from veta.plataforma.aplicacion import configuracion, operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso

HOY = date(2026, 11, 4)
CANDIDATO, RIVAL = 7, 8


@pytest.mark.parametrize(
    ("visitas", "menciones", "esperada"),
    [(1, 1, "atendido"), (2, 0, "solo_de_paso"), (0, 3, "solo_de_palabra"), (0, 0, "ignorado")],
)
def test_clasificar(visitas: int, menciones: int, esperada: str) -> None:
    assert clasificar(visitas, menciones) == esperada


def test_clasificar_rechaza_negativos() -> None:
    with pytest.raises(CoberturaInvalida):
        clasificar(-1, 0)


def test_el_periodo_incluye_los_dos_extremos() -> None:
    p = periodo(HOY, 90)
    assert (p.fin, (p.fin - p.inicio).days + 1) == (HOY, 90)
    with pytest.raises(CoberturaInvalida):
        periodo(HOY, 0)


def test_conteo_ordena_por_cantidad_y_clave_sin_ceros() -> None:
    assert conteo({"b": 2, "a": 2, "c": 5, "d": 0}) == (("c", 5), ("a", 2), ("b", 2))


def test_dias_desde() -> None:
    assert dias_desde(None, HOY) is None
    assert dias_desde(HOY - timedelta(days=12), HOY) == 12


def _hechos() -> dict[int, HechosActor]:
    return {
        CANDIDATO: HechosActor(
            {"32010": HechosMunicipio(visitas=1, ultima_visita=HOY, menciones=2, ultima_mencion=HOY)}, 3
        ),
        RIVAL: HechosActor({"32017": HechosMunicipio(menciones=1, ultima_mencion=HOY)}, 25),
    }


def _cobertura(minimo: int = 20, hechos: dict[int, HechosActor] | None = None) -> Cobertura:
    return calcular(
        ["32010", "32017", "32010"],
        hechos or _hechos(),
        {CANDIDATO: AmbitosDelActor(frozenset({"salud"}), {"32017": frozenset({"agua"})})},
        candidato=CANDIDATO,
        periodo=periodo(HOY, 90),
        minimo_documentos=minimo,
    )


def test_una_fila_por_actor_y_municipio_con_las_mismas_reglas() -> None:
    c = _cobertura()
    assert [(f.actor_id, f.cvegeo, f.clasificacion, f.ambitos_propuesta) for f in c.filas] == [
        (CANDIDATO, "32010", "atendido", ("salud",)),
        (CANDIDATO, "32017", "ignorado", ("agua", "salud")),
        (RIVAL, "32010", "ignorado", ()),
        (RIVAL, "32017", "solo_de_palabra", ()),
    ]
    assert c.candidato is not None and c.candidato.actor_id == CANDIDATO
    assert [a.es_candidato for a in c.actores] == [True, False]


def test_la_base_es_de_cada_actor() -> None:
    c = _cobertura(minimo=20)
    assert not c.base_suficiente(CANDIDATO)  # 3 documentos
    assert c.base_suficiente(RIVAL)  # 25 documentos
    assert not c.base_suficiente(99)


def test_sin_el_candidato_entre_los_hechos_no_se_calcula() -> None:
    with pytest.raises(CoberturaInvalida):
        _cobertura(hechos={RIVAL: HechosActor()})


def test_la_huella_cambia_con_el_contenido() -> None:
    assert _cobertura().huella() == _cobertura().huella()
    otros = _hechos()
    otros[RIVAL] = HechosActor({}, 26)
    assert _cobertura().huella() != _cobertura(hechos=otros).huella()


def test_prioritarios_son_los_n_primeros_y_aparte_los_sin_indice() -> None:
    c = _cobertura().candidato
    assert c is not None
    filas = {f.cvegeo: f for f in c.filas}
    indices = {"32010": 50.0, "32017": 80.0, "32034": None, "32056": 80.0}
    lista, sin = prioritarios(indices, filas, 2, HOY)
    # Empate en 80: por clave. El lugar es la posición en el índice.
    assert [(p.lugar, p.cvegeo, p.clasificacion) for p in lista] == [
        (1, "32017", "ignorado"),
        (2, "32056", None),
    ]
    assert sin == ("32034",)
    todos, _ = prioritarios(indices, filas, 10, HOY)
    assert todos[-1].cvegeo == "32010" and todos[-1].visitas == 1
    with pytest.raises(CoberturaInvalida):
        prioritarios(indices, filas, 0, HOY)


def test_los_dias_desde_la_ultima_visita_usan_todo_el_historial() -> None:
    h = HechosMunicipio(ultima_visita_historica=HOY - timedelta(days=200), ultima_visita_es_publicacion=True)
    c = calcular(
        ["32010"],
        {CANDIDATO: HechosActor({"32010": h}, 1)},
        {},
        candidato=CANDIDATO,
        periodo=periodo(HOY, 90),
        minimo_documentos=1,
    )
    [p], _ = prioritarios({"32010": 1.0}, {f.cvegeo: f for f in c.filas}, 1, HOY)
    assert (p.clasificacion, p.dias_desde_ultima, p.ultima_visita_es_publicacion) == ("ignorado", 200, True)


# ------------------------------------------------------------------------------------------- caso de uso


class ParametrosFalso:
    def __init__(self, candidato: int | None = CANDIDATO) -> None:
        self.versiones: list[int] = [1]
        self.candidato = candidato

    def vigentes(self, campana_id: int) -> tuple[int, configuracion.Parametros] | None:
        return self.versiones[-1], configuracion.Parametros(
            ventana_atencion_dias=30, minimo_documentos_cobertura=2
        )

    def guardar(self, campana_id: int, parametros: configuracion.Parametros, usuario_id: int | None) -> int:
        raise AssertionError("no se guarda configuración aquí")

    def campana(self, campana_id: int) -> configuracion.CampanaParaCalculo:
        return configuracion.CampanaParaCalculo(campana_id, "32", "gubernatura", 3, self.candidato, (RIVAL,))


class RepoFalso:
    def __init__(self) -> None:
        self.guardadas: list[tuple[int, int | None, Cobertura]] = []
        self.pedidos: list[tuple[tuple[int, ...], Periodo]] = []
        self.ambitos_pedidos: list[int] = []

    def municipios(self, cve_ent: str) -> list[str]:
        return ["32010", "32017"]

    def hechos(self, actores: Sequence[int], cve_ent: str, p: Periodo) -> dict[int, HechosActor]:
        self.pedidos.append((tuple(actores), p))
        return {
            CANDIDATO: HechosActor({"32017": HechosMunicipio(visitas=1, ultima_visita=p.fin)}, documentos=1),
            RIVAL: HechosActor({}, 0),
        }

    def ambitos_con_propuesta(self, actor: int, cve_ent: str) -> AmbitosDelActor:
        self.ambitos_pedidos.append(actor)
        return AmbitosDelActor()

    def huella_guardada(self, campana_id: int) -> str | None:
        return self.guardadas[-1][2].huella() if self.guardadas else None

    def reemplazar(self, campana_id: int, parametros_id: int | None, cobertura: Cobertura) -> int:
        self.guardadas.append((campana_id, parametros_id, cobertura))
        return len(cobertura.filas)


@pytest.fixture
def entorno() -> Iterator[tuple[OutboxFalso, ParametrosFalso]]:
    anteriores, repo_anterior = operacion.servicios_actuales(), configuracion.repositorio()
    outbox, parametros = OutboxFalso(), ParametrosFalso()
    operacion.configurar(outbox=outbox, bitacora=BitacoraFalsa(), avisos=AvisosFalsos())
    configuracion.configurar(parametros)
    yield outbox, parametros
    operacion.restaurar(anteriores)
    configuracion.configurar(repo_anterior)


def test_calcula_al_candidato_y_a_los_rivales_y_avisa_una_sola_vez(
    entorno: tuple[OutboxFalso, ParametrosFalso],
) -> None:
    outbox, _ = entorno
    repo = RepoFalso()
    r = actualizar_cobertura(1, repo=repo, hoy=HOY)
    assert r is not None and r.publicado
    assert repo.pedidos == [((CANDIDATO, RIVAL), Periodo(HOY - timedelta(days=29), HOY))]
    assert repo.ambitos_pedidos == [CANDIDATO, RIVAL]
    candidato = r.cobertura.candidato
    assert candidato is not None
    assert [f.clasificacion for f in candidato.filas] == ["ignorado", "solo_de_paso"]
    assert len(r.cobertura.filas) == 4
    assert not r.cobertura.base_suficiente(CANDIDATO)  # 1 documento, mínimo 2
    [evento] = outbox.eventos
    assert (evento.nombre, evento.carga) == (
        EVENTO_COBERTURA,
        {"campana_id": 1, "parametros_id": 1, "huella": r.cobertura.huella()},
    )
    otra = actualizar_cobertura(1, repo=repo, hoy=HOY)
    assert otra is not None and not otra.publicado
    assert len(outbox.eventos) == 1 and len(repo.guardadas) == 1


def test_un_evento_de_una_version_vieja_no_hace_nada(entorno: tuple[OutboxFalso, ParametrosFalso]) -> None:
    entorno[1].versiones.append(2)
    assert actualizar_cobertura(1, repo=RepoFalso(), hoy=HOY, parametros_id_evento=1) is None
    assert entorno[0].eventos == []


def test_sin_candidato_no_hay_cobertura(entorno: tuple[OutboxFalso, ParametrosFalso]) -> None:
    entorno[1].candidato = None
    assert actualizar_cobertura(1, repo=RepoFalso(), hoy=HOY) is None
