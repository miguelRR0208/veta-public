"""Casos de uso del motor (E5): correr las reglas en una campaña y caducar lo vencido, con falsos."""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from veta.hallazgos.aplicacion.motor import (
    AVISO_ALERTAS,
    DATOS,
    DISCURSO,
    EVENTO_CADUCADO,
    GIRA,
    Conversacion,
    caducar_vencidos,
    correr_reglas,
)
from veta.hallazgos.dominio.conversacion import AlertaConversacion, clave_alerta
from veta.hallazgos.dominio.gira import DemandaLeida, GiraCandidato, PrioritarioSinVisita
from veta.hallazgos.dominio.hallazgo import REEMPLAZADO, SIN_SUSTENTO, VENCIDO, Evidencia, Plan, Vigente
from veta.hallazgos.dominio.motor import (
    AfirmacionDiscurso,
    Contendiente,
    DatoCitableRevisado,
    Discurso,
    TemaDiscurso,
    ValorMunicipal,
    extremos,
)
from veta.plataforma.aplicacion import configuracion, operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso

HOY = date(2026, 11, 5)
AHORA = datetime(2026, 11, 5, 4, tzinfo=UTC)
CANDIDATO, RIVAL = 7, 8
PARAMETROS = configuracion.Parametros(lugares_extremos=1)


def _valor(n: int, valor: str, lugar: int) -> ValorMunicipal:
    return ValorMunicipal(
        valor_id=n,
        indicador_clave="I-050.AGUA",
        indicador="Agua entubada",
        unidad="porcentaje",
        sentido="mas_es_mejor",
        cvegeo=f"3200{n}",
        municipio=f"Municipio {n}",
        periodo="2025",
        valor=Decimal(valor),
        valor_estatal=None,
        estatal_id=None,
        lugar=lugar,
        total=3,
        cv=None,
        marcas=(),
        fuente="INEGI, EIC",
    )


VALORES = [_valor(1, "90", 1), _valor(2, "80", 2), _valor(3, "70", 3)]
SEMANA = HOY - timedelta(days=HOY.weekday() + 7)  # lunes de la última semana cerrada


class ParametrosFalso:
    def __init__(self) -> None:
        self.parametros = PARAMETROS
        self.cfg: configuracion.CampanaParaCalculo | None = configuracion.CampanaParaCalculo(
            1, "32", "gubernatura", None, CANDIDATO, (RIVAL,)
        )

    def vigentes(self, campana_id: int) -> tuple[int, configuracion.Parametros] | None:
        return 1, self.parametros

    def guardar(self, campana_id: int, parametros: configuracion.Parametros, usuario_id: int | None) -> int:
        return 2

    def campana(self, campana_id: int) -> configuracion.CampanaParaCalculo | None:
        return self.cfg


class RepoFalso:
    def __init__(self) -> None:
        self.valores = list(VALORES)
        self.ultimos_guardados: dict[str, Vigente] = {}
        self.planes: list[Plan] = []
        self.pedido_discurso: tuple[list[int], int | None] | None = None
        self.caducados: list[tuple[int, str]] = []
        self.vencen: dict[int, date] = {}
        self.siguiente = 100
        self.conv = Conversacion(SEMANA, (), (), {})
        self.gira_leida: GiraCandidato | None = None
        self.demanda_leida: DemandaLeida | None = None

    def valores_municipales(self, campana_id: int, cve_ent: str) -> list[ValorMunicipal]:
        return self.valores

    def datos_citables(self, cve_ent: str) -> list[DatoCitableRevisado]:
        return []

    def discurso(self, contendientes: Sequence[int], candidato: int | None) -> Discurso:
        self.pedido_discurso = (list(contendientes), candidato)
        tema = TemaDiscurso(1, "agua", "Agua", con_ambito=True)
        afs = tuple(
            AfirmacionDiscurso(n, f"a-{n}", CANDIDATO, 1, n, HOY - timedelta(days=10), False, False)
            for n in range(1, 4)
        )
        nombres = (Contendiente(CANDIDATO, "Actor A", True), Contendiente(RIVAL, "Actor B", False))
        return Discurso(nombres, (tema,), afs, (), ())

    def concreciones(self) -> dict[str, tuple[int, str]]:
        return {}

    def conversacion(self, campana_id: int, hoy: date) -> Conversacion:
        return self.conv

    def gira(self, campana_id: int, hoy: date) -> GiraCandidato | None:
        return self.gira_leida

    def demanda(self, campana_id: int, hoy: date) -> DemandaLeida | None:
        return self.demanda_leida

    def escucha(self, campana_id: int, hoy: date, contendientes: Sequence[int]) -> None:
        return None

    def intenciones(self, contendientes: Sequence[int]) -> list:  # type: ignore[type-arg]
        return []

    def ultimos(self, campana_id: int) -> dict[str, Vigente]:
        return dict(self.ultimos_guardados)

    def guardar(self, campana_id: int, plan: Plan, ahora: datetime) -> None:
        self.planes.append(plan)
        self.caducados += list(plan.caducar)
        for h, _ in plan.crear:
            self.siguiente += 1
            self.ultimos_guardados[h.clave_regla] = Vigente(self.siguiente, h.huella, "borrador", False)
        for i, _ in plan.caducar:
            for clave, v in list(self.ultimos_guardados.items()):
                if v.id == i and clave not in {h.clave_regla for h, _ in plan.crear}:
                    self.ultimos_guardados[clave] = replace(v, caducado=True)

    def caducidades(self, campana_id: int) -> dict[int, date]:
        return dict(self.vencen)

    def caducar(self, campana_id: int, caducados: Sequence[tuple[int, str]], ahora: datetime) -> None:
        self.caducados += list(caducados)
        for i, _ in caducados:
            self.vencen.pop(i, None)


@pytest.fixture
def servicios() -> Iterator[tuple[ParametrosFalso, OutboxFalso, BitacoraFalsa, AvisosFalsos]]:
    anteriores, repo_anterior = operacion.servicios_actuales(), configuracion.repositorio()
    parametros, outbox, bitacora, avisos = ParametrosFalso(), OutboxFalso(), BitacoraFalsa(), AvisosFalsos()
    operacion.configurar(outbox=outbox, bitacora=bitacora, avisos=avisos)
    configuracion.configurar(parametros)
    yield parametros, outbox, bitacora, avisos
    operacion.restaurar(anteriores)
    configuracion.configurar(repo_anterior)


Servicios = tuple[ParametrosFalso, OutboxFalso, BitacoraFalsa, AvisosFalsos]


def test_corre_las_reglas_de_datos_con_los_parametros_de_la_campana(servicios: Servicios) -> None:
    _, outbox, bitacora, avisos = servicios
    repo = RepoFalso()
    r = correr_reglas(1, familias=(DATOS,), repo=repo, hoy=HOY, ahora=AHORA)
    esperados = extremos(
        VALORES, lugares=PARAMETROS.lugares_extremos, hoy=HOY, dias=PARAMETROS.dias_caducidad_datos
    )
    assert r is not None and r.creados == len(esperados) and r.reemplazados == r.sin_sustento == 0
    [plan] = repo.planes
    assert [h for h, _ in plan.crear] == esperados
    assert repo.pedido_discurso is None  # solo corrió la familia pedida
    [entrada] = bitacora.entradas
    assert entrada.accion == "alta" and entrada.objeto_tipo == "campana.hallazgo"
    assert entrada.detalle is not None and entrada.detalle["creados"] == len(esperados)
    assert "oracion" not in str(entrada.detalle)  # conteos, nunca el texto (R9)
    assert [a[0] for a in avisos.emitidos] == ["hallazgos_generados"]
    assert outbox.eventos == []


def test_repetir_la_corrida_no_duplica_ni_vuelve_a_avisar(servicios: Servicios) -> None:
    _, _, bitacora, avisos = servicios
    repo = RepoFalso()
    correr_reglas(1, familias=(DATOS,), repo=repo, hoy=HOY, ahora=AHORA)
    r = correr_reglas(1, familias=(DATOS,), repo=repo, hoy=HOY, ahora=AHORA)
    assert r is not None and (r.creados, r.reemplazados, r.sin_sustento) == (0, 0, 0)
    # 8 dic 2026: lo confirmado se guarda (se ponen al día sus datos), sin bitácora ni aviso.
    segundo = repo.planes[1]
    assert not segundo.crear and not segundo.caducar
    assert len(segundo.confirmar) == len(repo.planes[0].crear)
    assert len(repo.planes) == 2 and len(bitacora.entradas) == 1 and len(avisos.emitidos) == 1


def test_un_valor_nuevo_reemplaza_y_lo_que_ya_no_se_sostiene_caduca_con_aviso(servicios: Servicios) -> None:
    _, outbox, _, avisos = servicios
    repo = RepoFalso()
    correr_reglas(1, familias=(DATOS,), repo=repo, hoy=HOY, ahora=AHORA)
    antes = dict(repo.ultimos_guardados)
    # El municipio 1 baja y el 3 sube: los primeros cambian; ya nadie queda solo en el último lugar.
    repo.valores = [_valor(1, "75", 1), _valor(2, "80", 1), _valor(3, "95", 1)]
    r = correr_reglas(1, familias=(DATOS,), repo=repo, hoy=HOY, ahora=AHORA)
    assert r is not None and r.reemplazados == 1 and r.sin_sustento == 1
    assert set(repo.caducados) == {
        (antes["extremo_estatal:I-050.AGUA:primeros"].id, REEMPLAZADO),
        (antes["extremo_estatal:I-050.AGUA:ultimos"].id, SIN_SUSTENTO),
    }
    assert {e.nombre for e in outbox.eventos} == {EVENTO_CADUCADO}
    assert {e.carga["hallazgo_id"] for e in outbox.eventos} == {i for i, _ in repo.caducados}
    assert "hallazgo_caducado" in [a[0] for a in avisos.emitidos]


def test_el_discurso_usa_al_candidato_y_a_los_rivales_activos(servicios: Servicios) -> None:
    repo = RepoFalso()
    r = correr_reglas(1, familias=(DISCURSO,), repo=repo, hoy=HOY, ahora=AHORA)
    assert repo.pedido_discurso == ([CANDIDATO, RIVAL], CANDIDATO)
    assert r is not None and "tema_exclusivo" in r.por_regla and "tema_vacio" in r.por_regla


def test_la_ventana_del_discurso_sale_de_los_parametros(servicios: Servicios) -> None:
    parametros, *_ = servicios
    parametros.parametros = replace(PARAMETROS, ventana_discurso_dias=5)  # lo dicho hace 10 días queda fuera
    repo = RepoFalso()
    r = correr_reglas(1, familias=(DISCURSO,), repo=repo, hoy=HOY, ahora=AHORA)
    assert r is not None and r.creados == 0


def test_una_campana_que_no_existe_no_corre(servicios: Servicios) -> None:
    parametros, *_ = servicios
    parametros.cfg = None
    assert correr_reglas(1, repo=RepoFalso(), hoy=HOY, ahora=AHORA) is None


def test_caducar_vencidos_marca_publica_el_evento_y_avisa_una_vez(servicios: Servicios) -> None:
    _, outbox, bitacora, avisos = servicios
    repo = RepoFalso()
    repo.vencen = {1: HOY - timedelta(days=1), 2: HOY, 3: HOY + timedelta(days=1)}
    assert caducar_vencidos(1, repo=repo, hoy=HOY, ahora=AHORA) == [1, 2]
    assert repo.caducados == [(1, VENCIDO), (2, VENCIDO)]
    assert [e.clave_idempotencia for e in outbox.eventos] == ["hallazgo.caducado:1", "hallazgo.caducado:2"]
    assert outbox.eventos[0].carga == {"campana_id": 1, "hallazgo_id": 1, "motivo": VENCIDO}
    assert [a[0] for a in avisos.emitidos] == ["hallazgo_caducado"]
    assert bitacora.entradas[0].accion == "cambio"
    # La segunda vez no hay nada vencido: ni eventos, ni avisos.
    assert caducar_vencidos(1, repo=repo, hoy=HOY, ahora=AHORA) == []
    assert len(outbox.eventos) == 2 and len(avisos.emitidos) == 1


def _alerta(sujeto: int, alcance: str = "estatal") -> AlertaConversacion:
    return AlertaConversacion(
        alcance=alcance, dimension="sobre", sujeto=f"actor_{sujeto}", nombre="Actor A", actor_id=sujeto,
        tema_id=None, cvegeo="32010" if alcance == "municipal" else None,
        municipio="Municipio 1" if alcance == "municipal" else None, inicio=SEMANA,
        fin=SEMANA + timedelta(days=6), semanas=1, conteo=4, previos=(1, 1), promedio=Decimal(1),
        umbral=Decimal(2), minimo=3, medio_propio=0, afirmaciones=((1, "a-1"), (2, "a-2")), documentos=2,
    )  # fmt: skip


def test_las_alertas_de_contendientes_dejan_hallazgos_y_un_solo_aviso(servicios: Servicios) -> None:
    _, _, _, avisos = servicios
    repo = RepoFalso()
    repo.conv = Conversacion(
        SEMANA, (_alerta(CANDIDATO), _alerta(CANDIDATO, "municipal"), _alerta(99)), (), {}
    )
    correr_reglas(1, familias=(DISCURSO,), repo=repo, hoy=HOY, ahora=AHORA)
    creadas = {h.clave_regla for h, _ in repo.planes[-1].crear if h.regla == "alerta"}
    assert creadas == {clave_alerta(SEMANA, a) for a in repo.conv.alertas if a.actor_id == CANDIDATO}
    alertas = [m for t, m, _ in avisos.emitidos if t == AVISO_ALERTAS]
    assert len(alertas) == 1 and SEMANA.isoformat() in alertas[0] and "no medición de opinión" in alertas[0]
    # La semana siguiente, sin alertas, las de esta semana no caducan «sin sustento».
    repo.conv = Conversacion(SEMANA + timedelta(weeks=1), (), (), {})
    correr_reglas(1, familias=(DISCURSO,), repo=repo, hoy=HOY + timedelta(weeks=1), ahora=AHORA)
    caducadas = {i for i, _ in repo.caducados}
    assert not caducadas & {repo.ultimos_guardados[k].id for k in creadas}
    assert len([t for t, _, _ in avisos.emitidos if t == AVISO_ALERTAS]) == 1


def _gira(suficiente: bool) -> GiraCandidato:
    p = PrioritarioSinVisita(
        1, "32001", "Municipio 1", "ignorado", Decimal("80"), Decimal("15"), 0, 0, None, None,
        (Evidencia("indicador_valor", 1, "1"),),
    )  # fmt: skip
    return GiraCandidato(CANDIDATO, "Actor A", HOY - timedelta(days=89), HOY, 30, 20, suficiente, 3, 10, (p,))


def test_la_familia_de_gira_crea_y_con_base_insuficiente_caduca(servicios: Servicios) -> None:
    """E11, sesión 3: la familia de gira corre aparte; sin base suficiente la regla no se sostiene."""
    repo = RepoFalso()
    repo.gira_leida = _gira(True)
    r = correr_reglas(1, familias=(GIRA,), repo=repo, hoy=HOY, ahora=AHORA)
    assert r is not None and r.por_regla == {"prioritario_sin_atencion": 1}
    assert repo.pedido_discurso is None
    repo.gira_leida = _gira(False)
    r = correr_reglas(1, familias=(GIRA,), repo=repo, hoy=HOY, ahora=AHORA)
    assert r is not None and r.creados == 0 and r.sin_sustento == 1
