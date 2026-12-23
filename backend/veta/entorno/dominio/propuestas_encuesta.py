"""Propuestas automáticas de números para el formulario de captura de encuestas (E8, sesión 6; RF-M3-07).

Lee el texto de la nota que difunde una encuesta, las tablas y el texto de su estudio en PDF (o lo que da el
OCR de una página escaneada o de una imagen) y propone filas «actor, métrica, valor» con el lugar exacto de
donde salen. **Nada se guarda solo** (R7): el operador revisa cada propuesta en el formulario, la corrige o la
descarta, y elige el escenario (el texto casi nunca lo nombra). Las reglas no inventan números: cada valor
propuesto está escrito en el texto o en la celda de la que sale.

Cómo se decide cada número del texto:

- **Cuenta** si lleva unidad (`%`, «por ciento», «puntos») o si va solo tras «con», «:» o «,» en una oración
  que ya trae porcentajes. Se descarta si el texto de antes (o justo después) trae una frase de exclusión de
  la semilla: margen de error, nivel de confianza, diferencia, ventaja, «puntos más»…
- **Actor:** la mención más cercana antes del número, desde el número anterior o el último corte de cláusula
  («.» o «;»). Si hay una persona entre las menciones, gana la última persona (en «Díaz, de Morena-PVEM, con
  18 %» el número es de Díaz). Sin mención, se hereda el actor del número anterior si no hubo corte. En una
  lista («- Etiqueta: 31.5%») la etiqueta sin actor conocido se propone tal cual, sin actor.
- **Métrica:** primero una frase «cerca» del número (después y, si no, antes), luego una frase «de párrafo»
  del fragmento o de su encabezado (restringida a ciertos tipos de actor), luego la métrica por defecto del
  tipo de actor; una opción («no sabe», «ninguno») toma la del número anterior.

Las frases, alias, exclusiones y valores por defecto viven en la semilla `propuestas_encuesta.csv`; el piso de
la medición contra los resultados del paquete, en `medicion_propuestas.csv`.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation

from veta.entorno.dominio.semillas import SemillaInvalida

ORIGENES = ("tabla", "texto", "ocr", "ia")
PERSONAS = frozenset({"contendiente", "referente"})
TIPOS_REGLA = ("alias", "metrica", "exclusion", "defecto", "parametro")
ALCANCES = ("cerca", "parrafo")
PARAMETROS = {
    "ventana_despues": 60,
    "ventana_exclusion_despues": 20,
    "max_valor": 100,
    "min_caracteres_pagina": 20,
}

# Números escritos con letra que la prensa usa con «por ciento» o «puntos» (del uno al cien).
_UNIDADES = [
    "cero",
    "uno",
    "dos",
    "tres",
    "cuatro",
    "cinco",
    "seis",
    "siete",
    "ocho",
    "nueve",
    "diez",
    "once",
    "doce",
    "trece",
    "catorce",
    "quince",
    "dieciseis",
    "diecisiete",
    "dieciocho",
    "diecinueve",
    "veinte",
    "veintiuno",
    "veintidos",
    "veintitres",
    "veinticuatro",
    "veinticinco",
    "veintiseis",
    "veintisiete",
    "veintiocho",
    "veintinueve",
]
_DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80}
_DECENAS |= {"noventa": 90}


def _numeros_con_letra() -> dict[str, int]:
    tabla = {palabra: i for i, palabra in enumerate(_UNIDADES)}
    tabla["un"] = 1
    for palabra, valor in _DECENAS.items():
        tabla[palabra] = valor
        for i in range(1, 10):
            tabla[f"{palabra} y {_UNIDADES[i]}"] = valor + i
    tabla["cien"] = 100
    return tabla


NUMEROS_CON_LETRA = _numeros_con_letra()
_LETRA = "|".join(sorted((re.escape(k) for k in NUMEROS_CON_LETRA), key=len, reverse=True))
_UNIDAD = r"\s*(?:%|por\s+ciento\b|puntos?\b(?:\s+porcentuales\b)?)"
_NUMERO = re.compile(
    r"(?<![\w.,±+-])(?P<cifra>\d{1,3}(?:[.,]\d{1,2})?)(?![\d])(?![.,]\d)(?P<unidad>" + _UNIDAD + r")?"
    r"|(?<!\w)(?P<letra>" + _LETRA + r")(?P<unidad_letra>" + _UNIDAD + r")(?!\w)"
)
_CORTE = re.compile(r"(?<!\d)\.(?=\s|$)|;|\n")
_PREVIO_SUELTO = re.compile(r"(?:\bcon|:|,)\s*$")
_MESES = r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"
_TRAS_SUELTO = re.compile(
    r"\s*(?:de\s+(?:" + _MESES + r")|mil\b|millones\b|anos\b|entrevistas\b|secciones\b)"
)
_LISTA = re.compile(r"^\s*(?:[-•*·–]\s*)(?P<etiqueta>[^:]{1,80}):")


# --------------------------------------------------------------------------------------------- utilidades


def plano_mismo_largo(texto: str) -> str:
    """Minúsculas sin acentos, carácter por carácter: las posiciones coinciden con el texto original."""
    salida = []
    for c in texto:
        base = unicodedata.normalize("NFKD", c)
        sin = "".join(x for x in base if not unicodedata.combining(x)) or c
        salida.append(sin[0].lower() if len(sin) >= 1 else c)
    return "".join(salida)


def _frase(frase: str) -> re.Pattern[str]:
    limpia = re.sub(r"\s+", " ", plano_mismo_largo(frase.strip()))
    partes = [re.escape(p) for p in limpia.split(" ")]
    return re.compile(r"(?<!\w)" + r"\s+".join(partes) + r"(?!\w)")


def decimal_de(texto: str) -> Decimal | None:
    limpio = texto.strip().replace("%", "").strip()
    if plano_mismo_largo(limpio) in NUMEROS_CON_LETRA:
        return Decimal(NUMEROS_CON_LETRA[plano_mismo_largo(limpio)])
    if not re.fullmatch(r"-?\d{1,3}(?:[.,]\d{1,2})?", limpio):
        return None
    try:
        return Decimal(limpio.replace(",", "."))
    except InvalidOperation:
        return None


def _mismo_valor(a: Decimal, b: Decimal) -> bool:
    return a.normalize() == b.normalize()


# ----------------------------------------------------------------------------------------------- reglas


@dataclass(frozen=True)
class ActorConocido:
    clave: str
    nombre: str
    tipo: str
    patrones: tuple[str, ...] = ()  # expresiones de búsqueda del catálogo, sobre texto plano


@dataclass(frozen=True)
class FraseMetrica:
    metrica: str
    alcance: str  # cerca o parrafo
    tipos: frozenset[str]  # tipos de actor a los que aplica (vacío = todos)
    patron: re.Pattern[str]


@dataclass(frozen=True)
class Reglas:
    alias: tuple[tuple[re.Pattern[str], str], ...]
    tipos: Mapping[str, str]  # actor → tipo
    metricas: tuple[FraseMetrica, ...]
    exclusiones: tuple[re.Pattern[str], ...]
    defectos: Mapping[str, str]  # tipo de actor → métrica
    ventana_despues: int = PARAMETROS["ventana_despues"]
    ventana_exclusion_despues: int = PARAMETROS["ventana_exclusion_despues"]
    max_valor: int = PARAMETROS["max_valor"]
    min_caracteres_pagina: int = PARAMETROS["min_caracteres_pagina"]  # menos: la página va al OCR


def _lista(texto: str) -> list[str]:
    return [p.strip() for p in (texto or "").split(";") if p.strip()]


def leer_reglas(filas: Iterable[Mapping[str, str]], actores: Sequence[ActorConocido]) -> Reglas:
    """Arma las reglas con la semilla y el catálogo de actores (nombre y patrones de búsqueda de cada uno)."""
    tipos = {a.clave: a.tipo for a in actores}
    alias: list[tuple[re.Pattern[str], str]] = []
    for a in actores:
        alias.append((_frase(a.nombre), a.clave))
        sin_apodo = re.sub(r"[«\"“].*?[»\"”]\s*", "", a.nombre)
        if sin_apodo.strip() and sin_apodo != a.nombre:
            alias.append((_frase(sin_apodo), a.clave))
        for patron in a.patrones:
            try:
                alias.append((re.compile(patron), a.clave))
            except re.error as error:
                raise SemillaInvalida(f"patrón de búsqueda de «{a.clave}» inválido: {error}") from error
    metricas: list[FraseMetrica] = []
    exclusiones: list[re.Pattern[str]] = []
    defectos: dict[str, str] = {}
    parametros = dict(PARAMETROS)
    problemas: list[str] = []
    for n, f in enumerate(filas, start=2):
        tipo, clave, alcance = (
            f.get("tipo", "").strip(),
            f.get("clave", "").strip(),
            f.get("alcance", "").strip(),
        )
        frases = _lista(f.get("frases", ""))
        if tipo not in TIPOS_REGLA:
            problemas.append(f"fila {n}: tipo «{tipo}» desconocido")
        elif tipo == "alias":
            # El catálogo de actores se edita en la aplicación: el alias de un actor que no está se ignora.
            if clave in tipos:
                alias.extend((_frase(fr), clave) for fr in frases)
        elif tipo == "metrica":
            if alcance not in ALCANCES:
                problemas.append(f"fila {n}: alcance «{alcance}» (cerca o parrafo)")
            de = frozenset(_lista(f.get("actores", "")))
            metricas.extend(FraseMetrica(clave, alcance, de, _frase(fr)) for fr in frases)
        elif tipo == "exclusion":
            exclusiones.extend(_frase(fr) for fr in frases)
        elif tipo == "defecto":
            for t in _lista(f.get("actores", "")):
                defectos[t] = clave
        else:
            if clave not in PARAMETROS or not (frases and frases[0].isdigit()):
                problemas.append(f"fila {n}: parámetro «{clave}» desconocido o sin número")
            else:
                parametros[clave] = int(frases[0])
        if tipo in ("alias", "metrica", "exclusion") and not frases:
            problemas.append(f"fila {n}: sin frases")
    if problemas:
        raise SemillaInvalida("propuestas_encuesta: " + "; ".join(problemas))
    # Las frases largas primero: «desaprobación» antes que «aprobación», «Morena-PT-PVEM» antes que «Morena».
    alias.sort(key=lambda x: len(x[0].pattern), reverse=True)
    metricas.sort(key=lambda m: len(m.patron.pattern), reverse=True)
    return Reglas(
        tuple(alias),
        tipos,
        tuple(metricas),
        tuple(exclusiones),
        defectos,
        parametros["ventana_despues"],
        parametros["ventana_exclusion_despues"],
        parametros["max_valor"],
        parametros["min_caracteres_pagina"],
    )


# ------------------------------------------------------------------------------------------- propuestas


@dataclass(frozen=True)
class FragmentoTexto:
    referencia: str  # «§12», «titular», «p. 3»
    texto: str


@dataclass(frozen=True)
class TablaPdf:
    pagina: int
    indice: int
    celdas: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Propuesta:
    origen: str  # tabla, texto, ocr o ia (D: ORIGENES)
    referencia: str  # de dónde sale: «§12», «p. 3, tabla 1, fila 4»
    valor: Decimal
    actor: str | None
    etiqueta: str  # cómo aparece el actor en la fuente
    metrica: str | None
    contexto: str  # el pedazo de texto o la fila de la tabla
    bloque: str  # para agrupar en el formulario (un escenario suele ser un bloque)
    pagina: int | None = None
    encabezado: str = ""  # columna de la tabla
    modelo: str = ""  # solo en las de IA


@dataclass(frozen=True)
class _Mencion:
    inicio: int
    fin: int
    actor: str


def _menciones(plano: str, reglas: Reglas) -> list[_Mencion]:
    halladas: list[_Mencion] = []
    ocupado: list[tuple[int, int]] = []
    for patron, actor in reglas.alias:  # ya vienen de la frase más larga a la más corta
        for m in patron.finditer(plano):
            if m.end() == m.start():
                continue
            if any(m.start() < f and i < m.end() for i, f in ocupado):
                continue
            ocupado.append((m.start(), m.end()))
            halladas.append(_Mencion(m.start(), m.end(), actor))
    return sorted(halladas, key=lambda x: x.inicio)


def _metrica_en(texto: str, reglas: Reglas, alcance: str, tipo: str | None) -> str | None:
    for f in reglas.metricas:
        if f.alcance != alcance or (f.tipos and (tipo is None or tipo not in f.tipos)):
            continue
        if f.patron.search(texto):
            return f.metrica
    return None


def _excluido(texto: str, reglas: Reglas) -> bool:
    return any(p.search(texto) for p in reglas.exclusiones)


def _cortes(plano: str) -> list[int]:
    return [m.start() for m in _CORTE.finditer(plano)]


def _ultimo_corte(cortes: Sequence[int], antes_de: int) -> int:
    previos = [c for c in cortes if c < antes_de]
    return previos[-1] + 1 if previos else 0


def _elegir(menciones: Sequence[_Mencion], reglas: Reglas) -> str | None:
    if not menciones:
        return None
    personas = [m for m in menciones if reglas.tipos.get(m.actor) in PERSONAS]
    return (personas or list(menciones))[-1].actor


def _recorte(texto: str, inicio: int, fin: int, margen: int = 80) -> str:
    a, b = max(0, inicio - margen), min(len(texto), fin + margen)
    return ("…" if a else "") + texto[a:b].strip() + ("…" if b < len(texto) else "")


def _numeros(plano: str, reglas: Reglas) -> list[tuple[int, int, int, Decimal]]:
    """(inicio, fin del número, fin con unidad, valor) de los números que cuentan como resultado."""
    hay_unidad = re.search(_UNIDAD, plano) is not None
    salida = []
    for m in _NUMERO.finditer(plano):
        if m.group("letra"):
            valor = Decimal(NUMEROS_CON_LETRA[re.sub(r"\s+", " ", m.group("letra"))])
            salida.append((m.start(), m.start("unidad_letra"), m.end(), valor))
            continue
        cifra = decimal_de(m.group("cifra"))
        if cifra is None or cifra > reglas.max_valor:
            continue
        if not m.group("unidad"):
            previo = plano[max(0, m.start() - 6) : m.start()]
            if not (hay_unidad and _PREVIO_SUELTO.search(previo)) or _TRAS_SUELTO.match(plano, m.end()):
                continue
        salida.append((m.start(), m.end("cifra"), m.end(), cifra))
    return salida


def del_texto(
    fragmentos: Sequence[FragmentoTexto], reglas: Reglas, *, origen: str = "texto", pagina: int | None = None
) -> list[Propuesta]:
    """Propuestas de los fragmentos de una nota (o de las líneas de una página). Una por actor, métrica y
    valor: el titular y el párrafo que lo repite dan una sola."""
    propuestas: list[Propuesta] = []
    vistas: set[tuple[str, str, Decimal]] = set()
    # Los fragmentos que no son renglones de lista desde la lista anterior: dan contexto a la que sigue.
    encabezado = ""
    bloque = ""
    venia_lista = False
    for frag in fragmentos:
        plano = plano_mismo_largo(frag.texto)
        lista = _LISTA.match(plano)
        if not lista:
            if venia_lista or not encabezado:
                encabezado, bloque = plano, frag.referencia
            else:
                encabezado += "\n" + plano
        elif not bloque:
            bloque = frag.referencia
        venia_lista = bool(lista)
        menciones = _menciones(plano, reglas)
        cortes = _cortes(plano)
        anterior_fin = 0
        anterior_actor: str | None = None
        anterior_metrica: str | None = None
        numeros = _numeros(plano, reglas)
        for i, (inicio, fin_cifra, fin, valor) in enumerate(numeros):
            desde = max(anterior_fin, _ultimo_corte(cortes, inicio))
            antes = plano[desde:inicio]
            siguiente = numeros[i + 1][0] if i + 1 < len(numeros) else len(plano)
            corte_despues = next((c for c in cortes if c >= fin), len(plano))
            despues = plano[fin : min(siguiente, corte_despues, fin + reglas.ventana_despues)]
            # La exclusión de después incluye la unidad («siete puntos más»).
            justo_despues = plano[fin_cifra : min(corte_despues, fin + reglas.ventana_exclusion_despues)]
            if _excluido(antes, reglas) or _excluido(justo_despues, reglas):
                anterior_fin = fin
                continue
            en_tramo = [m for m in menciones if desde <= m.inicio and m.fin <= inicio]
            actor = _elegir(en_tramo, reglas)
            hubo_corte = any(anterior_fin <= c < inicio for c in cortes)
            if actor is None and not hubo_corte and anterior_actor is not None and not lista:
                actor = anterior_actor
            etiqueta = ""
            if lista:
                etiqueta = frag.texto[lista.start("etiqueta") : lista.end("etiqueta")].strip()
                if actor is None:
                    con_metrica = _metrica_en(plano_mismo_largo(etiqueta), reglas, "cerca", None)
                    personas = [
                        m for m in _menciones(encabezado, reglas) if reglas.tipos.get(m.actor) in PERSONAS
                    ]
                    if con_metrica and len({m.actor for m in personas}) == 1:
                        actor = personas[0].actor
            elif actor is None:
                anterior_fin = fin
                continue
            if actor is not None and not etiqueta:
                m = next((x for x in reversed(en_tramo) if x.actor == actor), None)
                etiqueta = frag.texto[m.inicio : m.fin] if m else actor
            tipo = reglas.tipos.get(actor) if actor else None
            metrica = (
                _metrica_en(despues, reglas, "cerca", tipo)
                or _metrica_en(antes, reglas, "cerca", tipo)
                or _metrica_en(plano, reglas, "parrafo", tipo)
                or (_metrica_en(encabezado, reglas, "parrafo", tipo) if lista else None)
            )
            if metrica is None and tipo == "opcion":
                metrica = anterior_metrica
            if metrica is None and tipo is not None:
                metrica = reglas.defectos.get(tipo)
            anterior_fin, anterior_actor, anterior_metrica = fin, actor, metrica or anterior_metrica
            clave = (actor or plano_mismo_largo(etiqueta), metrica or "", valor)
            if clave in vistas:
                continue
            vistas.add(clave)
            propuestas.append(
                Propuesta(
                    origen=origen,
                    referencia=frag.referencia,
                    valor=valor,
                    actor=actor,
                    etiqueta=etiqueta,
                    metrica=metrica,
                    contexto=_recorte(frag.texto, inicio, fin),
                    bloque=bloque or frag.referencia,
                    pagina=pagina,
                )
            )
    return propuestas


def _actor_de(etiqueta: str, reglas: Reglas) -> str | None:
    return _elegir(_menciones(plano_mismo_largo(etiqueta), reglas), reglas)


def de_tablas(tablas: Sequence[TablaPdf], reglas: Reglas) -> list[Propuesta]:
    """Una propuesta por celda numérica (de 0 al máximo) de cada tabla. La primera fila es el encabezado; si
    los actores están en el encabezado y no en la primera columna, la tabla se lee traspuesta."""
    propuestas: list[Propuesta] = []
    for t in tablas:
        celdas = [list(f) for f in t.celdas if any(c.strip() for c in f)]
        if len(celdas) < 2:
            continue
        en_columna = sum(1 for f in celdas[1:] if f and _actor_de(f[0], reglas))
        en_encabezado = sum(1 for c in celdas[0][1:] if _actor_de(c, reglas))
        if en_encabezado > en_columna:
            ancho = max(len(f) for f in celdas)
            celdas = [[f[i] if i < len(f) else "" for f in celdas] for i in range(ancho)]
        encabezado = celdas[0]
        titulo = plano_mismo_largo(" ".join(encabezado))
        bloque = f"p. {t.pagina}, tabla {t.indice}"
        for r, fila in enumerate(celdas[1:], start=2):
            if not fila or decimal_de(fila[0]) is not None:
                continue
            etiqueta = re.sub(r"\s+", " ", fila[0]).strip()
            actor = _actor_de(etiqueta, reglas)
            tipo = reglas.tipos.get(actor) if actor else None
            for c, celda in enumerate(fila[1:], start=1):
                valor = decimal_de(celda)
                if valor is None or valor < 0 or valor > reglas.max_valor:
                    continue
                columna = re.sub(r"\s+", " ", encabezado[c] if c < len(encabezado) else "").strip()
                metrica = (
                    _metrica_en(plano_mismo_largo(columna), reglas, "cerca", tipo)
                    or _metrica_en(plano_mismo_largo(etiqueta), reglas, "cerca", tipo)
                    or _metrica_en(titulo, reglas, "parrafo", tipo)
                    or (reglas.defectos.get(tipo) if tipo else None)
                )
                propuestas.append(
                    Propuesta(
                        origen="tabla",
                        referencia=f"{bloque}, fila {r}",
                        valor=valor,
                        actor=actor,
                        etiqueta=etiqueta,
                        metrica=metrica,
                        contexto=" | ".join(x.strip() for x in fila),
                        bloque=bloque,
                        pagina=t.pagina,
                        encabezado=columna,
                    )
                )
    return propuestas


def lineas(texto: str, referencia: str) -> list[FragmentoTexto]:
    """Las líneas de una página (o de lo leído por OCR) como fragmentos con la misma referencia."""
    return [FragmentoTexto(referencia, x) for x in texto.splitlines() if x.strip()]


def marcar_ia(propuestas: Iterable[Propuesta], modelo: str) -> list[Propuesta]:
    return [replace(p, origen="ia", modelo=modelo) for p in propuestas]


def valor_en_fuente(p: Propuesta) -> bool:
    """El valor está escrito en el pedazo del que sale (con cifra o con letra): nada se inventa."""
    plano = plano_mismo_largo(p.contexto)
    for m in re.finditer(r"\d{1,3}(?:[.,]\d{1,2})?", plano):
        v = decimal_de(m.group())
        if v is not None and _mismo_valor(v, p.valor):
            return True
    return any(
        _mismo_valor(Decimal(n), p.valor) and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", plano)
        for k, n in NUMEROS_CON_LETRA.items()
    )


# ---------------------------------------------------------------------------------------------- medición


@dataclass(frozen=True)
class ResultadoConocido:
    actor: str
    metrica: str
    valor: Decimal


@dataclass(frozen=True)
class Medicion:
    resultados: int = 0
    en_fuente: int = 0  # resultados cuyo valor aparece escrito en lo que se leyó (techo de las reglas)
    aciertos_valor: int = 0  # mismo actor y valor
    aciertos_metrica: int = 0  # además, la misma métrica
    propuestas: int = 0
    propuestas_acertadas: int = 0
    sin_actor: int = 0
    faltantes: tuple[ResultadoConocido, ...] = field(default=(), compare=False)

    @staticmethod
    def _razon(a: int, b: int) -> Decimal:
        return (Decimal(a) / Decimal(b)).quantize(Decimal("0.001")) if b else Decimal(0)

    @property
    def cobertura_valor(self) -> Decimal:
        return self._razon(self.aciertos_valor, self.resultados)

    @property
    def cobertura_metrica(self) -> Decimal:
        return self._razon(self.aciertos_metrica, self.resultados)

    @property
    def precision(self) -> Decimal:
        return self._razon(self.propuestas_acertadas, self.propuestas)

    def __add__(self, otra: "Medicion") -> "Medicion":
        return Medicion(
            self.resultados + otra.resultados,
            self.en_fuente + otra.en_fuente,
            self.aciertos_valor + otra.aciertos_valor,
            self.aciertos_metrica + otra.aciertos_metrica,
            self.propuestas + otra.propuestas,
            self.propuestas_acertadas + otra.propuestas_acertadas,
            self.sin_actor + otra.sin_actor,
            self.faltantes + otra.faltantes,
        )


def _escrito(valor: Decimal, plano: str) -> bool:
    for m in re.finditer(r"(?<![\d.,])\d{1,3}(?:[.,]\d{1,2})?(?![\d])", plano):
        v = decimal_de(m.group())
        if v is not None and _mismo_valor(v, valor):
            return True
    return False


def medir(propuestas: Sequence[Propuesta], resultados: Sequence[ResultadoConocido], fuente: str) -> Medicion:
    """Compara las propuestas de una encuesta con sus resultados registrados. Un resultado se acierta si hay
    una propuesta del mismo actor con el mismo valor (cada propuesta acierta a lo más un resultado; primero
    las que también aciertan la métrica)."""
    libres = list(range(len(propuestas)))
    aciertos_valor = aciertos_metrica = 0
    faltantes: list[ResultadoConocido] = []
    pendientes: list[ResultadoConocido] = []
    for exige_metrica in (True, False):
        lista = resultados if exige_metrica else pendientes
        siguientes: list[ResultadoConocido] = []
        for r in lista:
            i = next(
                (
                    i
                    for i in libres
                    if propuestas[i].actor == r.actor
                    and _mismo_valor(propuestas[i].valor, r.valor)
                    and (not exige_metrica or propuestas[i].metrica == r.metrica)
                ),
                None,
            )
            if i is None:
                siguientes.append(r)
                continue
            libres.remove(i)
            aciertos_valor += 1
            aciertos_metrica += 1 if exige_metrica else 0
        if exige_metrica:
            pendientes = siguientes
        else:
            faltantes = siguientes
    plano = plano_mismo_largo(fuente)
    return Medicion(
        resultados=len(resultados),
        en_fuente=sum(1 for r in resultados if _escrito(r.valor, plano)),
        aciertos_valor=aciertos_valor,
        aciertos_metrica=aciertos_metrica,
        propuestas=len(propuestas),
        propuestas_acertadas=len(propuestas) - len(libres),
        sin_actor=sum(1 for p in propuestas if p.actor is None),
        faltantes=tuple(faltantes),
    )


@dataclass(frozen=True)
class Piso:
    cobertura_valor: Decimal
    cobertura_metrica: Decimal
    precision: Decimal


def leer_piso(filas: Iterable[Mapping[str, str]]) -> Piso:
    valores = {f.get("parametro", "").strip(): f.get("valor", "").strip() for f in filas}
    claves = ("cobertura_valor_min", "cobertura_metrica_min", "precision_min")
    if set(valores) != set(claves):
        raise SemillaInvalida(f"medicion_propuestas: se esperaban {list(claves)}, llegaron {sorted(valores)}")
    try:
        numeros = [Decimal(valores[c]) for c in claves]
    except InvalidOperation as error:
        raise SemillaInvalida(f"medicion_propuestas: {error}") from error
    if any(not (0 <= n <= 1) for n in numeros):
        raise SemillaInvalida("medicion_propuestas: los pisos van de 0 a 1")
    return Piso(*numeros)


def bajo_el_piso(m: Medicion, piso: Piso) -> list[str]:
    faltas = []
    for nombre, valor, minimo in (
        ("cobertura de actor y valor", m.cobertura_valor, piso.cobertura_valor),
        ("cobertura con métrica", m.cobertura_metrica, piso.cobertura_metrica),
        ("precisión", m.precision, piso.precision),
    ):
        if valor < minimo:
            faltas.append(f"{nombre}: {valor} < {minimo}")
    return faltas
