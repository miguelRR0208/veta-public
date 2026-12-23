"""Parámetros de cálculo de una campaña (RF-G-05, ADR-017, ADR-024): reglas puras.

Todo número de las fórmulas del Módulo 1 que el SRS no fija es un valor por defecto que la campaña cambia
sin programar (ADR-024). Cada cambio crea una versión nueva (fila nueva de `campana.parametros`); su id es
la versión de la configuración que usan los recálculos como clave de idempotencia. También cambiar las
elecciones de referencia o los indicadores de necesidad crea versión nueva (decisión L, 4 nov, E4).

- Pesos del índice de prioridad: los cuatro suman 100.
- Valores por segmento (D-25) y por cobertura (D-26): entre 0 y 1, uno por cada valor del dominio.
- Base mínima de la cobertura (decisión I, 4 nov, E4): si el déficit de atención se calcula con menos
  documentos que `minimo_documentos_cobertura` (20 por omisión, configurable), se avisa; la fórmula no cambia.
- Color de marca: `#RRGGBB` con contraste de al menos 4.5:1 frente a texto blanco (WCAG); vacío = el de VETA.
- Veda de encuestas (E5, sesión 3; L-05): fecha de la jornada (vacía mientras no se configure) y días de veda
  antes de ella (3 por omisión). Dentro de la veda no se exporta un entregable con encuestas.
- Conversación (E9, sesión 1; ADR-019): alerta cuando una semana llega a `umbral_alerta` veces el promedio
  de las `ventana_alerta_semanas` anteriores y a `minimo_alerta` menciones; por municipio, en bloques de
  `semanas_alerta_municipio` semanas. «Ataque nuevo» mira `dias_ataque_nuevo` días atrás. Posible
  actividad coordinada: `minimo_medios_coordinados` medios en `dias_coordinacion` días. Encuadres que se
  repiten al menos `minimo_encuadre` veces. Temas que nunca son «tema vacío» (`temas_excluidos_vacio`).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

SEGMENTOS = ("base", "disputa", "recuperable", "perdida")  # D-25
COBERTURAS = ("atendido", "solo_de_paso", "solo_de_palabra", "ignorado")  # D-26
REGLAS_REPARTO = ("proporcional", "iguales")  # ADR-017; mismas claves que territorial.dominio.reparto
COLOR_POR_OMISION = "#C8102E"
CONTRASTE_MINIMO = 4.5
PESOS = ("peso_oportunidad", "peso_electoral", "peso_necesidad", "peso_atencion", "peso_quejas")
# Temas de los que nadie propone por su naturaleza (decisión del 11 nov; pendiente desde E5): por omisión,
# configurables por campaña. Son claves del catálogo de temas del discurso.
TEMAS_EXCLUIDOS_VACIO = ("alianza_politica", "critica_gobierno", "proceso_electoral")

_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class ParametrosInvalidos(ValueError):
    pass


def _valor_segmento() -> dict[str, Decimal]:
    return {
        "disputa": Decimal("1"),
        "recuperable": Decimal("0.8"),
        "base": Decimal("0.4"),
        "perdida": Decimal("0.1"),
    }


def _valor_atencion() -> dict[str, Decimal]:
    return {
        "ignorado": Decimal("1"),
        "solo_de_paso": Decimal("0.5"),
        "solo_de_palabra": Decimal("0.5"),
        "atendido": Decimal("0"),
    }


def contraste_con_blanco(color: str) -> float:
    """Razón de contraste WCAG 2 entre el color y el blanco (1 a 21)."""
    if not _COLOR.match(color):
        raise ParametrosInvalidos(f"El color «{color}» no tiene la forma #RRGGBB")

    def lineal(canal: int) -> float:
        c = canal / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    luminancia = 0.2126 * lineal(r) + 0.7152 * lineal(g) + 0.0722 * lineal(b)
    return 1.05 / (luminancia + 0.05)


@dataclass(frozen=True)
class Parametros:
    margen_disputa: Decimal = Decimal("5")
    peso_oportunidad: Decimal = Decimal("40")
    peso_electoral: Decimal = Decimal("25")
    peso_necesidad: Decimal = Decimal("20")
    peso_atencion: Decimal = Decimal("15")
    valor_segmento: Mapping[str, Decimal] = field(default_factory=_valor_segmento)
    valor_atencion: Mapping[str, Decimal] = field(default_factory=_valor_atencion)
    reparto_combinaciones: str = "proporcional"
    ventana_atencion_dias: int = 90
    temas_afinidad: int = 3
    umbral_debilidad: int = 0
    lugares_extremos: int = 3
    percentil_cambio: Decimal = Decimal("90")
    minimo_documentos_cobertura: int = 20
    # Motor de hallazgos (E5, decisiones del 5 nov): ventana del discurso por fecha de publicación, mínimo de
    # afirmaciones para un tema exclusivo, documentos por actor para que las bases sean comparables y días
    # hasta revisar un hallazgo de datos o del discurso.
    ventana_discurso_dias: int = 90
    minimo_afirmaciones_tema: int = 3
    minimo_documentos_comparable: int = 20
    dias_caducidad_datos: int = 180
    dias_caducidad_discurso: int = 30
    color_marca: str | None = None
    # Entregables (E5, sesión 3; L-05): la veda va de `dias_veda` días antes de la jornada hasta la jornada.
    fecha_jornada: date | None = None
    dias_veda: int = 3
    # Conversación del Módulo 3 (E9, sesión 1; decisiones del 11 nov).
    umbral_alerta: Decimal = Decimal("2")
    ventana_alerta_semanas: int = 2
    minimo_alerta: int = 3
    semanas_alerta_municipio: int = 4
    dias_ataque_nuevo: int = 90
    minimo_medios_coordinados: int = 3
    dias_coordinacion: int = 2
    minimo_encuadre: int = 2
    temas_excluidos_vacio: tuple[str, ...] = TEMAS_EXCLUIDOS_VACIO
    # Gira y demanda (E11, decisiones del 12 nov): quejas publicadas en la prioridad (0 por omisión hasta
    # que haya demanda capturada), cuántos municipios son «prioritarios» (los N primeros del índice),
    # meses de la demanda (0 = todo) y documentos (de todos los medios, C-19) para una coincidencia con un
    # indicador.
    peso_quejas: Decimal = Decimal("0")
    prioritarios_n: int = 10
    meses_demanda: int = 12
    minimo_documentos_dolor: int = 3

    def __post_init__(self) -> None:
        if not Decimal(0) <= self.margen_disputa <= Decimal(100):
            raise ParametrosInvalidos("El margen de disputa va de 0 a 100 puntos")
        pesos = [getattr(self, p) for p in PESOS]
        if any(p < 0 for p in pesos):
            raise ParametrosInvalidos("Ningún peso de la prioridad puede ser negativo")
        if sum(pesos) != Decimal(100):
            raise ParametrosInvalidos(f"Los pesos de la prioridad deben sumar 100; suman {sum(pesos)}")
        _validar_valores(self.valor_segmento, SEGMENTOS, "segmento")
        _validar_valores(self.valor_atencion, COBERTURAS, "cobertura")
        if self.reparto_combinaciones not in REGLAS_REPARTO:
            raise ParametrosInvalidos(f"El reparto debe ser uno de {list(REGLAS_REPARTO)}")
        if self.ventana_atencion_dias < 1:
            raise ParametrosInvalidos("La ventana de atención es de al menos un día")
        if self.temas_afinidad < 1:
            raise ParametrosInvalidos("La afinidad necesita al menos un tema")
        if not 0 <= self.umbral_debilidad < self.temas_afinidad:
            raise ParametrosInvalidos("El umbral de debilidad va de 0 al número de temas de afinidad menos 1")
        if self.lugares_extremos < 1:
            raise ParametrosInvalidos("Los lugares extremos son al menos 1")
        if not Decimal(0) < self.percentil_cambio < Decimal(100):
            raise ParametrosInvalidos("El percentil de cambio fuerte va entre 0 y 100, sin incluirlos")
        if self.minimo_documentos_cobertura < 0:
            raise ParametrosInvalidos("El mínimo de documentos de la cobertura no puede ser negativo")
        if self.ventana_discurso_dias < 1:
            raise ParametrosInvalidos("La ventana del discurso es de al menos un día")
        if self.minimo_afirmaciones_tema < 1:
            raise ParametrosInvalidos("Un tema exclusivo necesita al menos una afirmación")
        if self.minimo_documentos_comparable < 0:
            raise ParametrosInvalidos("El mínimo de documentos para comparar no puede ser negativo")
        if self.dias_caducidad_datos < 1 or self.dias_caducidad_discurso < 1:
            raise ParametrosInvalidos("Un hallazgo caduca al menos un día después de su fecha")
        if self.dias_veda < 0:
            raise ParametrosInvalidos("Los días de veda no pueden ser negativos")
        self._validar_conversacion()
        if self.prioritarios_n < 1:
            raise ParametrosInvalidos("Los municipios prioritarios son al menos uno")
        if self.meses_demanda < 0:
            raise ParametrosInvalidos("Los meses de la demanda no pueden ser negativos (0 = todo)")
        if self.minimo_documentos_dolor < 1:
            raise ParametrosInvalidos("Una coincidencia de demanda necesita al menos un documento")
        if self.color_marca is not None and contraste_con_blanco(self.color_marca) < CONTRASTE_MINIMO:
            raise ParametrosInvalidos(
                f"El color {self.color_marca} no tiene contraste de {CONTRASTE_MINIMO}:1 con texto blanco"
            )

    def _validar_conversacion(self) -> None:
        if self.umbral_alerta <= 0:
            raise ParametrosInvalidos("El umbral de la alerta debe ser mayor que cero")
        if self.ventana_alerta_semanas < 1 or self.semanas_alerta_municipio < 1:
            raise ParametrosInvalidos("La alerta compara bloques de al menos una semana")
        if self.minimo_alerta < 0:
            raise ParametrosInvalidos("El mínimo de menciones de una alerta no puede ser negativo")
        if self.dias_ataque_nuevo < 1:
            raise ParametrosInvalidos("La ventana de «ataque nuevo» es de al menos un día")
        if self.minimo_medios_coordinados < 2:
            raise ParametrosInvalidos("La actividad coordinada necesita al menos dos medios")
        if self.dias_coordinacion < 0:
            raise ParametrosInvalidos("Los días de la actividad coordinada no pueden ser negativos")
        if self.minimo_encuadre < 2:
            raise ParametrosInvalidos("Un encuadre se repite al menos dos veces")
        if not isinstance(self.temas_excluidos_vacio, tuple) or not all(
            isinstance(t, str) and t for t in self.temas_excluidos_vacio
        ):
            raise ParametrosInvalidos("Los temas excluidos de «tema vacío» son claves de tema")

    @property
    def color(self) -> str:
        return self.color_marca or COLOR_POR_OMISION

    def como_dict(self) -> dict[str, Any]:
        """Valores en tipos JSON (los decimales como texto) para la bitácora y el detalle del cambio."""
        return {f.name: _a_json(getattr(self, f.name)) for f in fields(self)}

    def diferencias(self, otros: "Parametros") -> dict[str, dict[str, Any]]:
        antes, despues = self.como_dict(), otros.como_dict()
        return {k: {"antes": antes[k], "despues": despues[k]} for k in antes if antes[k] != despues[k]}


def _validar_valores(valores: Mapping[str, Decimal], claves: tuple[str, ...], que: str) -> None:
    if set(valores) != set(claves):
        raise ParametrosInvalidos(f"El valor por {que} necesita exactamente {list(claves)}")
    if any(not Decimal(0) <= v <= Decimal(1) for v in valores.values()):
        raise ParametrosInvalidos(f"Cada valor por {que} va de 0 a 1")


def _a_json(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        # Sin notación científica: Decimal("40").normalize() da 4E+1.
        return format(valor.to_integral_value(), "f") if valor == valor.to_integral() else str(valor)
    if isinstance(valor, Mapping):
        return {k: _a_json(v) for k, v in sorted(valor.items())}
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, tuple):
        return list(valor)
    return valor


def _decimal(valor: Any, campo: str) -> Decimal:
    try:
        return Decimal(str(valor))
    except (InvalidOperation, ValueError) as error:
        raise ParametrosInvalidos(f"«{campo}» debe ser un número") from error


_DECIMALES = {"margen_disputa", "percentil_cambio", "umbral_alerta", *PESOS}
_ENTEROS = {
    "ventana_atencion_dias",
    "temas_afinidad",
    "umbral_debilidad",
    "lugares_extremos",
    "minimo_documentos_cobertura",
    "ventana_discurso_dias",
    "minimo_afirmaciones_tema",
    "minimo_documentos_comparable",
    "dias_caducidad_datos",
    "dias_caducidad_discurso",
    "dias_veda",
    "ventana_alerta_semanas",
    "minimo_alerta",
    "semanas_alerta_municipio",
    "dias_ataque_nuevo",
    "minimo_medios_coordinados",
    "dias_coordinacion",
    "minimo_encuadre",
    "prioritarios_n",
    "meses_demanda",
    "minimo_documentos_dolor",
}
_MAPAS = {"valor_segmento", "valor_atencion"}


def _fecha(valor: Any) -> date | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor))
    except ValueError as error:
        raise ParametrosInvalidos("«fecha_jornada» debe ser una fecha AAAA-MM-DD") from error


def _claves(valor: Any, campo: str) -> tuple[str, ...]:
    if isinstance(valor, str) or not isinstance(valor, (list, tuple, set, frozenset)):
        raise ParametrosInvalidos(f"«{campo}» debe ser una lista de claves")
    claves = [str(v).strip() for v in valor]
    if any(not c for c in claves):
        raise ParametrosInvalidos(f"«{campo}» no admite claves vacías")
    return tuple(sorted(set(claves)))


def desde_valores(base: Parametros, cambios: Mapping[str, Any]) -> Parametros:
    """Aplica cambios en tipos simples (texto, número, dict) sobre unos parámetros y valida el resultado."""
    conocidos = {f.name for f in fields(Parametros)}
    desconocidos = set(cambios) - conocidos
    if desconocidos:
        raise ParametrosInvalidos(f"Parámetros desconocidos: {sorted(desconocidos)}")
    valores: dict[str, Any] = {f.name: getattr(base, f.name) for f in fields(Parametros)}
    for campo, valor in cambios.items():
        if campo in _DECIMALES:
            valores[campo] = _decimal(valor, campo)
        elif campo in _ENTEROS:
            try:
                valores[campo] = int(valor)
            except (TypeError, ValueError) as error:
                raise ParametrosInvalidos(f"«{campo}» debe ser un entero") from error
        elif campo in _MAPAS:
            if not isinstance(valor, Mapping):
                raise ParametrosInvalidos(f"«{campo}» debe ser un diccionario")
            valores[campo] = {str(k): _decimal(v, f"{campo}.{k}") for k, v in valor.items()}
        elif campo == "temas_excluidos_vacio":
            valores[campo] = _claves(valor, campo)
        elif campo == "fecha_jornada":
            valores[campo] = _fecha(valor)
        elif campo == "color_marca":
            texto = str(valor or "").strip()
            valores[campo] = texto.upper() or None
        else:
            valores[campo] = str(valor)
    return Parametros(**valores)
