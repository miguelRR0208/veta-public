"""Dominio: cruces espaciales entre unidades y territorios (E7, Sesión 3, RT-14, IC-15, ADR-015).

Una unidad espacial (acuífero, núcleo agrario, cobertura móvil) cubre varios territorios. El
cruce guarda, por cada par (unidad, territorio), qué proporción del área de la unidad cae en
ese territorio y con qué método se calculó. La intersección en sí la calcula PostGIS en el
repositorio; aquí solo viven las reglas:

- las proporciones se guardan con 6 decimales (`numeric(7,6)`);
- en cada unidad, las proporciones de sus municipios suman 1 dentro de la tolerancia; si la
  unidad se sale del estado, la suma es menor que 1 y queda como cobertura parcial (no se
  inventa el resto);
- una suma mayor que 1 es imposible: se detiene antes de escribir nada;
- el método es `interseccion_area` para polígonos y `punto_en_poligono` para localidades;
- los cruces se recalculan cuando cambia la versión de la unidad o la del Marco.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal, InvalidOperation

TIPOS_UNIDAD = ("acuifero", "nucleo_agrario", "cobertura_movil", "otro")
METODOS = ("interseccion_area", "punto_en_poligono")

DECIMALES = Decimal("0.000001")
TOLERANCIA_SUMA = Decimal("0.0001")  # cubre el redondeo a 6 decimales de 58 municipios (58 * 0.5e-6)


def proporcion(area_interseccion: Decimal | int, area_unidad: Decimal | int) -> Decimal:
    """Qué parte del área de la unidad cae en el territorio, con 6 decimales."""
    try:
        interseccion = Decimal(area_interseccion)
        unidad = Decimal(area_unidad)
    except InvalidOperation as error:
        raise ValueError("las áreas deben ser números") from error
    if unidad <= 0:
        raise ValueError("el área de la unidad debe ser mayor que cero")
    if interseccion < 0 or interseccion > unidad:
        raise ValueError("la intersección no puede ser negativa ni mayor que el área de la unidad")
    return (interseccion / unidad).quantize(DECIMALES)


def metodo_para(tipo_unidad: str, *, territorio_es_punto: bool) -> str:
    """El método del cruce según el tipo de unidad y del territorio (ADR-015)."""
    if tipo_unidad not in TIPOS_UNIDAD:
        raise ValueError(f"tipo de unidad desconocido: «{tipo_unidad}»")
    return "punto_en_poligono" if territorio_es_punto else "interseccion_area"


def suma_valida(suma: Decimal) -> bool:
    """La suma de proporciones de una unidad: más de cero y no más de 1 (más tolerancia)."""
    return Decimal(0) < suma <= Decimal(1) + TOLERANCIA_SUMA


def cubre_total(suma: Decimal) -> bool:
    """La unidad queda cubierta por completo dentro de la tolerancia."""
    return abs(suma - Decimal(1)) <= TOLERANCIA_SUMA


def validar_suma[T](proporciones: Mapping[T, Decimal]) -> bool:
    """Valida la suma de las proporciones de una unidad; devuelve si la cubre por completo.

    Se detiene si la suma es imposible (cero o mayor que 1 más tolerancia): una suma así no es
    un redondeo, es un cruce mal calculado.
    """
    suma = sum(proporciones.values(), Decimal(0))
    if not suma_valida(suma):
        raise ValueError(f"las proporciones suman {suma}: no pueden ser cero ni pasar de 1")
    return cubre_total(suma)


def hay_que_recalcular(par: tuple[int, int], calculados: Iterable[tuple[int, int]]) -> bool:
    """Hay que recalcular si el par (versión de la unidad, versión del Marco) no se calculó."""
    return par not in set(calculados)
