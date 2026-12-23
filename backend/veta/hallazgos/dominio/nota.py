"""Nota privada de la campaña (`campana.nota`; E5, sesión 2). Puro, sin Django.

Texto libre del operador, suelto o ligado a un territorio, un actor o un hallazgo. Es privado de la campaña
(RT-05) y no es evidencia. Como es texto libre, no se puede impedir que alguien escriba datos de una persona:
la API y la pantalla lo advierten (R2).
"""

LIGADAS = ("territorio", "actor", "hallazgo")
MAXIMO = 4000


class NotaInvalida(ValueError):
    pass


def validar_nota(
    texto: str, ligada_tipo: str | None, ligada_clave: str | None
) -> tuple[str, str | None, str | None]:
    """El texto limpio y su liga. La liga va completa (tipo y clave) o no va."""
    limpio = texto.strip()
    if not limpio:
        raise NotaInvalida("La nota no puede ir vacía")
    if len(limpio) > MAXIMO:
        raise NotaInvalida(f"La nota pasa de {MAXIMO} caracteres")
    if (ligada_tipo is None) != (ligada_clave is None):
        raise NotaInvalida("La liga lleva tipo y clave, o ninguno")
    if ligada_tipo is not None and ligada_tipo not in LIGADAS:
        raise NotaInvalida(f"Una nota se liga a {', '.join(LIGADAS)}; no a «{ligada_tipo}»")
    return limpio, ligada_tipo, ligada_clave
