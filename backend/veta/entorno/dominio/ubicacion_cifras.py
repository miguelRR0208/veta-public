"""Dónde está escrita cada cifra citada en su documento (8 dic 2026; puro, sin Django).

Decisión del usuario: el fragmento que se cita como respaldo de una cifra es **el que contiene la cifra**;
si no, no hay argumento para citarlo. Hasta ahora la cifra heredaba el párrafo de su afirmación, y cuando la
afirmación resume varios párrafos (o está mal ligada) el visor mostraba un párrafo sin la cifra.

Al importar, la cifra se busca en este orden y se queda con el primer párrafo que la contiene:

1. el párrafo de su afirmación (`afirmacion`);
2. los demás párrafos del documento, del más cercano al más lejano (`vecino` si está junto al de la
   afirmación, `documento` si está más lejos). Fuera del párrafo de la afirmación, el párrafo debe nombrar
   además la unidad o el indicador («por ciento», «pesos», «homicidios»…), para no confundir un «4»
   cualquiera con la cifra.

Si no aparece en ningún párrafo queda `no_aparece` (entra con aviso y la pantalla lo dice), y si el documento
no trae texto, `sin_texto`.

Las cantidades se leen como se escriben en español, en cifras, en palabras o mezcladas: «1,100», «mil cien»,
«4 mil 700 millones», «un millón 600 mil», «19 años y medio». Una unidad con escala («mdp», «millones de
personas») se busca con su valor completo: 7 000 mdp son «7 mil millones de pesos».
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from .fragmentos import Fragmento

AFIRMACION = "afirmacion"
VECINO = "vecino"
DOCUMENTO = "documento"
NO_APARECE = "no_aparece"
SIN_TEXTO = "sin_texto"
UBICACIONES = (AFIRMACION, VECINO, DOCUMENTO, NO_APARECE, SIN_TEXTO)
ENCONTRADA = frozenset({AFIRMACION, VECINO, DOCUMENTO})

PALABRAS = {
    "cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
    "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
    "veintiun": 21, "veintiuno": 21, "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
    "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
    "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300,
    "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500, "quinientas": 500,
    "seiscientos": 600, "seiscientas": 600, "setecientos": 700, "setecientas": 700, "ochocientos": 800,
    "ochocientas": 800, "novecientos": 900, "novecientas": 900,
}  # fmt: skip
# «un» o «una» solos son artículos, no cifras: solo cuentan dentro de una cantidad («un millón»).
ARTICULOS = frozenset({"un", "una", "uno"})
MILLONES = {"millon": 10**6, "millones": 10**6, "billon": 10**12, "billones": 10**12}
ABREVIATURAS = {"mdp": 10**6, "mdd": 10**6, "mmdp": 10**9, "mmdd": 10**9}
# Palabras de la unidad o del indicador demasiado generales para confirmar que un párrafo habla de la cifra.
GENERICAS = frozenset(
    {"anual", "anuales", "total", "monto", "potencial", "propias", "numero", "menos", "cerca", "personas"}
)

_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[a-zñ]+")


@dataclass(frozen=True)
class Ubicacion:
    como: str
    localizador: str | None  # el párrafo que contiene la cifra; nulo si no aparece o no hay texto


def normalizar(texto: str) -> str:
    """Minúsculas y sin acentos, conservando dígitos, puntos, comas y «%»."""
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _digitos(token: str) -> set[Decimal]:
    """Lecturas posibles de un número con separadores: «1,100» es mil cien y «12,9» es doce punto nueve."""
    lecturas: set[Decimal] = set()
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", token):
        lecturas.add(Decimal(re.sub(r"[.,]", "", token)))
    m = re.fullmatch(r"(\d{1,3}(?:([.,])\d{3})+)([.,])(\d+)", token)
    if m and m.group(2) != m.group(3):
        lecturas.add(Decimal(re.sub(r"[.,]", "", m.group(1)) + "." + m.group(4)))
    if re.fullmatch(r"\d+[.,]\d+", token):
        lecturas.add(Decimal(token.replace(",", ".")))
    if token.isdigit():
        lecturas.add(Decimal(token))
    return lecturas


def _cabe(actual: Decimal, v: Decimal) -> bool:
    """«3 mil 650» y «ciento veinte» forman una cantidad; «40 45» son dos."""
    if actual == 0:
        return True
    magnitud = Decimal(10) ** len(str(int(v))) if v >= 1 else Decimal(1)
    return actual >= magnitud and actual % magnitud == 0


def _es_inicio(tokens: Sequence[str], i: int) -> bool:
    t = tokens[i]
    if t[0].isdigit() or t == "mil":
        return True
    if t in ARTICULOS:
        siguiente = tokens[i + 1] if i + 1 < len(tokens) else ""
        return siguiente == "mil" or siguiente in MILLONES
    return t in PALABRAS


def cantidades(texto: str) -> set[Decimal]:
    """Todas las cantidades que se pueden leer en el texto: cada número suelto y cada cantidad completa."""
    tokens = _TOKEN.findall(normalizar(texto))
    salida: set[Decimal] = set()
    i = 0
    while i < len(tokens):
        if not _es_inicio(tokens, i):
            i += 1
            continue
        lecturas: set[tuple[Decimal, Decimal]] = {(Decimal(0), Decimal(0))}  # (total, parte en curso)
        j = i
        while j < len(tokens):
            t = tokens[j]
            if t[0].isdigit() or t in PALABRAS:
                valores = _digitos(t) if t[0].isdigit() else {Decimal(PALABRAS[t])}
                if t not in ARTICULOS:
                    salida |= valores
                siguientes = {(tot, act + v) for tot, act in lecturas for v in valores if _cabe(act, v)}
                if not siguientes:
                    break
                lecturas = siguientes
            elif t == "mil":
                lecturas = {(tot, (act or Decimal(1)) * 1000) for tot, act in lecturas}
            elif t in MILLONES:
                lecturas = {((tot + (act or Decimal(1))) * MILLONES[t], Decimal(0)) for tot, act in lecturas}
            elif t in ABREVIATURAS:
                lecturas = {((tot + act) * ABREVIATURAS[t], Decimal(0)) for tot, act in lecturas}
                j += 1
                break
            elif t == "y" and j + 1 < len(tokens) and tokens[j + 1] == "medio":
                lecturas = {(tot, act + Decimal("0.5")) for tot, act in lecturas}
                j += 2
                break
            elif t == "y" and j + 1 < len(tokens) and tokens[j + 1] in PALABRAS:
                pass  # «treinta y cinco»
            else:
                break
            salida |= {tot + act for tot, act in lecturas if tot + act != 1 or t not in ARTICULOS}
            j += 1
        salida |= {tot + act for tot, act in lecturas if tot + act}
        # «19 años y medio»: una palabra entre la cantidad y «y medio»
        if j + 2 < len(tokens) and tokens[j + 1] == "y" and tokens[j + 2] == "medio":
            salida |= {tot + act + Decimal("0.5") for tot, act in lecturas}
        i = max(j, i + 1)
    return {x.normalize() for x in salida}


def buscado(valor: Decimal, unidad: str) -> Decimal:
    """La cantidad que debe aparecer en el texto: la cifra con la escala de su unidad, si la trae."""
    v = abs(valor)
    u = normalizar(unidad)
    if re.search(r"\b(mmdp|mmdd)\b|mil millones", u):
        v *= 10**9
    elif re.search(r"\b(mdp|mdd)\b|millon", u):
        v *= 10**6
    elif re.search(r"\bmiles\b", u):
        v *= 1000
    return v.normalize()


def raices_de_contexto(unidad: str, indicador: str) -> list[str]:
    """Lo que un párrafo fuera del de la afirmación debe nombrar para aceptar que habla de la cifra."""
    u = normalizar(unidad)
    raices: list[str] = []
    if "%" in u or "por ciento" in u:
        raices += ["%", "por ciento", "porciento"]
    if re.search(r"\bmdp\b|peso", u):
        raices.append("peso")
    if re.search(r"\bmdd\b|dolar", u):
        raices.append("dolar")
    for p in re.findall(r"[a-zñ]+", u) + normalizar(indicador).split("_"):
        if len(p) >= 5 and p not in GENERICAS:
            raices.append(p[:5])
    return raices


def ubicar(
    valor: Decimal,
    maximo: Decimal | None,
    unidad: str,
    indicador: str,
    localizador_afirmacion: str,
    fragmentos: Sequence[Fragmento],
    *,
    con_texto: bool = True,
) -> Ubicacion:
    objetivos = {buscado(valor, unidad)} | ({buscado(maximo, unidad)} if maximo is not None else set())
    raices = raices_de_contexto(unidad, indicador)

    unidad_raiz = next((p[:5] for p in re.findall(r"[a-zñ]+", normalizar(unidad)) if len(p) >= 4), None)
    uno = re.compile(rf"\b(?:un|una|uno)\s+{unidad_raiz}") if unidad_raiz and 1 in objetivos else None

    def contiene(f: Fragmento) -> bool:
        if uno is not None and uno.search(normalizar(f.texto)):
            return True  # «un ataque»: el artículo es la cifra cuando lo sigue la unidad
        return bool(objetivos & cantidades(f.texto))

    def nombra(f: Fragmento) -> bool:
        t = normalizar(f.texto)
        return not raices or any(r in t for r in raices)

    propio = next((f for f in fragmentos if f.localizador == localizador_afirmacion), None)
    if propio is not None and contiene(propio):
        return Ubicacion(AFIRMACION, propio.localizador)
    centro = propio.orden if propio is not None else 0
    candidatos = sorted(
        (f for f in fragmentos if f is not propio and contiene(f) and nombra(f)),
        key=lambda f: (abs(f.orden - centro), f.orden),
    )
    if candidatos:
        f = candidatos[0]
        junto = propio is not None and abs(f.orden - centro) <= 1
        return Ubicacion(VECINO if junto else DOCUMENTO, f.localizador)
    return Ubicacion(NO_APARECE if con_texto else SIN_TEXTO, None)
