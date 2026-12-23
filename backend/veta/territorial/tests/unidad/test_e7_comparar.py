"""Unidad: el comparador de municipios (E7, Sesión 3, RF-M1-05, UI-05, Q10, R11).

El comparador muestra los mismos indicadores y periodos para cada territorio: si dos
municipios traen el mismo indicador en periodos distintos, se usa el periodo que comparten
más territorios y el resto queda como sin dato, nunca mezclado. Un indicador que solo existe
a nivel estatal se muestra como dato estatal, nunca como dato municipal (Q10). Cada cifra
lleva su fuente y su fecha de corte (R11).
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import pytest

from veta.territorial.aplicacion.comparar import comparar_territorios
from veta.territorial.aplicacion.consultas_lectura import NoEncontrado
from veta.territorial.dominio.comparar import comparar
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

MUNICIPIOS = ["32001", "32002"]


def _cifra(
    indicador: str,
    cvegeo: str,
    periodo: str,
    valor: str,
    corte: date | None = None,
    *,
    cv: str | None = None,
    marcas: tuple[str, ...] = (),
    version: str = "2025",
) -> CifraLeida:
    return CifraLeida(
        valor_id=hash((indicador, cvegeo, periodo)) % 10_000,
        indicador=indicador,
        cvegeo=cvegeo,
        nivel="municipio" if len(cvegeo) == 5 else "entidad",
        periodo=periodo,
        valor=Decimal(valor),
        cv=Decimal(cv) if cv is not None else None,
        limite_inferior=None,
        limite_superior=None,
        marcas=marcas,
        valor_estatal=None,
        diferencia_estatal=None,
        valor_anterior=None,
        periodo_anterior=None,
        cambio=None,
        lugar_estatal=None,
        total_lugares=None,
        fuente="INEGI",
        version_id=1,
        fecha_corte=corte or date(2025, 1, 1),
        fecha_publicacion=None,
        metodologia_version=version,
        metodologia_nota=None,
    )


def _indicador(clave: str) -> IndicadorLeido:
    return IndicadorLeido(
        clave=clave,
        nombre=clave,
        definicion="",
        unidad="conteo",
        denominador=None,
        sentido="neutro",
        ambito="economico",
        tema="empleo",
        tema_nombre="Empleo",
        con_datos=True,
    )


def _cifras() -> dict[str, list[CifraLeida]]:
    return {
        "32001": [_cifra("I-010", "32001", "2025", "50.7"), _cifra("I-061", "32001", "2025", "100")],
        "32002": [_cifra("I-010", "32002", "2025", "48.1"), _cifra("I-061", "32002", "2025", "80")],
    }


def test_mismos_indicadores_y_periodos_para_cada_territorio() -> None:
    filas = comparar(MUNICIPIOS, _cifras(), [])
    assert [f.indicador for f in filas] == ["I-010", "I-061"]
    fila = filas[0]
    assert fila.periodo == "2025" and fila.es_estatal is False
    assert [(v.territorio, v.valor, v.presentacion) for v in fila.valores] == [
        ("32001", Decimal("50.7"), "municipal"),
        ("32002", Decimal("48.1"), "municipal"),
    ]


def test_indicador_que_falta_en_un_municipio_queda_sin_dato() -> None:
    cifras = _cifras()
    cifras["32002"] = [_cifra("I-010", "32002", "2025", "48.1")]  # sin I-061
    filas = comparar(MUNICIPIOS, cifras, [], sin_dato=[{"indicador": "I-061", "motivo": "sin remesas"}])
    fila = next(f for f in filas if f.indicador == "I-061")
    assert fila.valores[0].valor == Decimal("100")
    assert fila.valores[1].valor is None and fila.valores[1].presentacion == "sin_dato"
    assert fila.valores[1].motivo == "sin remesas"


def test_indicador_solo_estatal_se_muestra_como_dato_estatal() -> None:
    estatales = [_cifra("I-018", "32", "2025-T1", "2.5")]
    filas = comparar(MUNICIPIOS, _cifras(), estatales)
    fila = next(f for f in filas if f.indicador == "I-018")
    assert fila.es_estatal is True
    assert fila.periodo == "2025-T1"
    assert [(v.valor, v.presentacion) for v in fila.valores] == [
        (Decimal("2.5"), "estatal"),
        (Decimal("2.5"), "estatal"),
    ]


def test_periodo_distinto_usa_el_que_comparten_mas_territorios() -> None:
    cifras = {
        "32001": [_cifra("I-010", "32001", "2025", "50.7", date(2025, 6, 1))],
        "32002": [_cifra("I-010", "32002", "2024", "48.1", date(2024, 6, 1))],
        "32003": [_cifra("I-010", "32003", "2025", "49.0", date(2025, 6, 1))],
    }
    filas = comparar(["32001", "32002", "32003"], cifras, [])
    assert filas[0].periodo == "2025"
    assert filas[0].valores[1].valor is None  # 32002 trae 2024, no 2025
    assert filas[0].valores[1].motivo == "No hay cifra de 2025; su cifra más reciente es de 2024"


def test_busca_un_periodo_anterior_que_todos_comparten() -> None:
    # 32001 ya trae 2025, pero 32002 solo llega a 2024: se compara en 2024, que tienen los dos.
    cifras = {
        "32001": [_cifra("I-010", "32001", "2025", "50.7"), _cifra("I-010", "32001", "2024", "49.0")],
        "32002": [_cifra("I-010", "32002", "2024", "48.1")],
    }
    fila = comparar(MUNICIPIOS, cifras, [])[0]
    assert fila.periodo == "2024"
    assert [(v.territorio, v.valor) for v in fila.valores] == [
        ("32001", Decimal("49.0")),
        ("32002", Decimal("48.1")),
    ]


def test_empate_de_periodos_usa_el_mas_reciente() -> None:
    cifras = {
        "32001": [_cifra("I-010", "32001", "2025", "50.7")],
        "32002": [_cifra("I-010", "32002", "2024", "48.1")],
    }
    fila = comparar(MUNICIPIOS, cifras, [])[0]
    assert fila.periodo == "2025"
    assert fila.valores[1].presentacion == "sin_dato"


def test_otra_metodologia_en_el_mismo_periodo_no_se_mezcla() -> None:
    cifras = {
        "32001": [_cifra("I-010", "32001", "2025", "50.7", version="2025")],
        "32002": [_cifra("I-010", "32002", "2025", "48.1", version="2024")],
        "32003": [_cifra("I-010", "32003", "2025", "49.0", version="2025")],
    }
    fila = comparar(["32001", "32002", "32003"], cifras, [])[0]
    assert fila.valores[1].valor is None
    assert "otra metodología (2024)" in (fila.valores[1].motivo or "")


def test_las_marcas_de_calidad_viajan_con_el_valor() -> None:
    cifras = {
        "32001": [_cifra("I-010", "32001", "2025", "50.7", marcas=("cuestionado",))],
        "32002": [_cifra("I-010", "32002", "2025", "48.1", cv="31")],  # CV alto: precisión baja
    }
    fila = comparar(MUNICIPIOS, cifras, [])[0]
    assert fila.valores[0].marcas == ("cuestionado",)
    assert fila.valores[1].marcas == ("precision_baja",)  # la marca sale del CV aunque no venga en el dato


def test_una_cifra_estatal_tambien_lleva_sus_marcas() -> None:
    estatales = [_cifra("I-018", "32", "2025-T1", "2.5", cv="40")]
    fila = next(f for f in comparar(MUNICIPIOS, _cifras(), estatales) if f.indicador == "I-018")
    assert all(v.marcas == ("precision_baja",) for v in fila.valores)


def test_la_cifra_estatal_es_la_mas_reciente_sin_importar_el_orden() -> None:
    estatales = [_cifra("I-018", "32", "2025-T1", "2.5"), _cifra("I-018", "32", "2024-T4", "9.9")]
    fila = next(f for f in comparar(MUNICIPIOS, _cifras(), estatales) if f.indicador == "I-018")
    assert fila.periodo == "2025-T1"
    assert fila.valores[0].valor == Decimal("2.5")


def test_municipio_contra_estado_el_estado_es_un_territorio_mas() -> None:
    cifras = {
        "32001": [_cifra("I-018", "32001", "2025-T1", "2.5")],
        "32": [_cifra("I-018", "32", "2025-T1", "2.5")],
    }
    filas = comparar(["32001", "32"], cifras, [])
    assert filas[0].es_estatal is False  # el estado se compara como territorio, no como contexto
    assert [(v.territorio, v.valor) for v in filas[0].valores] == [
        ("32001", Decimal("2.5")),
        ("32", Decimal("2.5")),
    ]


def test_numero_de_territorios_fuera_de_rango_se_detiene() -> None:
    with pytest.raises(ValueError, match="2 y 4"):
        comparar(["32001"], _cifras(), [])
    with pytest.raises(ValueError, match="2 y 4"):
        comparar(["32001", "32002", "32003", "32004", "32005"], _cifras(), [])
    with pytest.raises(ValueError, match="repetidos"):
        comparar(["32001", "32001"], _cifras(), [])


@dataclass
class LectorFalso:
    cifras: dict[str, list[CifraLeida]] = field(default_factory=_cifras)
    estatales: list[CifraLeida] = field(default_factory=list)
    indicadores_lista: list[IndicadorLeido] = field(
        default_factory=lambda: [_indicador("I-010"), _indicador("I-061"), _indicador("I-018")]
    )

    def territorio(self, cvegeo: str) -> TerritorioDetalle | None:
        if cvegeo == "32":
            return TerritorioDetalle("32", "Zacatecas", "entidad", None, None, None, None)
        if cvegeo in ("32001", "32002"):
            return TerritorioDetalle(cvegeo, f"Municipio {cvegeo}", "municipio", "32", None, None, None)
        return None

    def buscar_territorios(
        self, nombre: str | None, clave: str | None, limite: int
    ) -> list[TerritorioResumen]:
        return []

    def ambitos(self) -> list[AmbitoLeido]:
        return []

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
        if cvegeo == "32":
            return list(self.estatales)
        return list(self.cifras.get(cvegeo, []))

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

    def indicadores(self) -> list[IndicadorLeido]:
        return list(self.indicadores_lista)


def test_aplicacion_compara_dos_municipios_con_sus_nombres() -> None:
    lector = LectorFalso(estatales=[_cifra("I-018", "32", "2025-T1", "2.5")])
    resultado = comparar_territorios(["32001", "32002"], None, lector=lector)
    assert [t.nombre for t in resultado.territorios] == ["Municipio 32001", "Municipio 32002"]
    assert [f.indicador for f in resultado.filas] == ["I-010", "I-018", "I-061"]
    assert resultado.filas[1].es_estatal is True
    assert resultado.filas[1].fuente == "INEGI"


def test_aplicacion_filtra_por_indicadores_pedidos() -> None:
    resultado = comparar_territorios(["32001", "32002"], ["I-061"], lector=LectorFalso())
    assert [f.indicador for f in resultado.filas] == ["I-061"]


def test_aplicacion_indicador_pedido_sin_dato_no_se_esconde() -> None:
    lector = LectorFalso()
    resultado = comparar_territorios(
        ["32001", "32002"],
        ["I-061", "I-017"],
        lector=lector,
        sin_dato=[
            {
                "indicador": "I-017",
                "nombre": "Inclusión financiera",
                "motivo": "sin permiso de la CNBV",
                "presentacion": "sin_dato",
            }
        ],
    )
    fila = next(f for f in resultado.filas if f.indicador == "I-017")
    assert fila.nombre == "Inclusión financiera"  # el nombre viene de la semilla de sin dato
    assert all(v.valor is None and v.presentacion == "sin_dato" for v in fila.valores)
    assert fila.motivo == "sin permiso de la CNBV"


def test_aplicacion_territorio_desconocido_es_404() -> None:
    with pytest.raises(NoEncontrado, match="32099"):
        comparar_territorios(["32001", "32099"], None, lector=LectorFalso())
