"""Unidad: casos de uso del mapa y la ficha con un lector falso (sin base de datos)."""

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from veta.ingesta.aplicacion.consultas import LinajeVersion
from veta.territorial.aplicacion import consultas_lectura as c
from veta.territorial.dominio.orden import ConfiguracionAmbito
from veta.territorial.puertos.lectura import (
    AmbitoLeido,
    CifraLeida,
    GeometriaLeida,
    IndicadorEnMapa,
    IndicadorLeido,
    TerritorioDetalle,
    TerritorioResumen,
)

D = Decimal


def _indicador(clave: str, ambito: str, tema: str, con_datos: bool = True) -> IndicadorLeido:
    return IndicadorLeido(
        clave, clave, "def", "porcentaje", "viviendas", "mas_es_mejor", ambito, tema, tema, con_datos
    )


def _cifra(indicador: str, cvegeo: str, valor: str | None, valor_id: int = 1) -> CifraLeida:
    return CifraLeida(
        valor_id=valor_id, indicador=indicador, cvegeo=cvegeo, nivel="municipio", periodo="2025",
        valor=None if valor is None else D(valor), cv=None, limite_inferior=None, limite_superior=None,
        marcas=("precision_baja",) if cvegeo == "32002" else (), valor_estatal=D(50), diferencia_estatal=None,
        valor_anterior=None, periodo_anterior=None, cambio=None, lugar_estatal=1, total_lugares=2,
        fuente="INEGI", version_id=7, fecha_corte=date(2025, 10, 15), fecha_publicacion=None,
        metodologia_version="EIC-2025", metodologia_nota="Sin comparación con 2020",
    )  # fmt: skip


@dataclass
class LectorFalso:
    ambitos_: list[AmbitoLeido] = field(
        default_factory=lambda: [
            AmbitoLeido(a, a.title(), a == "poblacion") for a in ("poblacion", "agua", "seguridad")
        ]
    )
    indicadores_: list[IndicadorLeido] = field(
        default_factory=lambda: [
            _indicador("I-001.A", "poblacion", "demografia", con_datos=False),
            _indicador("I-050.B", "agua", "servicios"),
            _indicador("I-047.C", "seguridad", "desplazamiento"),
        ]
    )
    configuracion: list[ConfiguracionAmbito] = field(default_factory=list)
    en_mapa: list[IndicadorEnMapa] = field(default_factory=list)
    cifras: list[CifraLeida] = field(default_factory=list)
    busquedas: list[tuple[str | None, str | None]] = field(default_factory=list)

    def buscar_territorios(
        self, nombre: str | None, clave: str | None, limite: int
    ) -> list[TerritorioResumen]:
        self.busquedas.append((nombre, clave))
        return [TerritorioResumen("32001", "Uno", "municipio", "32")]

    def territorio(self, cvegeo: str) -> TerritorioDetalle | None:
        if cvegeo not in ("32", "32001", "32002"):
            return None
        return TerritorioDetalle(cvegeo, "T", "municipio", "32", D("10"), None)

    def ambitos(self) -> list[AmbitoLeido]:
        return self.ambitos_

    def indicadores(self) -> list[IndicadorLeido]:
        return self.indicadores_

    def configuracion_ambitos(self, campana_id: int) -> list[ConfiguracionAmbito]:
        return self.configuracion

    def indicadores_mapa(self, campana_id: int) -> list[IndicadorEnMapa]:
        return self.en_mapa

    def cifras_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        return [x for x in self.cifras if x.indicador == indicador]

    def cifras_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        return [x for x in self.cifras if x.cvegeo == cvegeo]

    def cifras_historicas_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        return self.cifras_de_territorio(cvegeo)

    def indicadores_con_dato_municipal(self) -> set[str]:
        return {x.indicador for x in self.cifras if x.nivel == "municipio" and x.valor is not None}

    def cifras_historicas_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        return [x for x in self.cifras if x.indicador == indicador and x.nivel == nivel]

    def cifra(self, valor_id: int) -> CifraLeida | None:
        return next((x for x in self.cifras if x.valor_id == valor_id), None)

    def geometrias(self, nivel: str, nivel_detalle: int) -> list[GeometriaLeida]:
        return [GeometriaLeida(f"3200{n}", f"M{n}", "{}") for n in (1, 2, 3)]

    def nombres_de_marcas(self) -> dict[str, str]:
        return {"precision_baja": "Precisión baja"}

    def distribuciones(self, cvegeo: str) -> dict[str, list[Decimal]]:
        return {"I-047.C": [D("1"), D("5"), D("9")]} if cvegeo == "32001" else {}


@dataclass
class LinajeFalso:
    def linaje_de_version(self, version_id: int) -> LinajeVersion | None:
        return LinajeVersion(
            "F-01", "INEGI", "INEGI", "Libre uso MX", None, "EIC", "eic.zip", "f" * 64, 1, "M-08", None,
            date(2025, 10, 15), datetime(2026, 10, 30, tzinfo=UTC),
        )  # fmt: skip


# --- búsqueda


@pytest.mark.parametrize("texto", ["", "   ", "a\x00b", "x" * 101])
def test_textos_que_no_sirven_para_buscar(texto: str) -> None:
    lector = LectorFalso()
    assert c.buscar_territorios(texto, lector) == []
    assert lector.busquedas == []


def test_busca_por_clave_o_por_nombre_normalizado() -> None:
    lector = LectorFalso()
    c.buscar_territorios(" 32010 ", lector)
    c.buscar_territorios("Fresnillo  ÁGUILA", lector)
    c.buscar_territorios("²³", lector)  # dígitos que no son ASCII: se buscan como nombre
    assert lector.busquedas == [(None, "32010"), ("fresnillo aguila", None), ("23", None)]


# --- catálogo de indicadores


def _claves(menu: list[c.AmbitoEnMenu]) -> list[str]:
    return [a.ambito.clave for a in menu]


def _por_defecto(menu: list[c.AmbitoEnMenu]) -> list[str]:
    return [i.indicador.clave for a in menu for t in a.temas for i in t.indicadores if i.por_defecto]


def test_sin_campana_abre_el_primer_indicador_con_datos() -> None:
    menu = c.catalogo_de_indicadores(None, LectorFalso())
    assert _claves(menu) == ["poblacion", "agua", "seguridad"]
    assert _por_defecto(menu) == ["I-050.B"]
    en_mapa = {i.indicador.clave: i.en_mapa for a in menu for t in a.temas for i in t.indicadores}
    assert en_mapa == {"I-001.A": False, "I-050.B": True, "I-047.C": True}


def test_con_campana_manda_su_orden_y_su_indicador() -> None:
    lector = LectorFalso(
        configuracion=[ConfiguracionAmbito("seguridad", 1), ConfiguracionAmbito("agua", 2, visible=False)],
        en_mapa=[IndicadorEnMapa("I-047.C", por_defecto=True)],
    )
    menu = c.catalogo_de_indicadores(5, lector)
    assert _claves(menu) == ["seguridad", "poblacion"]
    assert _por_defecto(menu) == ["I-047.C"]
    assert [i.en_mapa for a in menu for t in a.temas for i in t.indicadores] == [True, False]


def test_si_el_indicador_de_la_campana_quedo_oculto_abre_otro_visible() -> None:
    lector = LectorFalso(
        configuracion=[ConfiguracionAmbito("seguridad", 1, visible=False)],
        en_mapa=[IndicadorEnMapa("I-047.C", por_defecto=True), IndicadorEnMapa("I-050.B", por_defecto=False)],
    )
    assert _por_defecto(c.catalogo_de_indicadores(5, lector)) == ["I-050.B"]


# --- mapa


def test_mapa_con_leyenda_clases_y_metadatos() -> None:
    lector = LectorFalso(cifras=[_cifra("I-050.B", "32001", "10"), _cifra("I-050.B", "32002", "30", 2)])
    mapa = c.mapa_municipal("I-050.B", 1, lector)
    assert [(m.cvegeo, m.clase) for m in mapa.municipios] == [("32001", 0), ("32002", 1), ("32003", None)]
    assert (mapa.periodo, mapa.fuente, mapa.valor_estatal) == ("2025", "INEGI", D("50"))
    assert mapa.leyenda.cortes == (D("10"), D("30"))
    assert mapa.marcas == {"precision_baja": "Precisión baja"}


def test_mapa_sin_datos_conserva_la_geometria() -> None:
    mapa = c.mapa_municipal("I-047.C", 2, LectorFalso())
    assert len(mapa.municipios) == 3 and mapa.periodo is None and mapa.leyenda.cortes == ()


@pytest.mark.parametrize("clave", ["I-999.X", "", "I-050.B\x00"])
def test_mapa_de_indicador_inexistente(clave: str) -> None:
    with pytest.raises(c.NoEncontrado):
        c.mapa_municipal(clave, 1, LectorFalso())


def test_mapa_con_nivel_de_detalle_invalido() -> None:
    with pytest.raises(ValueError, match="detalle"):
        c.mapa_municipal("I-050.B", 3, LectorFalso())


# --- ficha


def test_ficha_por_ambitos_visibles_con_cifras() -> None:
    lector = LectorFalso(
        cifras=[
            _cifra("I-047.C", "32001", "5"),
            _cifra("I-050.B", "32001", "7", 2),
            _cifra("I-X", "32001", "1", 3),
        ],
        configuracion=[ConfiguracionAmbito("seguridad", 1)],
    )
    resultado = c.ficha("32001", 9, lector)
    assert [a.ambito.clave for a in resultado.ambitos] == ["seguridad", "agua"]
    assert [x.cifra.indicador for a in resultado.ambitos for t in a.temas for x in t.cifras] == [
        "I-047.C",
        "I-050.B",
    ]
    # Para la franja de los municipios (UI-04): los valores del mismo indicador en todo el estado.
    assert resultado.distribuciones == {"I-047.C": [D("1"), D("5"), D("9")]}


@pytest.mark.parametrize("cvegeo", ["32999", "abc", "320", "３２", ""])
def test_ficha_inexistente(cvegeo: str) -> None:
    with pytest.raises(c.NoEncontrado):
        c.ficha(cvegeo, None, LectorFalso())


# --- dato


def test_dato_con_su_linaje() -> None:
    lector = LectorFalso(cifras=[_cifra("I-050.B", "32001", "7", 4)])
    resultado = c.dato(4, lector, LinajeFalso())
    assert resultado.linaje is not None and resultado.linaje.sha256 == "f" * 64
    assert (resultado.indicador.clave, resultado.territorio.cvegeo) == ("I-050.B", "32001")


@pytest.mark.parametrize("valor_id", [0, -1, 2**63, 99])
def test_dato_inexistente_o_fuera_de_rango(valor_id: int) -> None:
    with pytest.raises(c.NoEncontrado):
        c.dato(valor_id, LectorFalso(), LinajeFalso())


def test_la_marca_sin_nombre_se_muestra_por_su_clave() -> None:
    cifra = replace(_cifra("I-050.B", "32001", "1"), marcas=("nueva",))
    mapa = c.mapa_municipal("I-050.B", 1, LectorFalso(cifras=[cifra]))
    assert mapa.marcas == {"nueva": "nueva"}
