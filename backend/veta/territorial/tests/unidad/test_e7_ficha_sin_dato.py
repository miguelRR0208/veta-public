"""Unidad: «sin dato municipal» con su motivo en la ficha (E7, Sesión 2).

Con un lector falso. La semilla `sin_dato_municipal.csv` se pasa explícita: un indicador sin cifra
en un municipio aparece con su motivo; uno con cifra no aparece como hueco; en la ficha de la
entidad no hay huecos municipales que mostrar.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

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

SIN_DATO = [
    {
        "indicador": "I-012",
        "nombre": "Puestos de trabajo afiliados al IMSS (empleo formal)",
        "ambito": "economico",
        "presentacion": "sin_dato",
        "motivo": "Portal de datos abiertos del IMSS en 503 (P-07)",
        "fuente": "F-03",
    },
    {
        "indicador": "I-080",
        "nombre": "Distribución del Fondo Minero por municipio y año",
        "ambito": "mineria_energia",
        "presentacion": "sin_dato",
        "motivo": "Fondo Minero sin dataset abierto territorial",
        "fuente": "F-23",
    },
    {
        "indicador": "I-018",
        "nombre": "Indicador trimestral de la actividad económica estatal (ITAEE)",
        "ambito": "economico",
        "presentacion": "estatal",
        "motivo": "Solo existe a nivel estatal (ITAEE)",
        "fuente": "F-01",
    },
]


def _indicador(clave: str, ambito: str) -> IndicadorLeido:
    return IndicadorLeido(clave, clave, "def", "porcentaje", "viviendas", "neutro", ambito, "t", "t", True)


def _cifra(indicador: str, cvegeo: str) -> CifraLeida:
    return CifraLeida(
        valor_id=1, indicador=indicador, cvegeo=cvegeo, nivel="municipio", periodo="2025",
        valor=Decimal("1"), cv=None, limite_inferior=None, limite_superior=None, marcas=(),
        valor_estatal=Decimal("2"), diferencia_estatal=None, valor_anterior=None, periodo_anterior=None,
        cambio=None, lugar_estatal=1, total_lugares=2, fuente="INEGI", version_id=7,
        fecha_corte=date(2025, 10, 15), fecha_publicacion=None, metodologia_version="EIC-2025",
        metodologia_nota=None,
    )  # fmt: skip


@dataclass
class LectorFalso:
    cifras: list[CifraLeida] = field(default_factory=list)

    def territorio(self, cvegeo: str) -> TerritorioDetalle | None:
        return TerritorioDetalle(
            cvegeo, "T", "municipio" if len(cvegeo) == 5 else "entidad", "32", None, None
        )

    def buscar_territorios(
        self, nombre: str | None, clave: str | None, limite: int
    ) -> list[TerritorioResumen]:
        return []

    def ambitos(self) -> list[AmbitoLeido]:
        return [
            AmbitoLeido("economico", "Económico y financiero", False),
            AmbitoLeido("mineria_energia", "Minería y energía", False),
            AmbitoLeido("seguridad", "Seguridad", False),
        ]

    def indicadores(self) -> list[IndicadorLeido]:
        return [_indicador("I-010.X", "economico")]

    def configuracion_ambitos(self, campana_id: int) -> list[ConfiguracionAmbito]:
        return []

    def indicadores_mapa(self, campana_id: int) -> list[IndicadorEnMapa]:
        return []

    def cifras_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        return []

    def cifras_historicas_de_indicador(self, indicador: str, nivel: str) -> list[CifraLeida]:
        return []

    def indicadores_con_dato_municipal(self) -> set[str]:
        return set()

    def cifras_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        return [x for x in self.cifras if x.cvegeo == cvegeo]

    def cifras_historicas_de_territorio(self, cvegeo: str) -> list[CifraLeida]:
        return self.cifras_de_territorio(cvegeo)

    def cifra(self, valor_id: int) -> CifraLeida | None:
        return None

    def geometrias(self, nivel: str, nivel_detalle: int) -> list[GeometriaLeida]:
        return []

    def nombres_de_marcas(self) -> dict[str, str]:
        return {}

    def distribuciones(self, cvegeo: str) -> dict[str, list[Decimal]]:
        return {}


def test_un_ambito_sin_cifras_aparece_con_su_sin_dato() -> None:
    ficha = c.ficha("32001", None, LectorFalso(), sin_dato=SIN_DATO)
    claves = {a.ambito.clave: a for a in ficha.ambitos}
    assert "mineria_energia" in claves  # sin ninguna cifra, solo el hueco con su motivo
    assert claves["mineria_energia"].temas == []
    assert [(s.indicador, s.motivo) for s in claves["mineria_energia"].sin_dato] == [
        ("I-080", "Fondo Minero sin dataset abierto territorial"),
    ]


def test_el_indicador_con_cifra_no_aparece_como_hueco() -> None:
    lector = LectorFalso(cifras=[_cifra("I-010.X", "32001")])
    ficha = c.ficha("32001", None, lector, sin_dato=SIN_DATO)
    economico = next(a for a in ficha.ambitos if a.ambito.clave == "economico")
    assert [s.indicador for s in economico.sin_dato] == ["I-012", "I-018"]
    assert "I-010.X" not in {s.indicador for s in economico.sin_dato}


def test_la_ficha_de_la_entidad_no_muestra_huecos_municipales() -> None:
    ficha = c.ficha("32", None, LectorFalso(), sin_dato=SIN_DATO)
    assert ficha.ambitos == []


def test_sin_semilla_la_ficha_no_inventa_huecos() -> None:
    ficha = c.ficha("32001", None, LectorFalso())
    assert ficha.ambitos == []
