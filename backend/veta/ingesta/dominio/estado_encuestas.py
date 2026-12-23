"""Lectura pura de las encuestas de «Mi estado» por **tabulados del INEGI**, no por microdatos (E13, sesión 5;
UI-15, ADR-043; decisión 2 del plan).

Cada lector recibe las filas de una hoja ya abiertas y devuelve una cifra por periodo y variable, sin tocar
disco ni base. La cifra es la que publica el INEGI (el número de la celda, sin recalcular), con su
precisión (error estándar, coeficiente de variación y límites) cuando el tabulado la trae. La cifra nacional
(«Estados Unidos Mexicanos» o «Nacional») sale con la clave `CLAVE_NACIONAL`: es referencia, no territorio.
«NA» y «ND» son «sin dato»: no hay fila, nunca un cero.

- **Tabulados interactivos** (ENCIG: confianza en instituciones, frecuencia de corrupción y satisfacción con
  servicios; ENVIPE: prevalencia delictiva y percepción de seguridad). Una hoja «Tabulado»; el encabezado se
  ubica por sus nombres de columna (Año, Entidad federativa, categorías…, Estimaciones puntuales, Coeficientes
  de variación, Errores estándar, Límite inferior, Límite superior) y cada tabulado se reconoce por su título.
- **ENCIG, sección IV (predefinidos)**, cuadro 4.1: problemas más importantes de la entidad, en % de la
  población de 18 años y más que reside en áreas urbanas de cien mil habitantes o más. La estimación sale del
  archivo `est`, el coeficiente de variación del `cv` y los límites (confianza al 90 %) del `int`.
- **ENOE, indicadores estratégicos (Infolaboral)**: matriz ancha, un indicador por renglón y una columna por
  trimestre, área, tipo de valor y sexo. Es una estimación de cada trimestre: **nunca se suman trimestres**.

Toda cifra de estas fuentes es estimación de encuesta, con error muestral.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .estado_fuentes import NOMBRE_ENTIDAD, _llave
from .estatales import CLAVE_NACIONAL, ArchivoInvalido, DatoAnual

NOMBRE_PAIS = "Estados Unidos Mexicanos"
NOMBRE_PAIS_ENOE = "Nacional"
_ANIO = re.compile(r"^\d{4}$")
_NOTA_AL_PIE = re.compile(r"\s*\\\d+\s*$")  # «Autobús de tránsito rápido\1»


def _numero(celda: object, donde: str = "") -> Decimal | None:
    """El número tal como lo publica el INEGI. «NA», «ND» o una celda vacía son «sin dato»; un asterisco al
    final (estimación cualitativa de ausencia o generalidad) no cambia la cifra."""
    if celda is None:
        return None
    if isinstance(celda, bool):
        raise ArchivoInvalido(f"{donde}: valor lógico donde se esperaba un número")
    if isinstance(celda, Decimal):
        valor = celda
    elif isinstance(celda, int):
        valor = Decimal(celda)
    elif isinstance(celda, float):
        valor = Decimal(repr(celda))
    else:
        texto = str(celda).strip().rstrip("*").strip().replace(",", "")
        if not texto or texto.upper() in ("NA", "ND", "N/D", "-"):
            return None
        try:
            valor = Decimal(texto)
        except InvalidOperation as error:
            raise ArchivoInvalido(f"{donde}: valor que no es número: «{celda}»") from error
    if not valor.is_finite():
        raise ArchivoInvalido(f"{donde}: valor que no es número: «{celda}»")
    return valor


def _texto(celda: object) -> str:
    return " ".join(str(celda).split()) if celda is not None else ""


# --------------------------------------------------------------------------------- equivalencias ENCIG

# llave del nombre (sin acentos, en minúsculas, sin marca de nota al pie) → (variable, etiqueta para la
# pantalla). Las 25 instituciones del interactivo de confianza, de 2017 a 2025.
INSTITUCIONES_ENCIG: dict[str, tuple[str, str]] = {
    "familiares": ("conf_familiares", "Familiares"),
    "universidades publicas": ("conf_universidades", "Universidades públicas"),
    "escuelas publicas de nivel basico": ("conf_escuelas", "Escuelas públicas de nivel básico"),
    "companeros(as) del trabajo (jefes[as] o subordinados[as])": (
        "conf_companeros",
        "Compañeros(as) del trabajo",
    ),
    "vecinos(as)": ("conf_vecinos", "Vecinos(as)"),
    "hospitales publicos": ("conf_hospitales", "Hospitales públicos"),
    "organismos autonomos publicos/descentralizados": ("conf_organismos", "Organismos autónomos públicos"),
    "ejercito y marina": ("conf_ejercito_marina", "Ejército y Marina"),
    "instituciones religiosas, iglesia o grupo religioso": ("conf_religiosas", "Instituciones religiosas"),
    "organizaciones de la sociedad civil (ong)": ("conf_osc", "Organizaciones de la sociedad civil"),
    "guardia nacional": ("conf_guardia_nacional", "Guardia Nacional"),
    "comisiones de derechos humanos": ("conf_derechos_humanos", "Comisiones de derechos humanos"),
    "institutos electorales": ("conf_electorales", "Institutos electorales"),
    "presidencia de la republica y secretarias de estado": (
        "conf_presidencia",
        "Presidencia de la República y Secretarías",
    ),
    "camaras de diputados y senadores": ("conf_camaras", "Cámaras de Diputados y Senadores"),
    "gobernatura de su estado/ jefatura de gobierno (cdmx)": ("conf_gobernatura", "Gobernatura de su estado"),
    "presidencias municipales de su estado/alcaldias (cdmx)": ("conf_municipios", "Presidencias municipales"),
    "medios de comunicacion": ("conf_medios", "Medios de comunicación"),
    "empresarios(as)": ("conf_empresarios", "Empresarios(as)"),
    "jueces(ezas) y magistrados(as)": ("conf_jueces", "Jueces y magistrados"),
    "ministerio publico o fiscalia estatal": (
        "conf_ministerio_publico",
        "Ministerio Público o Fiscalía Estatal",
    ),
    "policias": ("conf_policias", "Policías"),
    "partidos politicos": ("conf_partidos", "Partidos políticos"),
    "sindicatos": ("conf_sindicatos", "Sindicatos"),
    "servidores(as) publicos(as) o empleados(as) de gobierno": (
        "conf_servidores",
        "Servidores(as) públicos(as)",
    ),
}

# Los 20 servicios del interactivo de satisfacción, de 2015 a 2025.
SERVICIOS_ENCIG: dict[str, tuple[str, str]] = {
    "agua potable": ("sat_agua", "Agua potable"),
    "drenaje y alcantarillado": ("sat_drenaje", "Drenaje y alcantarillado"),
    "alumbrado publico": ("sat_alumbrado", "Alumbrado público"),
    "recoleccion de basura": ("sat_basura", "Recolección de basura"),
    "calles y avenidas": ("sat_calles", "Calles y avenidas"),
    "policia": ("sat_policia", "Policía"),
    "parques y jardines publicos": ("sat_parques", "Parques y jardines públicos"),
    "energia electrica": ("sat_energia", "Energía eléctrica"),
    "carreteras y caminos sin cuota": ("sat_carreteras", "Carreteras y caminos sin cuota"),
    "autopistas con casetas de cuota": ("sat_autopistas", "Autopistas con casetas de cuota"),
    "transporte publico tipo autobus urbano, van, combi o microbus": (
        "sat_autobus_urbano",
        "Autobús urbano, van, combi o microbús",
    ),
    "autobus de transito rapido": ("sat_autobus_rapido", "Autobús de tránsito rápido"),
    "transporte publico metro o tren ligero": ("sat_metro", "Metro o tren ligero"),
    "transporte por teleferico cablebus o mexicable": ("sat_teleferico", "Teleférico (Cablebús o Mexicable)"),
    "educacion publica obligatoria (primaria, secundaria o bachillerato)": (
        "sat_educacion_obligatoria",
        "Educación pública obligatoria",
    ),
    "educacion publica universitaria": ("sat_educacion_universitaria", "Educación pública universitaria"),
    "centros de salud y hospitales del gobierno de su estado": (
        "sat_salud_estatal",
        "Centros de salud y hospitales del estado",
    ),
    "salud en el instituto mexicano del seguro social (imss)": ("sat_salud_imss", "Salud en el IMSS"),
    "salud en el instituto de seguridad y servicios sociales de los trabajadores del estado (issste)": (
        "sat_salud_issste",
        "Salud en el ISSSTE",
    ),
    "unidades de salud u hospitales del imss-bienestar (antes imss-prospera)": (
        "sat_salud_imss_bienestar",
        "Salud en el IMSS-Bienestar",
    ),
}

FRECUENCIA_CORRUPCION = "frecuencia_corrupcion"

# Problemas más importantes de la entidad (cuadro 4.1 de la sección IV). Los 12 renglones tienen el nombre
# en 2021, 2023 y 2025; la tabla va de todos modos explícita: un nombre nuevo no se cuela, se avisa.
# variable → etiqueta para la pantalla, en el orden en que la ENCIG 2025 los publica en Zacatecas.
PROBLEMAS_ENCIG: dict[str, tuple[str, str]] = {
    "inseguridad y delincuencia": ("prob_inseguridad", "Inseguridad y delincuencia"),
    "corrupcion": ("prob_corrupcion", "Corrupción"),
    "mal desempeno del gobierno": ("prob_gobierno", "Mal desempeño del gobierno"),
    "desempleo": ("prob_desempleo", "Desempleo"),
    "mala atencion en centros de salud y hospitales publicos": (
        "prob_salud",
        "Mala atención en centros de salud y hospitales públicos",
    ),
    "pobreza": ("prob_pobreza", "Pobreza"),
    "mala aplicacion de la ley": ("prob_ley", "Mala aplicación de la ley"),
    "baja calidad de la educacion publica": ("prob_educacion", "Baja calidad de la educación pública"),
    "falta de coordinacion entre diferentes niveles de gobierno": (
        "prob_coordinacion",
        "Falta de coordinación entre niveles de gobierno",
    ),
    "falta de rendicion de cuentas": ("prob_rendicion", "Falta de rendición de cuentas"),
    "desastres naturales": ("prob_desastres", "Desastres naturales"),
}
# «Ninguno» no es un problema: no entra (en 2021 y 2023 Zacatecas trae «0*»).
NO_ES_PROBLEMA = frozenset({"ninguno"})

SEXOS = {"total": "total", "hombres": "hombres", "mujeres": "mujeres"}
PREVALENCIA_ENVIPE = "prev"  # prev_total, prev_hombres, prev_mujeres
PERCEPCION_ENVIPE = "per_inseguro"  # per_inseguro_total, per_inseguro_hombres, per_inseguro_mujeres


# ------------------------------------------------------------------------------------- interactivos

CONFIANZA = "encig_confianza"
FRECUENCIA = "encig_frecuencia"
SATISFACCION = "encig_satisfaccion"
PREVALENCIA = "envipe_prevalencia"
SEGURIDAD = "envipe_seguridad"
# Cada tabulado se reconoce por el principio de su título (renglón 2), sin acentos y en minúsculas.
TITULOS = {
    "nivel de percepcion de confianza de la sociedad en instituciones": CONFIANZA,
    "percepcion sobre la frecuencia de corrupcion": FRECUENCIA,
    "nivel de satisfaccion general con los servicios publicos": SATISFACCION,
    "tasa de prevalencia delictiva por cada cien mil habitantes por entidad federativa": PREVALENCIA,
    "percepcion de seguridad en su estado por entidad y sexo": SEGURIDAD,
}
_COLUMNAS_PRECISION = {
    "coeficientes de variacion": "cv",
    "errores estandar": "error_estandar",
    "limite inferior": "limite_inferior",
    "limite superior": "limite_superior",
}
_ESTIMACION = "estimaciones puntuales"
FILAS_PARA_TITULO = 6
FILAS_PARA_CABECERA = 15


@dataclass(frozen=True)
class Tabulado:
    clave: str  # una de las constantes de arriba
    datos: dict[str, list[DatoAnual]]  # por clave de entidad; `CLAVE_NACIONAL` es el país
    avisos: list[str]


def clave_de_tabulado(filas: Sequence[Sequence[Any]]) -> str:
    """Qué tabulado interactivo es, por su título."""
    for fila in filas[:FILAS_PARA_TITULO]:
        titulo = _llave(_texto(fila[0] if fila else None))
        for inicio, clave in TITULOS.items():
            if titulo.startswith(inicio):
                return clave
    raise ArchivoInvalido(
        "El archivo no es uno de los tabulados interactivos de la ENCIG o la ENVIPE que se leen"
    )


def _variable_interactivo(clave: str, categorias: tuple[str, ...]) -> str | None:
    """La variable de una fila, `None` si esa fila no se usa (se omite) y `KeyError` si el nombre no
    está en el catálogo (se avisa)."""
    if clave == CONFIANZA:
        return INSTITUCIONES_ENCIG[_llave(categorias[0])][0]
    if clave == SATISFACCION:
        return SERVICIOS_ENCIG[_llave(_NOTA_AL_PIE.sub("", categorias[0]))][0]
    if clave == FRECUENCIA:
        return FRECUENCIA_CORRUPCION
    sexo = SEXOS[_llave(categorias[0])]
    if clave == PREVALENCIA:
        return f"{PREVALENCIA_ENVIPE}_{sexo}"
    seguridad = _llave(categorias[1])
    if seguridad == "seguro":
        return None  # el complemento de «inseguro»: no hace falta
    if seguridad != "inseguro":
        raise KeyError(categorias[1])
    return f"{PERCEPCION_ENVIPE}_{sexo}"


def leer_interactivo(filas: Iterable[Sequence[Any]], cve_ent: str) -> Tabulado:
    """Un tabulado interactivo (ENCIG o ENVIPE): una cifra por año y variable en la entidad y en el país."""
    nombre = NOMBRE_ENTIDAD.get(cve_ent)
    if nombre is None:
        raise ArchivoInvalido(
            f"Sin nombre de la entidad {cve_ent} para las encuestas: agrégalo y compruébalo"
        )
    hoja = [tuple(f) for f in filas]
    clave = clave_de_tabulado(hoja)
    cabecera = next(
        (
            i
            for i, f in enumerate(hoja[:FILAS_PARA_CABECERA])
            if f and _llave(_texto(f[0])) == "ano" and _ESTIMACION in {_llave(_texto(c)) for c in f}
        ),
        None,
    )
    if cabecera is None:
        raise ArchivoInvalido("El tabulado no trae el encabezado «Año … Estimaciones puntuales»")
    nombres = [_llave(_texto(c)) for c in hoja[cabecera]]
    faltan = [n for n in ("entidad federativa", _ESTIMACION, *_COLUMNAS_PRECISION) if n not in nombres]
    if faltan:
        raise ArchivoInvalido(f"El tabulado no trae las columnas {', '.join(faltan)} (exportar «Todo»)")
    i_entidad, i_valor = nombres.index("entidad federativa"), nombres.index(_ESTIMACION)
    i_categorias = range(i_entidad + 1, i_valor)
    claves = {_llave(NOMBRE_PAIS): CLAVE_NACIONAL, _llave(nombre): cve_ent}
    datos: dict[str, list[DatoAnual]] = {CLAVE_NACIONAL: [], cve_ent: []}
    vistos: set[tuple[str, int, str]] = set()
    desconocidos: set[str] = set()
    for fila in hoja[cabecera + 1 :]:
        anio = _texto(fila[0] if fila else None)
        cve = claves.get(_llave(_texto(fila[i_entidad]))) if len(fila) > i_entidad else None
        if not _ANIO.match(anio) or cve is None:
            continue  # notas, leyendas de precisión y otras entidades
        categorias = tuple(_texto(fila[i]) for i in i_categorias)
        donde = f"{anio}, {cve}, {' · '.join(categorias)}"
        try:
            variable = _variable_interactivo(clave, categorias)
        except KeyError:
            desconocidos.add(" · ".join(categorias))
            continue
        valor = _numero(fila[i_valor], donde)
        if variable is None or valor is None:
            continue
        if (cve, int(anio), variable) in vistos:
            raise ArchivoInvalido(f"{donde}: la cifra aparece dos veces")
        vistos.add((cve, int(anio), variable))
        precision = {
            destino: _numero(fila[nombres.index(n)], donde) for n, destino in _COLUMNAS_PRECISION.items()
        }
        datos[cve].append(DatoAnual(int(anio), variable, valor, estimadores=precision))
    if not datos[cve_ent]:
        raise ArchivoInvalido(f"El tabulado no trae cifras de «{nombre}»")
    avisos = [f"«{c}» no está en el catálogo de esta encuesta: no entra" for c in sorted(desconocidos)]
    if not datos[CLAVE_NACIONAL]:
        avisos.append("El tabulado no trae la cifra nacional")
    for lista in datos.values():
        lista.sort(key=lambda d: (d.anio, d.variable))
    return Tabulado(clave, datos, avisos)


# ------------------------------------------------------------------------- ENCIG, sección IV, cuadro 4.1

EST, CV, INTERVALO = "est", "cv", "int"
_TITULOS_IV = {"coeficientes de variacion": CV, "intervalos de confianza": INTERVALO}
_PROBLEMAS = "problemas mas importantes"


def tipo_de_libro_iv(titulo_de_hoja: Sequence[Sequence[Any]]) -> str:
    """`est`, `cv` o `int` según el rótulo de las primeras filas de la hoja (`cv` e `int` abren el
    cuadro con «Coeficientes de variación (%)» o «Intervalos de confianza al 90%»)."""
    for fila in titulo_de_hoja[:FILAS_PARA_TITULO]:
        celda = _llave(_texto(fila[0] if fila else None))
        for inicio, tipo in _TITULOS_IV.items():
            if celda.startswith(inicio):
                return tipo
    return EST


def es_hoja_de_problemas(titulo_de_hoja: Sequence[Sequence[Any]]) -> bool:
    """El cuadro de la población total (no el de hombres o de mujeres) sobre los problemas más importantes. El
    índice del libro también nombra el cuadro, pero no trae la columna «Relativos»."""
    texto = _llave(
        " ".join(_texto(c) for f in titulo_de_hoja[:FILAS_PARA_CABECERA] for c in f if c is not None)
    )
    return (
        _PROBLEMAS in texto
        and "relativos" in texto.split()
        and "poblacion de hombres" not in texto
        and "poblacion de mujeres" not in texto
    )


def _anio_de_cuadro(filas: Sequence[Sequence[Any]]) -> int:
    for fila in filas[:FILAS_PARA_CABECERA]:
        celda = fila[0] if fila else None
        if isinstance(celda, int) and 2000 <= celda <= 2100:
            return celda
    raise ArchivoInvalido("El cuadro 4.1 no dice a qué año corresponde")


def _bloques(filas: Sequence[Sequence[Any]], ancho: int) -> dict[str, dict[str, tuple[Any, ...]]]:
    """Los renglones por entidad y problema (llaves sin acentos): `ancho` celdas desde la columna «Relativos»
    (una para la estimación y el CV, dos para los límites). Una entidad empieza en un renglón con nombre y una
    cifra en la segunda columna; sus problemas siguen hasta el primer renglón en blanco."""
    cabecera = next(
        (
            (n, i)
            for n, fila in enumerate(filas[:FILAS_PARA_CABECERA])
            for i, c in enumerate(fila)
            if _llave(_texto(c)) == "relativos"
        ),
        None,
    )
    if cabecera is None:
        raise ArchivoInvalido("El cuadro 4.1 no trae la columna «Relativos»")
    renglon, columna = cabecera
    bloques: dict[str, dict[str, tuple[Any, ...]]] = {}
    actual: dict[str, tuple[Any, ...]] | None = None
    for fila in filas[renglon + 1 :]:
        nombre = _texto(fila[0] if fila else None)
        if not nombre:
            actual = None
            continue
        celdas = tuple(fila[columna : columna + ancho])
        celdas += (None,) * (ancho - len(celdas))
        if len(fila) > 1 and fila[1] is not None:
            llave = _llave(nombre)
            if llave in bloques:
                raise ArchivoInvalido(f"La entidad «{nombre}» aparece dos veces en el cuadro 4.1")
            actual = bloques[llave] = {}
        elif actual is not None:
            actual[_llave(nombre)] = celdas
    return bloques


def leer_problemas(
    est: Sequence[Sequence[Any]],
    cv: Sequence[Sequence[Any]] | None,
    intervalo: Sequence[Sequence[Any]] | None,
    cve_ent: str,
) -> tuple[int, dict[str, list[DatoAnual]], list[str]]:
    """El año del levantamiento, los problemas más importantes (% de la población de 18+ que reside en
    áreas urbanas de cien mil habitantes o más) en la entidad y en el país, y los avisos. Sin `cv` o sin
    `intervalo` la cifra pasa sin esa precisión (el procesador lo avisa)."""
    nombre = NOMBRE_ENTIDAD.get(cve_ent)
    if nombre is None:
        raise ArchivoInvalido(f"Sin nombre de la entidad {cve_ent} para la ENCIG: agrégalo y compruébalo")
    anio = _anio_de_cuadro(est)
    for otro in (cv, intervalo):
        if otro is not None and _anio_de_cuadro(otro) != anio:
            raise ArchivoInvalido(f"Los tres archivos de la sección IV no son del mismo año ({anio})")
    puntuales = _bloques(est, 1)
    cvs = _bloques(cv, 1) if cv is not None else {}
    limites = _bloques(intervalo, 2) if intervalo is not None else {}
    datos: dict[str, list[DatoAnual]] = {CLAVE_NACIONAL: [], cve_ent: []}
    desconocidos: set[str] = set()
    for llave_entidad, cve in ((_llave(NOMBRE_PAIS), CLAVE_NACIONAL), (_llave(nombre), cve_ent)):
        if llave_entidad not in puntuales:
            raise ArchivoInvalido(f"El cuadro 4.1 no trae a «{nombre if cve == cve_ent else NOMBRE_PAIS}»")
        for problema, (estimacion,) in puntuales[llave_entidad].items():
            if problema in NO_ES_PROBLEMA:
                continue
            if problema not in PROBLEMAS_ENCIG:
                desconocidos.add(problema)
                continue
            donde = f"{anio}, {cve}, {problema}"
            valor = _numero(estimacion, donde)
            if valor is None:
                continue
            c = cvs.get(llave_entidad, {}).get(problema, (None,))[0]
            inferior, superior = (limites.get(llave_entidad, {}).get(problema) or (None, None))[:2]
            precision = {
                "error_estandar": None,  # la sección IV no lo publica
                "cv": _numero(c, donde),
                "limite_inferior": _numero(inferior, donde),
                "limite_superior": _numero(superior, donde),
            }
            datos[cve].append(DatoAnual(anio, PROBLEMAS_ENCIG[problema][0], valor, estimadores=precision))
    avisos = [f"El problema «{p}» no está en el catálogo: no entra" for p in sorted(desconocidos)]
    for lista in datos.values():
        lista.sort(key=lambda d: (d.anio, d.variable))
    return anio, datos, avisos


# ------------------------------------------------------------------------------------------------- ENOE


@dataclass(frozen=True)
class DatoTrimestral:
    anio: int
    trimestre: int
    variable: str
    valor: Decimal

    @property
    def inicio(self) -> date:
        return date(self.anio, (self.trimestre - 1) * 3 + 1, 1)

    @property
    def fin(self) -> date:
        mes = self.trimestre * 3
        return date(self.anio, mes, 30 if mes in (6, 9) else 31)


@dataclass(frozen=True)
class IndicadorEnoe:
    numero: str  # el número que el INEGI antepone al nombre del indicador
    etiqueta: str  # principio del nombre, sin acentos y en minúsculas: guarda contra renumeraciones
    base: str  # la variable es `<base>_<sexo>`
    tipo: str  # «valores absolutos» o «porcentajes»
    sexos: tuple[str, ...]


_TH = ("total", "hombres", "mujeres")
_HM = ("hombres", "mujeres")
ABSOLUTOS, PORCENTAJES = "valores absolutos", "porcentajes"
# Solo lo que usan las tarjetas (R4). Las tasas se toman de «Porcentajes»; el INEGI repite la misma cifra en
# «Valores absolutos».
ENOE_INDICADORES: tuple[IndicadorEnoe, ...] = (
    IndicadorEnoe("10.2", "tasa de desocupacion", "desocupacion", PORCENTAJES, _TH),
    IndicadorEnoe("10.9", "tasa de informalidad laboral (til 1)", "informalidad", PORCENTAJES, _TH),
    IndicadorEnoe("2.1", "poblacion economicamente activa", "pea", ABSOLUTOS, _HM),
    IndicadorEnoe("2.2", "poblacion no economicamente activa", "pnea", ABSOLUTOS, _HM),
    IndicadorEnoe(
        "3.1.1", "trabajadores subordinados y remunerados", "posicion_subordinados", ABSOLUTOS, ("total",)
    ),
    IndicadorEnoe("3.1.2", "empleadores", "posicion_empleadores", ABSOLUTOS, ("total",)),
    IndicadorEnoe("3.1.3", "trabajadores por cuenta propia", "posicion_cuenta_propia", ABSOLUTOS, ("total",)),
    IndicadorEnoe("3.1.4", "trabajadores no remunerados", "posicion_no_remunerados", ABSOLUTOS, ("total",)),
    IndicadorEnoe("3.2.1.1", "agricultura", "sector_agropecuario", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.2.1", "industria extractiva", "sector_extractiva", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.2.2", "industria manufacturera", "sector_manufacturera", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.2.3", "construccion", "sector_construccion", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.1", "comercio", "sector_comercio", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.2", "restaurantes", "sector_restaurantes", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.3", "transportes", "sector_transportes", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.4", "servicios profesionales", "sector_profesionales", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.5", "servicios sociales", "sector_sociales", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.6", "servicios diversos", "sector_diversos", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.3.7", "gobierno", "sector_gobierno", ABSOLUTOS, _HM),
    IndicadorEnoe("3.2.4", "no especificado", "sector_no_especificado", ABSOLUTOS, _HM),
    IndicadorEnoe("3.3.1", "hasta un salario minimo", "ingreso_hasta_1", PORCENTAJES, _HM),
    IndicadorEnoe("3.3.2", "mas de 1 hasta 2 salarios", "ingreso_1_a_2", PORCENTAJES, _HM),
    IndicadorEnoe("3.3.3", "mas de 2 hasta 3 salarios", "ingreso_2_a_3", PORCENTAJES, _HM),
    IndicadorEnoe("3.3.4", "mas de 3 hasta 5 salarios", "ingreso_3_a_5", PORCENTAJES, _HM),
    IndicadorEnoe("3.3.5", "mas de 5 salarios", "ingreso_mas_de_5", PORCENTAJES, _HM),
    IndicadorEnoe("3.3.6", "no recibe ingresos", "ingreso_sin", PORCENTAJES, _HM),
    IndicadorEnoe("3.3.7", "no especificado", "ingreso_no_especificado", PORCENTAJES, _HM),
)
_NUMERO_ENOE = re.compile(r"^(\d+(?:\.\d+)*)\.\s*(.*)$")
_PERIODO_ENOE = re.compile(r"^(\d{4})\s+([1-4])T$")


def _rellenar(celdas: Sequence[Any]) -> list[str]:
    """Una cabecera de matriz puede dejar vacía la celda repetida: se arrastra la anterior."""
    salida: list[str] = []
    for celda in celdas:
        texto = _llave(_texto(celda))
        salida.append(texto or (salida[-1] if salida else ""))
    return salida


def leer_enoe(
    filas: Iterable[Sequence[Any]], cve_ent: str
) -> tuple[dict[str, list[DatoTrimestral]], list[str]]:
    """Los indicadores de `ENOE_INDICADORES` por trimestre, en la entidad y el país. Cada columna del archivo
    es un trimestre: aquí no se suma nada."""
    nombre = NOMBRE_ENTIDAD.get(cve_ent)
    if nombre is None:
        raise ArchivoInvalido(f"Sin nombre de la entidad {cve_ent} para la ENOE: agrégalo y compruébalo")
    hoja = [tuple(f) for f in filas]
    inicio = next(
        (
            i
            for i in range(len(hoja) - 3)
            if all(_llave(_texto(hoja[i + k][0] if hoja[i + k] else None)) == "indicador" for k in range(4))
        ),
        None,
    )
    if inicio is None:
        raise ArchivoInvalido("El tabulado de la ENOE no trae las cuatro filas de encabezado «Indicador»")
    periodos, areas, tipos, sexos = (_rellenar(hoja[inicio + k][1:]) for k in range(4))
    areas_clave = {_llave(NOMBRE_PAIS_ENOE): CLAVE_NACIONAL, _llave(nombre): cve_ent}
    columnas = [
        (j + 1, int(m[1]), int(m[2]), areas_clave[a], t, s)
        for j, (p, a, t, s) in enumerate(zip(periodos, areas, tipos, sexos, strict=False))
        if (m := _PERIODO_ENOE.match(p.upper())) and a in areas_clave
    ]
    if not any(c[3] == cve_ent for c in columnas):
        raise ArchivoInvalido(f"El tabulado de la ENOE no trae columnas de «{nombre}»")
    renglones: dict[str, list[tuple[Any, ...]]] = {}
    etiquetas: dict[str, str] = {}
    for fila in hoja[inicio + 4 :]:
        m = _NUMERO_ENOE.match(_texto(fila[0] if fila else None))
        if m:
            renglones.setdefault(m[1], []).append(fila)
            etiquetas.setdefault(m[1], _llave(m[2]))
    datos: dict[str, list[DatoTrimestral]] = {CLAVE_NACIONAL: [], cve_ent: []}
    for indicador in ENOE_INDICADORES:
        encontrados = renglones.get(indicador.numero, [])
        if len(encontrados) != 1:
            raise ArchivoInvalido(
                f"El indicador {indicador.numero} de la ENOE aparece {len(encontrados)} veces (se espera una)"
            )
        if not etiquetas[indicador.numero].startswith(indicador.etiqueta):
            raise ArchivoInvalido(
                f"El indicador {indicador.numero} de la ENOE ya no es «{indicador.etiqueta}» "
                f"(dice «{etiquetas[indicador.numero]}»): la numeración cambió"
            )
        fila = encontrados[0]
        for j, anio, trimestre, cve, tipo, sexo in columnas:
            if tipo != indicador.tipo or sexo not in indicador.sexos:
                continue
            valor = _numero(
                fila[j] if j < len(fila) else None, f"{anio} {trimestre}T, {cve}, {indicador.numero}"
            )
            if valor is not None:
                datos[cve].append(DatoTrimestral(anio, trimestre, f"{indicador.base}_{sexo}", valor))
    for lista in datos.values():
        lista.sort(key=lambda d: (d.anio, d.trimestre, d.variable))
    return datos, []
