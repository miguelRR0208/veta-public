"""Normalización del tipo de casilla (D-24) a partir de cómo lo escribe cada archivo del IEEZ.

2021 lo reparte en columnas: `TIPO_CASILLA` es una letra con espacios sueltos («B», « C », «E »),
`ID_CASILLA` el número dentro del tipo y `EXT_CONTIGUA` la contigua de una extraordinaria. La casilla del
voto desde el extranjero (VOTOMEX) viene como «B» con sección 0.

2024 lo escribe en una sola celda: «Básica», «Contigua 3», «Extraordinaria 1», «Extraordinaria 1 Contigua 2»,
«Especial», «Especial RP», «Voto Anticipado 1».

El acta de representación proporcional (`principio = rp`) solo existe en las especiales de diputaciones. En
2024 se lee del texto («Especial RP»); en 2021 la marca `ID_TIPO_CANDIDATURA`, así que la decide el
procesador y la pasa aquí.

`numero` es el número de la casilla dentro de su tipo cuando el archivo lo trae. La básica no lleva número
(hay una por sección), y la especial de 2024 tampoco, porque el archivo no lo publica.
"""

import re
from dataclasses import dataclass

from veta.territorial.dominio.claves import normalizar_nombre

TIPOS = frozenset({"basica", "contigua", "extraordinaria", "especial", "voto_anticipado", "extranjero"})
PRINCIPIOS = frozenset({"mr", "rp"})

_LETRA_2021 = {"B": "basica", "C": "contigua", "E": "extraordinaria", "S": "especial"}

_TEXTO_2024 = [
    (re.compile(r"basica"), "basica"),
    (re.compile(r"contigua (?P<numero>\d+)"), "contigua"),
    (re.compile(r"extraordinaria (?P<numero>\d+)(?: contigua (?P<contigua>\d+))?"), "extraordinaria"),
    (re.compile(r"especial(?: (?P<numero>\d+))?(?P<rp> rp)?"), "especial"),
    (re.compile(r"voto anticipado (?P<numero>\d+)"), "voto_anticipado"),
]


class CasillaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class TipoCasilla:
    tipo: str
    numero: int | None = None
    contigua: int | None = None
    principio: str = "mr"


def _entero(valor: int | str | None, campo: str) -> int | None:
    """Celda numérica que puede venir vacía, como texto o en cero (cero = no aplica)."""
    if valor is None or str(valor).strip() == "":
        return None
    texto = str(valor).strip()
    if not re.fullmatch(r"\d+", texto):
        raise CasillaInvalida(f"{campo} «{valor}» no es un número")
    numero = int(texto)
    return numero or None


def casilla_2021(
    tipo: str,
    id_casilla: int | str | None,
    ext_contigua: int | str | None,
    seccion: int | str | None,
    principio: str = "mr",
) -> TipoCasilla:
    """Tipo de casilla del cómputo de 2021 (`TIPO_CASILLA`, `ID_CASILLA`, `EXT_CONTIGUA`, `SECCION`)."""
    if principio not in PRINCIPIOS:
        raise CasillaInvalida(f"El principio «{principio}» no es mr ni rp")
    letra = tipo.strip().upper()
    if letra not in _LETRA_2021:
        raise CasillaInvalida(f"El tipo de casilla «{tipo}» no es B, C, E ni S")
    if _entero(seccion, "La sección") is None:
        return TipoCasilla("extranjero", principio=principio)
    nombre = _LETRA_2021[letra]
    numero = None if nombre == "basica" else _entero(id_casilla, "ID_CASILLA")
    contigua = _entero(ext_contigua, "EXT_CONTIGUA") if nombre == "extraordinaria" else None
    if nombre != "basica" and numero is None:
        raise CasillaInvalida(f"La casilla «{tipo}» no trae número")
    if principio == "rp" and nombre != "especial":
        raise CasillaInvalida("Solo una casilla especial tiene acta de representación proporcional")
    return TipoCasilla(nombre, numero, contigua, principio)


def casilla_2024(texto: str) -> TipoCasilla:
    """Tipo de casilla del cómputo de 2024 (columna `CASILLA`)."""
    limpio = normalizar_nombre(texto)
    for patron, nombre in _TEXTO_2024:
        encontrado = patron.fullmatch(limpio)
        if encontrado:
            partes = encontrado.groupdict()
            return TipoCasilla(
                nombre,
                _entero(partes.get("numero"), "El número"),
                _entero(partes.get("contigua"), "La contigua"),
                "rp" if partes.get("rp") else "mr",
            )
    raise CasillaInvalida(f"«{texto}» no es un tipo de casilla que se sepa leer")
