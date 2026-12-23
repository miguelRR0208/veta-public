"""Umbrales de calidad de una cifra que usan varios módulos (RT-15, R11). Puro, sin Django.

Una sola definición del umbral de precisión baja: la ingesta marca el valor al cargarlo, el cálculo
de destacados lo excluye y el comparador lo muestra. Si el umbral cambia, cambia aquí y nada más.
"""

from decimal import Decimal

# Coeficiente de variación de 30 % o más: la cifra pasa con la marca `precision_baja` y nunca se oculta.
UMBRAL_CV_PRECISION_BAJA = Decimal(30)
