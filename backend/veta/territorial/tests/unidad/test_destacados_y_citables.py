"""«Lo que destaca» (RF-M1-04, decisiones Y y AF) y datos citables (RF-M1-11, decisión AD) — E5, sesión 2."""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from veta.compartido.cifras import frase_cifra, numeros_sin_sustento
from veta.compartido.destacados import umbral_cambio
from veta.plataforma.aplicacion import configuracion, operacion
from veta.plataforma.tests.unidad.test_operacion_servicios import AvisosFalsos, BitacoraFalsa, OutboxFalso
from veta.territorial.aplicacion.datos_citables import (
    AVISO_POR_REVISAR,
    EVENTO_CITABLES,
    DatoGuardado,
    NoEncontrado,
    ValorCitable,
    actualizar_datos_citables,
    marcar_dato_citable,
    retirar_dato_citable,
    revisar_dato_citable,
)
from veta.territorial.aplicacion.destacados import recalcular_destacados
from veta.territorial.dominio.citables import DatoNoCitable
from veta.territorial.dominio.destacados import Destacado, ValorParaDestacar, destacados

AHORA = datetime(2026, 11, 5, 12, tzinfo=UTC)


def _v(n: int, valor: str, lugar: int, **cambios: object) -> ValorParaDestacar:
    base = ValorParaDestacar(
        valor_id=n,
        territorio_id=100 + n,
        indicador_id=1,
        indicador="Agua entubada",
        unidad="porcentaje",
        sentido="mas_es_mejor",
        periodo="2025",
        valor=Decimal(valor),
        valor_estatal=Decimal("80"),
        lugar=lugar,
        total=4,
        cv=None,
        marcas=(),
        fuente="INEGI, EIC",
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


VALORES = [_v(1, "95", 1), _v(2, "85", 2), _v(3, "75", 3), _v(4, "60", 4)]


def _por_territorio(filas: list[Destacado]) -> dict[int, set[str]]:
    salida: dict[int, set[str]] = {}
    for f in filas:
        salida.setdefault(f.territorio_id, set()).add(f.regla)
    return salida


def test_extremos_alto_y_bajo_segun_el_sentido() -> None:
    assert _por_territorio(destacados(VALORES, lugares=1, percentil=Decimal(90))) == {
        101: {"extremo_alto"},
        104: {"extremo_bajo"},
    }
    # En «más es peor» el lugar 1 es el valor más bajo.
    peor = [replace(v, sentido="mas_es_peor", valor=Decimal(200) - v.valor) for v in VALORES]
    assert _por_territorio(destacados(peor, lugares=1, percentil=Decimal(90))) == {
        101: {"extremo_bajo"},
        104: {"extremo_alto"},
    }


def test_la_explicacion_lleva_solo_cifras_del_dato() -> None:
    [alto, _] = destacados(VALORES, lugares=1, percentil=Decimal(90))
    assert alto.explicacion == (
        "Tiene el valor más alto del estado: 95 %, lugar 1 de 4; el valor estatal es 80 %; "
        "el lugar 1 es el mejor (INEGI, EIC, 2025)."
    )
    assert alto.valor_id == 1 and alto.indicador_id == 1
    [primero, *_] = destacados(VALORES, lugares=2, percentil=Decimal(90))
    assert primero.explicacion.startswith("Está entre los 2 valores más altos del estado: 95 %, lugar 1 de 4")


def test_precision_baja_no_destaca_y_las_marcas_viajan() -> None:
    valores = [replace(VALORES[0], cv=Decimal(35)), replace(VALORES[1], marcas=("estimado",)), *VALORES[2:]]
    # El lugar sale de la vista (incluye al de precisión baja): con dos lugares, el segundo sí destaca.
    filas = destacados(valores, lugares=2, percentil=Decimal(90))
    assert 101 not in _por_territorio(filas)
    [segundo] = [f for f in filas if f.territorio_id == 102]
    assert (segundo.regla, segundo.marcas) == ("extremo_alto", ("estimado",))


def test_cambio_fuerte_con_el_umbral_compartido() -> None:
    anteriores = {1: "90", 2: "84", 3: "60", 4: "59"}
    valores = [
        replace(v, valor_anterior=Decimal(anteriores[v.valor_id]), periodo_anterior="2020") for v in VALORES
    ]
    umbral = umbral_cambio([v.valor - (v.valor_anterior or 0) for v in valores], Decimal(90))
    fuertes = {
        f.territorio_id
        for f in destacados(valores, lugares=1, percentil=Decimal(90))
        if f.regla == "cambio_fuerte"
    }
    esperados = {
        v.territorio_id for v in valores if umbral and abs(v.valor - (v.valor_anterior or 0)) >= umbral
    }
    assert fuertes == esperados == {103}
    [cambio] = [
        f for f in destacados(valores, lugares=1, percentil=Decimal(90)) if f.regla == "cambio_fuerte"
    ]
    assert cambio.explicacion == (
        "Uno de los cambios más fuertes del estado: pasó de 60 % en 2020 a 75 % en 2025; el cambio está en "
        "el percentil 90 o más de los 4 municipios con dato en ambos periodos (INEGI, EIC)."
    )


# --- caso de uso de destacados


class ParametrosFalso:
    def __init__(self) -> None:
        self.parametros = configuracion.Parametros(lugares_extremos=1)
        self.cfg: configuracion.CampanaParaCalculo | None = configuracion.CampanaParaCalculo(
            1, "32", "gubernatura", None, None, ()
        )

    def vigentes(self, campana_id: int) -> tuple[int, configuracion.Parametros] | None:
        return 1, self.parametros

    def guardar(self, campana_id: int, parametros: configuracion.Parametros, usuario_id: int | None) -> int:
        return 2

    def campana(self, campana_id: int) -> configuracion.CampanaParaCalculo | None:
        return self.cfg


class RepoDestacados:
    def __init__(self) -> None:
        self.guardados: dict[int, list[Destacado]] = {}
        self.pedido: str | None = None

    def valores_para_destacar(self, cve_ent: str) -> list[ValorParaDestacar]:
        self.pedido = cve_ent
        return VALORES

    def reemplazar_destacados(self, campana_id: int, filas: Sequence[Destacado]) -> None:
        self.guardados[campana_id] = list(filas)


@pytest.fixture
def parametros() -> Iterator[ParametrosFalso]:
    anterior = configuracion.repositorio()
    falso = ParametrosFalso()
    configuracion.configurar(falso)
    yield falso
    configuracion.configurar(anterior)


def test_los_destacados_siguen_los_parametros_de_la_campana_aunque_no_tenga_candidato(
    parametros: ParametrosFalso,
) -> None:
    repo = RepoDestacados()
    assert recalcular_destacados(1, repo=repo) == 2
    assert repo.pedido == "32" and len(repo.guardados[1]) == 2
    parametros.parametros = configuracion.Parametros(lugares_extremos=2)
    assert recalcular_destacados(1, repo=repo) == 4
    parametros.cfg = None
    assert recalcular_destacados(1, repo=repo) is None


# --- datos citables


def _valor(valor_id: int = 70, **cambios: object) -> ValorCitable:
    base = ValorCitable(
        valor_id=valor_id,
        indicador_id=1,
        territorio_id=110,
        tema_id=9,
        cvegeo="32010",
        territorio="Municipio Uno",
        indicador="Viviendas con internet",
        unidad="porcentaje",
        valor=Decimal("75.7"),
        periodo="2025",
        fuente="INEGI, EIC 2025",
        cv=None,
        marcas=(),
        anterior_id=60,
        valor_anterior=Decimal("48.1"),
        periodo_anterior="2020",
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


class RepoCitables:
    def __init__(self, *valores: ValorCitable) -> None:
        self.valores = {v.valor_id: v for v in valores}
        self.datos: dict[int, DatoGuardado] = {}
        self.recientes: dict[tuple[int, str], int] = {}
        self.revisiones: list[tuple[int, str, int | None]] = []

    def valor_mas_reciente(self, indicador_id: int, cvegeo: str) -> ValorCitable | None:
        valor_id = self.recientes.get((indicador_id, cvegeo))
        return None if valor_id is None else self.valores[valor_id]

    def valor(self, valor_id: int) -> ValorCitable | None:
        return self.valores.get(valor_id)

    def vigente_de(self, tema_id: int, territorio_id: int) -> DatoGuardado | None:
        return next(
            (
                d
                for d in self.datos.values()
                if d.vigente and d.tema_id == tema_id and d.territorio_id == territorio_id
            ),
            None,
        )

    def dato(self, dato_id: int) -> DatoGuardado | None:
        return self.datos.get(dato_id)

    def crear(self, valor: ValorCitable, frase: str, usuario_id: int | None) -> int:
        nuevo = len(self.datos) + 1
        self.datos[nuevo] = DatoGuardado(
            nuevo, valor.valor_id, valor.tema_id, valor.territorio_id, frase, False, True
        )
        return nuevo

    def retirar(self, dato_id: int, usuario_id: int | None) -> None:
        self.datos[dato_id] = replace(self.datos[dato_id], vigente=False)

    def revisar(self, dato_id: int, frase: str, usuario_id: int | None, ahora: datetime) -> None:
        self.revisiones.append((dato_id, frase, usuario_id))
        self.datos[dato_id] = replace(self.datos[dato_id], frase=frase, revisado=True)

    def desactualizados(self) -> list[tuple[int, int]]:
        return [
            (d.id, self.recientes[(self.valores[d.valor_id].indicador_id, self.valores[d.valor_id].cvegeo)])
            for d in self.datos.values()
            if d.vigente
            and self.recientes[(self.valores[d.valor_id].indicador_id, self.valores[d.valor_id].cvegeo)]
            != d.valor_id
        ]


@pytest.fixture
def servicios() -> Iterator[tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos]]:
    anteriores = operacion.servicios_actuales()
    outbox, bitacora, avisos = OutboxFalso(), BitacoraFalsa(), AvisosFalsos()
    operacion.configurar(outbox=outbox, bitacora=bitacora, avisos=avisos)
    yield outbox, bitacora, avisos
    operacion.restaurar(anteriores)


Servicios = tuple[OutboxFalso, BitacoraFalsa, AvisosFalsos]


def test_marcar_genera_la_frase_desde_el_valor_mas_reciente_y_es_unica_por_tema(servicios: Servicios) -> None:
    _, bitacora, _ = servicios
    repo = RepoCitables(_valor(), _valor(71, indicador_id=2, indicador="Computadora"))
    repo.recientes = {(1, "32010"): 70, (2, "32010"): 71}
    primero = marcar_dato_citable(1, "32010", repo=repo, usuario_id=5)
    esperado, _ = frase_cifra(
        territorio="Municipio Uno",
        indicador="Viviendas con internet",
        unidad="porcentaje",
        valor=Decimal("75.7"),
        periodo="2025",
        fuente="INEGI, EIC 2025",
        anterior=(Decimal("48.1"), "2020"),
    )
    assert repo.datos[primero].frase == esperado and not repo.datos[primero].revisado
    # Otro indicador del mismo tema y territorio toma su lugar: la cifra oficial es una sola.
    segundo = marcar_dato_citable(2, "32010", repo=repo, usuario_id=5)
    assert not repo.datos[primero].vigente and repo.datos[segundo].vigente
    assert [e.accion for e in bitacora.entradas] == ["alta", "baja", "alta"]
    with pytest.raises(NoEncontrado):
        marcar_dato_citable(3, "32010", repo=repo, usuario_id=5)


def test_no_se_marca_un_valor_de_precision_baja(servicios: Servicios) -> None:
    repo = RepoCitables(_valor(cv=Decimal("30")))
    repo.recientes = {(1, "32010"): 70}
    with pytest.raises(DatoNoCitable):
        marcar_dato_citable(1, "32010", repo=repo, usuario_id=5)


def test_revisar_acepta_otra_redaccion_sin_numeros_nuevos_y_avisa_al_motor(servicios: Servicios) -> None:
    outbox, bitacora, _ = servicios
    repo = RepoCitables(_valor())
    repo.recientes = {(1, "32010"): 70}
    dato = marcar_dato_citable(1, "32010", repo=repo, usuario_id=5)
    frase = (
        "En Municipio Uno el internet en la vivienda pasó de 48.1 % (2020) a 75.7 % (2025), "
        "según INEGI, EIC 2025."
    )
    revisar_dato_citable(dato, frase=frase, repo=repo, usuario_id=5, ahora=AHORA)
    assert repo.revisiones == [(dato, frase, 5)]
    assert [(e.nombre, e.carga) for e in outbox.eventos] == [(EVENTO_CITABLES, {"usuario_id": 5})]
    assert bitacora.entradas[-1].accion == "revision"
    with pytest.raises(DatoNoCitable):
        revisar_dato_citable(dato, frase="Pasó de 48.1 % a 80 %", repo=repo, usuario_id=5, ahora=AHORA)
    retirar_dato_citable(dato, repo=repo, usuario_id=5, ahora=AHORA)
    assert not repo.datos[dato].vigente and len(outbox.eventos) == 2
    with pytest.raises(DatoNoCitable):
        revisar_dato_citable(dato, repo=repo, usuario_id=5, ahora=AHORA)


def test_un_valor_mas_reciente_propone_un_dato_nuevo_sin_revisar_y_avisa(servicios: Servicios) -> None:
    _, _, avisos = servicios
    repo = RepoCitables(
        _valor(),
        _valor(
            80,
            valor=Decimal("81.2"),
            periodo="2030",
            anterior_id=70,
            valor_anterior=Decimal("75.7"),
            periodo_anterior="2025",
        ),
    )
    repo.recientes = {(1, "32010"): 70}
    viejo = marcar_dato_citable(1, "32010", repo=repo, usuario_id=5)
    revisar_dato_citable(viejo, repo=repo, usuario_id=5, ahora=AHORA)
    assert actualizar_datos_citables(repo=repo) == 0
    repo.recientes = {(1, "32010"): 80}
    assert actualizar_datos_citables(repo=repo) == 1
    [nuevo] = [d for d in repo.datos.values() if d.vigente]
    assert not repo.datos[viejo].vigente and nuevo.valor_id == 80 and not nuevo.revisado
    assert numeros_sin_sustento(nuevo.frase, {"a": "75.7 2025 81.2 2030"}) == []
    assert [t for t, _, _ in avisos.emitidos] == [AVISO_POR_REVISAR]
