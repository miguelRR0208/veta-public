"""Captura de encuestas publicadas dentro de VETA y detección de posibles encuestas (E8, sesión 4).

Código puro.

VETA no hace encuestas propias (R10): registra las que publican otros. La captura es humana (R7): el operador
escribe la ficha técnica y los resultados (M-06) o los transcribe del estudio en PDF (M-05, IC-05: cada
número puede guardar la página de la que sale). Decisiones del usuario del 10 nov 2026:

- **Mismas tablas.** Lo capturado entra a `oro.encuesta` y `oro.encuesta_resultado` como las del paquete, con
  su propia versión (conjunto «Captura de encuestas»). Un paquete nuevo no lo cambia ni lo retira.
- **Clave** con el formato del prototipo: `enc_<casa>_<mes><aa>` (p. ej. `enc_enkoll_oct26`), con la clave
  corta de la casa del catálogo `oro.casa_encuestadora`. Si ya existe, se agrega `_2`, `_3`…
- **Validación** (RT-18): lo que no se puede guardar se detiene con todos sus motivos juntos; lo dudoso pasa
  con aviso (sumas por encima de 100, buena más mala por encima de 100).
- **Registro ante la autoridad:** el sitio del IEEZ no se automatiza; el operador lo confirma a mano y, si
  dice IEEZ o INE, deja la evidencia (URL del registro o descripción del estudio que bajó).
- **Posibles encuestas:** una nota de la prensa ya recolectada que menciona un término de encuesta y una casa
  conocida (o varios porcentajes) va a una bandeja para que el operador la capture, la ligue a una encuesta ya
  registrada o la descarte. Se sugiere la encuesta que podría ser la misma (misma casa, fechas cercanas):
  cinco medios suelen publicar la misma encuesta. Nada se captura solo.
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from veta.entorno.dominio.captura import CapturaInvalida
from veta.entorno.dominio.semillas import SemillaInvalida

__all__ = ["CapturaInvalida"]

MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
SALDO_PUBLICADO, BUENA, MALA = "saldo_publicado", "opinion_buena", "opinion_mala"
REGISTROS_CON_EVIDENCIA = ("ieez", "ine")
GRUPOS_QUE_SUMAN = ("candidato", "partido")  # en un mismo escenario y métrica no deberían pasar de 100
CIEN = Decimal(100)
HOLGURA_SUMA = Decimal("0.5")  # redondeo de la casa: 100.4 no es aviso
_CLAVE_CASA = re.compile(r"^[a-z0-9]+$")
CLAVE_ESCENARIO = re.compile(r"^[a-z0-9_]+$")


# ---------------------------------------------------------------------------------------------- texto


def plano(texto: str) -> str:
    """Minúsculas sin acentos y con espacios simples (para comparar nombres y buscar términos)."""
    sin = unicodedata.normalize("NFKD", texto)
    sin = "".join(c for c in sin if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin.lower()).strip()


def _patron(frase: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9]){re.escape(plano(frase))}(?![a-z0-9])")


# ---------------------------------------------------------------------------------------------- semillas


@dataclass(frozen=True)
class Casa:
    clave: str  # corta, para la clave de la encuesta (enc_<clave>_<mes><aa>)
    nombre: str
    alias: tuple[str, ...] = ()

    def nombres(self) -> tuple[str, ...]:
        return (self.nombre, *self.alias)


@dataclass(frozen=True)
class ReglasDeteccion:
    terminos: tuple[str, ...]
    min_porcentajes: int  # sin casa conocida, cuántos porcentajes hacen falta junto al término
    ventana_dias: int  # distancia máxima entre la nota y la encuesta para sugerir que es la misma
    max_mb_estudio: int


def leer_casas(filas: Iterable[Mapping[str, str]]) -> list[Casa]:
    casas: list[Casa] = []
    vistas: set[str] = set()
    nombres: dict[str, str] = {}
    for n, f in enumerate(filas, start=2):
        clave = (f.get("clave") or "").strip()
        nombre = (f.get("nombre") or "").strip()
        alias = tuple(a.strip() for a in (f.get("alias") or "").split(";") if a.strip())
        if not _CLAVE_CASA.match(clave):
            raise SemillaInvalida(
                f"casas_encuestadoras, fila {n}: clave «{clave}» (solo minúsculas y dígitos)"
            )
        if clave in vistas:
            raise SemillaInvalida(f"casas_encuestadoras: «{clave}» está repetida")
        if not nombre:
            raise SemillaInvalida(f"casas_encuestadoras, fila {n}: falta el nombre")
        for x in (nombre, *alias):
            otra = nombres.setdefault(plano(x), clave)
            if otra != clave:
                raise SemillaInvalida(f"casas_encuestadoras: «{x}» nombra a «{otra}» y a «{clave}»")
        vistas.add(clave)
        casas.append(Casa(clave, nombre, alias))
    return casas


def leer_reglas(filas: Iterable[Mapping[str, str]]) -> ReglasDeteccion:
    valores = {(f.get("parametro") or "").strip(): (f.get("valor") or "").strip() for f in filas}
    esperados = {"terminos", "min_porcentajes", "ventana_dias", "max_mb_estudio"}
    if set(valores) != esperados:
        faltan, sobran = esperados - set(valores), set(valores) - esperados
        raise SemillaInvalida(f"deteccion_encuestas: faltan {sorted(faltan)}, sobran {sorted(sobran)}")
    terminos = tuple(t.strip() for t in valores["terminos"].split(";") if t.strip())
    if not terminos:
        raise SemillaInvalida("deteccion_encuestas: «terminos» está vacío")
    try:
        enteros = {k: int(valores[k]) for k in ("min_porcentajes", "ventana_dias", "max_mb_estudio")}
    except ValueError as error:
        raise SemillaInvalida(f"deteccion_encuestas: {error}") from error
    if min(enteros.values()) < 1:
        raise SemillaInvalida("deteccion_encuestas: los números deben ser positivos")
    return ReglasDeteccion(
        terminos, enteros["min_porcentajes"], enteros["ventana_dias"], enteros["max_mb_estudio"]
    )


def casa_de(nombre: str, casas: Iterable[Casa]) -> str | None:
    """La clave de la casa cuyo nombre o alias coincide (sin acentos ni mayúsculas); None si no se conoce."""
    buscado = plano(nombre)
    for c in casas:
        if any(plano(x) == buscado for x in c.nombres()):
            return c.clave
    return None


# ---------------------------------------------------------------------------------------------- captura


@dataclass(frozen=True)
class EntradaFicha:
    casa: str  # clave del catálogo
    cliente: str | None
    levantamiento_inicio: date | None
    levantamiento_fin: date | None
    muestra: int | None
    metodo: str | None
    margen_error: Decimal | None
    registrada_ante: str
    registro_evidencia: str
    metodologia_publica: bool
    fuente_primaria_url: str
    documento: str | None  # doc_id de la nota del medio que la difundió
    coincide_medio: str
    notas: str = ""


@dataclass(frozen=True)
class EntradaResultado:
    escenario: str
    actor: str
    metrica: str
    valor: Decimal
    pagina: int | None = None  # del estudio en PDF (IC-05)
    nota: str = ""
    # Sesión 9: partido o coalición con que la encuesta plantea al candidato (solo si lo dice).
    postulado_por: str | None = None

    def clave(self) -> tuple[str, str, str]:
        return (self.escenario, self.actor, self.metrica)


@dataclass(frozen=True)
class CatalogosEncuesta:
    casas: Mapping[str, Casa]
    escenarios: frozenset[str]
    actores: frozenset[str]
    grupos: Mapping[str, str]  # métrica (D-16) → grupo de la serie
    metodos: frozenset[str]
    registros: frozenset[str]
    coincidencias: frozenset[str]
    partidos: frozenset[str] = frozenset()  # actores de tipo partido o coalición (sesión 9)


@dataclass(frozen=True)
class Evaluacion:
    errores: tuple[str, ...]
    avisos: tuple[str, ...]


def _rango(valor: Decimal, metrica: str) -> bool:
    minimo = -CIEN if metrica == SALDO_PUBLICADO else Decimal(0)
    return minimo <= valor <= CIEN


def evaluar(
    ficha: EntradaFicha,
    resultados: Sequence[EntradaResultado],
    catalogos: CatalogosEncuesta,
    *,
    hoy: date,
    escenarios_nuevos: Iterable[str] = (),
) -> Evaluacion:
    """Todo lo que impide guardar (errores) y lo que pasa con marca (avisos), en orden fijo."""
    errores: list[str] = []
    avisos: list[str] = []
    escenarios = catalogos.escenarios | frozenset(escenarios_nuevos)
    if ficha.casa not in catalogos.casas:
        errores.append(f"casa: «{ficha.casa}» no está en el catálogo de casas encuestadoras")
    if ficha.metodo is not None and ficha.metodo not in catalogos.metodos:
        errores.append(f"metodo: «{ficha.metodo}» no está en el catálogo")
    if ficha.registrada_ante not in catalogos.registros:
        errores.append(f"registrada_ante: «{ficha.registrada_ante}» no está en el catálogo")
    elif ficha.registrada_ante in REGISTROS_CON_EVIDENCIA and not ficha.registro_evidencia.strip():
        errores.append(
            "registro_evidencia: para marcarla registrada hace falta la evidencia (URL del registro o el "
            "estudio que se bajó)"
        )
    if ficha.coincide_medio not in catalogos.coincidencias:
        errores.append(f"coincide_medio: «{ficha.coincide_medio}» no está en el catálogo")
    elif ficha.coincide_medio == "sin_medio" and ficha.documento:
        errores.append("coincide_medio: «sin medio» no admite una nota del medio")
    if not ficha.documento and not ficha.fuente_primaria_url.strip():
        errores.append("fuente: hace falta la nota del medio que la difundió o la URL de la fuente primaria")
    inicio, fin = ficha.levantamiento_inicio, ficha.levantamiento_fin
    if inicio and fin and inicio > fin:
        errores.append("levantamiento: el inicio es posterior al fin")
    if any(x is not None and x > hoy for x in (inicio, fin)):
        errores.append("levantamiento: la fecha es posterior a hoy")
    if ficha.muestra is not None and ficha.muestra <= 0:
        errores.append("muestra: debe ser mayor que cero")
    if ficha.margen_error is not None and not (Decimal(0) < ficha.margen_error < CIEN):
        errores.append("margen_error: debe estar entre 0 y 100 puntos")
    if not resultados:
        errores.append("resultados: la encuesta no trae ningún resultado")

    vistos: set[tuple[str, str, str]] = set()
    postulaciones: dict[tuple[str, str], str] = {}
    for i, r in enumerate(resultados, start=1):
        donde = f"resultado {i}"
        if r.escenario not in escenarios:
            errores.append(f"{donde}: el escenario «{r.escenario}» no está en el catálogo")
        if r.actor not in catalogos.actores:
            errores.append(f"{donde}: «{r.actor}» no es un actor, partido u opción del catálogo")
        if r.metrica not in catalogos.grupos:
            errores.append(f"{donde}: la métrica «{r.metrica}» no está en el catálogo")
        elif not _rango(r.valor, r.metrica):
            errores.append(f"{donde}: el valor {r.valor} está fuera de rango")
        if r.pagina is not None and r.pagina < 1:
            errores.append(f"{donde}: la página empieza en 1")
        if r.clave() in vistos:
            errores.append(f"{donde}: repite escenario, actor y métrica")
        vistos.add(r.clave())
        if r.postulado_por:
            if r.postulado_por not in catalogos.partidos:
                errores.append(
                    f"{donde}: «{r.postulado_por}» no es un partido o coalición del catálogo (postulado por)"
                )
            elif catalogos.grupos.get(r.metrica) != "candidato":
                errores.append(f"{donde}: «postulado por» solo va en la intención por candidato")
            elif postulaciones.setdefault((r.escenario, r.actor), r.postulado_por) != r.postulado_por:
                errores.append(f"{donde}: {r.actor} tiene dos «postulado por» distintos en «{r.escenario}»")

    por_actor: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(dict)
    sumas: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for r in resultados:
        por_actor[(r.escenario, r.actor)][r.metrica] = r.valor
        if catalogos.grupos.get(r.metrica) in GRUPOS_QUE_SUMAN:
            sumas[(r.escenario, r.metrica)] += r.valor
    for (escenario, actor), m in sorted(por_actor.items()):
        if SALDO_PUBLICADO in m and BUENA in m and MALA in m:
            errores.append(
                f"{actor} en «{escenario}»: hay opinión buena y mala; el saldo se calcula, no se captura"
            )
        elif BUENA in m and MALA in m and m[BUENA] + m[MALA] > CIEN + HOLGURA_SUMA:
            avisos.append(f"{actor} en «{escenario}»: opinión buena más mala suma {m[BUENA] + m[MALA]}")
    for (escenario, metrica), total in sorted(sumas.items()):
        if total > CIEN + HOLGURA_SUMA:
            avisos.append(f"«{escenario}», {metrica}: los resultados suman {total}")
    return Evaluacion(tuple(errores), tuple(avisos))


def validar(
    ficha: EntradaFicha,
    resultados: Sequence[EntradaResultado],
    catalogos: CatalogosEncuesta,
    *,
    hoy: date,
    escenarios_nuevos: Iterable[str] = (),
    errores_previos: Sequence[str] = (),
) -> tuple[str, ...]:
    """Detiene con todos los errores juntos; devuelve los avisos."""
    e = evaluar(ficha, resultados, catalogos, hoy=hoy, escenarios_nuevos=escenarios_nuevos)
    if errores_previos or e.errores:
        raise CapturaInvalida([*errores_previos, *e.errores])
    return e.avisos


def errores_escenarios_nuevos(nuevos: Mapping[str, str], existentes: Iterable[str]) -> list[str]:
    """Un escenario que no está en el catálogo se da de alta con la captura (clave y nombre)."""
    ya = set(existentes)
    errores = []
    for clave, nombre in nuevos.items():
        if clave in ya:
            errores.append(f"escenario nuevo: «{clave}» ya existe")
        elif not CLAVE_ESCENARIO.match(clave) or not nombre.strip():
            errores.append(f"escenario nuevo: «{clave}» necesita clave (minúsculas, dígitos y _) y nombre")
    return errores


def fecha_de_referencia(ficha: EntradaFicha, fecha_nota: date | None, hoy: date) -> date:
    """La que da el mes de la clave: fin del levantamiento, su inicio, la nota o el día de la captura."""
    return ficha.levantamiento_fin or ficha.levantamiento_inicio or fecha_nota or hoy


def clave_encuesta(casa: str, fecha: date, existentes: Iterable[str]) -> str:
    base = f"enc_{casa}_{MESES[fecha.month - 1]}{fecha.year % 100:02d}"
    usadas = set(existentes)
    if base not in usadas:
        return base
    n = 2
    while f"{base}_{n}" in usadas:
        n += 1
    return f"{base}_{n}"


def ids_resultados(
    clave: str,
    resultados: Sequence[EntradaResultado],
    previos: Mapping[tuple[str, str, str], str],
) -> list[str]:
    """Ids estables: al corregir, el mismo escenario, actor y métrica conserva su id; lo nuevo sigue la
    cuenta."""
    patron = re.compile(rf"^{re.escape(clave)}-(\d+)$")
    usados = [int(m.group(1)) for x in previos.values() if (m := patron.match(x))]
    siguiente = max(usados, default=0) + 1
    salida: list[str] = []
    for r in resultados:
        if r.clave() in previos:
            salida.append(previos[r.clave()])
        else:
            salida.append(f"{clave}-{siguiente:03d}")
            siguiente += 1
    return salida


def decimal_o_none(texto: str | None) -> Decimal | None:
    if texto is None or not str(texto).strip():
        return None
    try:
        return Decimal(str(texto).strip().replace(",", "."))
    except InvalidOperation as error:
        raise CapturaInvalida([f"número inválido «{texto}»"]) from error


# ---------------------------------------------------------------------------------------------- detección


@dataclass(frozen=True)
class Deteccion:
    terminos: tuple[str, ...]
    casas: tuple[str, ...]  # claves
    porcentajes: int

    def motivo(self) -> str:
        partes = [f"menciona {', '.join(self.terminos)}"]
        if self.casas:
            partes.append(f"casa: {', '.join(self.casas)}")
        partes.append(f"{self.porcentajes} porcentajes")
        return "; ".join(partes)


_PORCENTAJE = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d{1,2})?\s*(?:%|por ciento)")


def detectar(texto: str, casas: Sequence[Casa], reglas: ReglasDeteccion) -> Deteccion | None:
    """Una nota es posible encuesta si nombra un término de encuesta y una casa conocida, o un término y al
    menos `min_porcentajes` porcentajes. Es una sugerencia para la bandeja, no una captura."""
    t = plano(texto)
    terminos = tuple(x for x in reglas.terminos if _patron(x).search(t))
    if not terminos:
        return None
    encontradas = tuple(c.clave for c in casas if any(_patron(n).search(t) for n in c.nombres()))
    porcentajes = len(_PORCENTAJE.findall(t))
    if not encontradas and porcentajes < reglas.min_porcentajes:
        return None
    return Deteccion(terminos, encontradas, porcentajes)


@dataclass(frozen=True)
class EncuestaConocida:
    clave: str
    casa: str | None  # clave de la casa, si se reconoce
    fecha: date | None  # la de la serie (fin del levantamiento o publicación)


def misma_encuesta(
    casas: Iterable[str], fecha_nota: date | None, conocidas: Iterable[EncuestaConocida], ventana_dias: int
) -> list[str]:
    """Encuestas ya registradas que podrían ser la de la nota: misma casa y fecha dentro de la ventana."""
    claves = set(casas)
    if not claves or fecha_nota is None:
        return []
    margen = timedelta(days=ventana_dias)
    return sorted(
        e.clave
        for e in conocidas
        if e.casa in claves and e.fecha is not None and abs(fecha_nota - e.fecha) <= margen
    )
