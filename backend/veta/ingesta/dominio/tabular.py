"""Procesador tabular genérico (E6, sesión 3, RF-G-11): agregar una fuente es configurarla, no programarla.

El conjunto declara en `bronce.conjunto.esquema_esperado` cómo se lee su tabla y qué se valida:

```json
{
  "procesador": "tabular",
  "hoja": "Datos",                    # xlsx; si falta, la primera hoja
  "clave": {"columna": "CVE_MUN", "nivel": "municipio", "prefijo": "32", "digitos": 3},
  "dimensiones": ["Año", "Tipo de delito"],   # texto que, con la clave, identifica la fila (opcional)
  "columnas": [
    {"nombre": "Población total", "variable": "pobtot", "tipo": "numero", "min": 0},
    {"nombre": "Fuente", "tipo": "texto", "obligatoria": false}
  ],
  "nulos": ["N/D", "-"]               # textos que significan «sin dato», además de los del INEGI
}
```

- **Clave territorial:** el texto de `columna` se limpia (sin espacios ni `.0` de Excel), se rellena con ceros
  a `digitos` (si se da) y se le antepone `prefijo` (si se da) o el valor de `columna_entidad` (relleno a 2).
  El resultado debe tener la longitud del nivel (entidad 2, municipio 5, localidad 9). Con `fila_entidad`
  (C-28), la fila cuya clave es ese texto (por ejemplo «000») es el total de la entidad: su clave es el
  `prefijo` o el valor de `columna_entidad` (2 dígitos). Así un archivo municipal trae también el estado,
  como el extracto del SIAP. Las filas de otras
  entidades se descartan sin incidencia (se guarda el universo de `VETA_ENTIDADES`, RT-03). Una fila con la
  clave vacía (totales, notas al pie) se omite y se cuenta; una clave ilegible detiene la fila.
- **Números:** se convierten sin adivinar (`valores.convertir`); ilegible detiene la fila; fuera de `min` y
  `max`, también (`valor_imposible`).
- **Duplicados:** la misma clave con las mismas dimensiones detiene sus copias (RT-18).
- **Columnas faltantes:** una columna obligatoria (por defecto lo son todas) que no viene detiene el archivo.

Lo que se guarda es una fila por variable (`plata.dato_tabular`): valor numérico exacto o texto, más las
dimensiones. El dominio no lee archivos: recibe el encabezado y las filas como texto.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from . import reglas
from .reglas import Accion, Alcance, Incidencia
from .valores import NULOS_INEGI, convertir

PROCESADOR_TABULAR = "tabular"
LONGITUD_POR_NIVEL = {"entidad": 2, "municipio": 5, "localidad": 9}
TIPOS = ("numero", "texto")
_VARIABLE = re.compile(r"[a-z][a-z0-9_]{0,62}")
_DECIMAL_EXCEL = re.compile(r"^(\d+)\.0+$")


@dataclass(frozen=True)
class ColumnaEsperada:
    nombre: str
    variable: str
    tipo: str = "numero"
    minimo: Decimal | None = None
    maximo: Decimal | None = None
    obligatoria: bool = True


@dataclass(frozen=True)
class ClaveTerritorial:
    columna: str
    nivel: str
    prefijo: str | None = None
    columna_entidad: str | None = None
    digitos: int | None = None
    fila_entidad: str | None = None


@dataclass(frozen=True)
class EsquemaTabular:
    clave: ClaveTerritorial
    columnas: tuple[ColumnaEsperada, ...]
    dimensiones: tuple[str, ...] = ()
    hoja: str | None = None
    nulos: Mapping[str, str | None] = field(default_factory=lambda: dict(NULOS_INEGI))

    @property
    def columnas_leidas(self) -> tuple[str, ...]:
        """Las columnas del archivo que usa el esquema, en orden (clave, entidad, dimensiones, columnas)."""
        nombres = [self.clave.columna]
        if self.clave.columna_entidad:
            nombres.append(self.clave.columna_entidad)
        nombres += list(self.dimensiones) + [c.nombre for c in self.columnas]
        return tuple(dict.fromkeys(nombres))


def variable_de(nombre: str) -> str:
    """Nombre de variable a partir del de la columna: minúsculas, sin acentos, con guion bajo."""
    import unicodedata

    plano = "".join(c for c in unicodedata.normalize("NFKD", nombre) if not unicodedata.combining(c))
    limpio = re.sub(r"[^0-9a-z]+", "_", plano.lower()).strip("_")
    if not limpio or not limpio[0].isalpha():
        limpio = f"v_{limpio}"
    return limpio[:63]


def _decimal(valor: Any, llave: str, errores: list[str]) -> Decimal | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int | float | str):
        errores.append(f"«{llave}» debe ser un número")
        return None
    try:
        return Decimal(str(valor))
    except InvalidOperation:
        errores.append(f"«{llave}» debe ser un número")
        return None


def _texto(datos: Mapping[str, Any], llave: str, errores: list[str], obligatorio: bool = True) -> str | None:
    valor = datos.get(llave)
    if valor is None and not obligatorio:
        return None
    if not isinstance(valor, str) or not valor.strip():
        errores.append(f"«{llave}» debe ser un texto no vacío")
        return None
    return valor


def _clave(datos: Any, errores: list[str]) -> ClaveTerritorial | None:
    if not isinstance(datos, Mapping):
        errores.append("«clave» debe ser un objeto con «columna» y «nivel»")
        return None
    columna = _texto(datos, "columna", errores)
    nivel = datos.get("nivel")
    if nivel not in LONGITUD_POR_NIVEL:
        errores.append(f"«clave.nivel» debe ser uno de: {', '.join(LONGITUD_POR_NIVEL)}")
    prefijo = datos.get("prefijo")
    if prefijo is not None and (not isinstance(prefijo, str) or not prefijo.isdigit()):
        errores.append("«clave.prefijo» debe ser texto de dígitos (por ejemplo «32»)")
    entidad = _texto(datos, "columna_entidad", errores, obligatorio=False)
    if prefijo is not None and entidad is not None:
        errores.append("«clave» lleva «prefijo» o «columna_entidad», no los dos")
    digitos = datos.get("digitos")
    if digitos is not None and (
        isinstance(digitos, bool) or not isinstance(digitos, int) or not 1 <= digitos <= 9
    ):
        errores.append("«clave.digitos» debe ser un entero de 1 a 9")
    fila_entidad = datos.get("fila_entidad")
    if fila_entidad is not None:
        if not isinstance(fila_entidad, str) or not fila_entidad.isdigit():
            errores.append("«clave.fila_entidad» debe ser texto de dígitos (por ejemplo «000»)")
        if nivel != "municipio":
            errores.append("«clave.fila_entidad» solo sirve con «nivel» municipio")
        if entidad is None and not (isinstance(prefijo, str) and len(prefijo) == 2):
            errores.append("«clave.fila_entidad» necesita un «prefijo» de 2 dígitos o «columna_entidad»")
    if columna is None or nivel not in LONGITUD_POR_NIVEL:
        return None
    return ClaveTerritorial(str(columna), str(nivel), prefijo, entidad, digitos, fila_entidad)


def _columna(datos: Any, indice: int, errores: list[str]) -> ColumnaEsperada | None:
    lugar = f"columnas[{indice}]"
    if not isinstance(datos, Mapping):
        errores.append(f"«{lugar}» debe ser un objeto con «nombre»")
        return None
    nombre = _texto(datos, "nombre", errores)
    if nombre is None:
        return None
    variable = datos.get("variable") or variable_de(nombre)
    if not isinstance(variable, str) or not _VARIABLE.fullmatch(variable):
        errores.append(f"«{lugar}.variable» debe ser minúsculas, dígitos y guion bajo (empieza con letra)")
    tipo = datos.get("tipo", "numero")
    if tipo not in TIPOS:
        errores.append(f"«{lugar}.tipo» debe ser uno de: {', '.join(TIPOS)}")
    minimo = _decimal(datos.get("min"), f"{lugar}.min", errores)
    maximo = _decimal(datos.get("max"), f"{lugar}.max", errores)
    if minimo is not None and maximo is not None and minimo > maximo:
        errores.append(f"«{lugar}»: «min» es mayor que «max»")
    obligatoria = datos.get("obligatoria", True)
    if not isinstance(obligatoria, bool):
        errores.append(f"«{lugar}.obligatoria» debe ser verdadero o falso")
    return ColumnaEsperada(nombre, str(variable), str(tipo), minimo, maximo, bool(obligatoria))


def leer_esquema(datos: Any) -> tuple[EsquemaTabular | None, list[str]]:
    """Esquema tabular de `esquema_esperado`, o los errores que impiden usarlo. `None` sin errores si el
    conjunto no usa el procesador genérico."""
    if not isinstance(datos, Mapping) or datos.get("procesador") != PROCESADOR_TABULAR:
        return None, []
    errores: list[str] = []
    clave = _clave(datos.get("clave"), errores)
    crudas = datos.get("columnas")
    if not isinstance(crudas, list) or not crudas:
        errores.append("«columnas» debe ser una lista no vacía")
        crudas = []
    columnas = [c for i, cruda in enumerate(crudas) if (c := _columna(cruda, i, errores)) is not None]
    variables = [c.variable for c in columnas]
    if len(set(variables)) != len(variables):
        errores.append("dos columnas dan la misma «variable»")
    dimensiones = datos.get("dimensiones", [])
    if not isinstance(dimensiones, list) or not all(isinstance(d, str) and d for d in dimensiones):
        errores.append("«dimensiones» debe ser una lista de nombres de columna")
        dimensiones = []
    hoja = _texto(datos, "hoja", errores, obligatorio=False)
    nulos_extra = datos.get("nulos", [])
    if not isinstance(nulos_extra, list) or not all(isinstance(n, str) and n for n in nulos_extra):
        errores.append("«nulos» debe ser una lista de textos")
        nulos_extra = []
    if errores or clave is None:
        return None, errores
    nulos: dict[str, str | None] = dict(NULOS_INEGI)
    nulos.update({n: None for n in nulos_extra})
    return EsquemaTabular(clave, tuple(columnas), tuple(dimensiones), hoja, nulos), []


def validar_esquema(datos: Any) -> list[str]:
    """Errores del esquema (lista vacía si está bien o si el conjunto no usa el procesador genérico)."""
    return leer_esquema(datos)[1]


# ------------------------------------------------------------------------------------------- filas
@dataclass(frozen=True)
class FilaTabular:
    fila_origen: int
    cvegeo: str | None  # None: clave ilegible; la fila viaja para irse a la cuarentena con su incidencia
    dimensiones: Mapping[str, str]
    valores: Mapping[str, Decimal | str | None]  # por variable


@dataclass(frozen=True)
class ResultadoTabular:
    filas: list[FilaTabular]
    incidencias: list[Incidencia]
    originales: dict[int, dict[str, str]]
    leidas: int
    omitidas_sin_clave: int


def _limpiar_clave(texto: str) -> str:
    limpio = "".join(texto.split())
    coincidencia = _DECIMAL_EXCEL.match(limpio)
    return coincidencia.group(1) if coincidencia else limpio


def _armar_clave(esquema: EsquemaTabular, registro: Mapping[str, str]) -> str | None:
    """La clave territorial de la fila, `""` si viene vacía o `None` si es ilegible."""
    clave = esquema.clave
    texto = _limpiar_clave(registro.get(clave.columna, ""))
    if not texto:
        return ""
    if not texto.isdigit():
        return None
    # Excel puede dejar «000» como «0»: se compara ya rellenado a `digitos`.
    if clave.fila_entidad is not None and texto.zfill(clave.digitos or 0) == clave.fila_entidad:
        if clave.prefijo is not None:
            return clave.prefijo
        entidad = _limpiar_clave(registro.get(clave.columna_entidad or "", ""))
        return entidad.zfill(2) if entidad.isdigit() and len(entidad) <= 2 else None
    if clave.digitos is not None:
        if len(texto) > clave.digitos:
            return None
        texto = texto.zfill(clave.digitos)
    if clave.prefijo is not None:
        texto = clave.prefijo + texto
    elif clave.columna_entidad is not None:
        entidad = _limpiar_clave(registro.get(clave.columna_entidad, ""))
        if not entidad.isdigit() or len(entidad) > 2:
            return None
        texto = entidad.zfill(2) + texto
    return texto if len(texto) == LONGITUD_POR_NIVEL[clave.nivel] else None


def _ilegible_clave(fila: int, columna: str, texto: str) -> Incidencia:
    return Incidencia(
        reglas.CLAVE_INEXISTENTE,
        Accion.DETENER,
        Alcance.REGISTRO,
        fila,
        columna,
        texto,
        f"«{texto}» no es una clave territorial válida",
        None,
        None,
    )


def procesar_filas(
    esquema: EsquemaTabular,
    encabezado: Sequence[str],
    filas: Iterable[tuple[int, Sequence[str]]],
    entidades: Iterable[str],
) -> ResultadoTabular:
    """Valida y estandariza las filas (número de fila del archivo y celdas como texto)."""
    entidades = {str(e) for e in entidades}
    obligatorias = [esquema.clave.columna] + (
        [esquema.clave.columna_entidad] if esquema.clave.columna_entidad else []
    )
    obligatorias += list(esquema.dimensiones) + [c.nombre for c in esquema.columnas if c.obligatoria]
    faltantes = reglas.regla_columnas_faltantes(obligatorias, set(encabezado))
    if faltantes:
        return ResultadoTabular([], faltantes, {}, 0, 0)

    indice = {nombre: i for i, nombre in reversed(list(enumerate(encabezado)))}
    leidas = 0
    sin_clave = 0
    incidencias: list[Incidencia] = []
    originales: dict[int, dict[str, str]] = {}
    candidatas: list[FilaTabular] = []
    for numero, celdas in filas:
        registro = {n: (celdas[i] if i < len(celdas) else "") for n, i in indice.items()}
        if not any(v.strip() for v in registro.values()):
            continue
        leidas += 1
        originales[numero] = {n: registro[n] for n in esquema.columnas_leidas if n in registro}
        cvegeo = _armar_clave(esquema, registro)
        if cvegeo == "":
            sin_clave += 1
            continue
        if cvegeo is None:
            incidencias.append(
                _ilegible_clave(numero, esquema.clave.columna, registro[esquema.clave.columna])
            )
            candidatas.append(FilaTabular(numero, None, {}, {}))
            continue
        if cvegeo[:2] not in entidades:
            del originales[numero]
            leidas -= 1
            continue
        valores: dict[str, Decimal | str | None] = {}
        for columna in esquema.columnas:
            if columna.nombre not in registro:
                continue
            texto = registro[columna.nombre]
            if columna.tipo == "texto":
                valores[columna.variable] = texto.strip() or None
                continue
            lectura = convertir(texto, esquema.nulos)
            incidencias += reglas.regla_valor_ilegible(numero, columna.nombre, texto, lectura)
            incidencias += reglas.regla_valor_imposible(
                numero, columna.nombre, lectura.valor, columna.minimo, columna.maximo
            )
            valores[columna.variable] = lectura.valor
        dimensiones = {d: registro.get(d, "").strip() for d in esquema.dimensiones}
        candidatas.append(FilaTabular(numero, cvegeo, dimensiones, valores))

    incidencias += reglas.regla_registros_duplicados(
        (f.fila_origen, f.cvegeo + "|" + "|".join(f.dimensiones.values()))
        for f in candidatas
        if f.cvegeo is not None
    )
    return ResultadoTabular(candidatas, incidencias, originales, leidas, sin_clave)


def clave_comparable(fila: FilaTabular, variable: str) -> tuple[str, str]:
    """Llave de comparación contra la versión anterior: (cvegeo, variable con sus dimensiones)."""
    if fila.cvegeo is None:
        raise ValueError("una fila sin clave no se compara")
    sufijo = "|".join(f"{k}={v}" for k, v in sorted(fila.dimensiones.items()))
    return fila.cvegeo, f"{variable}|{sufijo}" if sufijo else variable


def celdas_de_clave(esquema: EsquemaTabular, cvegeo: str) -> dict[str, str]:
    """Lo que se escribe en las columnas de clave para que `procesar_filas` lea `cvegeo` (plantillas M-06)."""
    clave = esquema.clave
    if clave.fila_entidad is not None and len(cvegeo) == LONGITUD_POR_NIVEL["entidad"]:
        if clave.columna_entidad is not None:
            return {clave.columna_entidad: cvegeo, clave.columna: clave.fila_entidad}
        if clave.prefijo != cvegeo:
            raise ValueError(f"«{cvegeo}» no es la entidad {clave.prefijo}")
        return {clave.columna: clave.fila_entidad}
    if len(cvegeo) != LONGITUD_POR_NIVEL[clave.nivel]:
        raise ValueError(f"«{cvegeo}» no es una clave de {clave.nivel}")
    if clave.prefijo is not None:
        if not cvegeo.startswith(clave.prefijo):
            raise ValueError(f"«{cvegeo}» no empieza con el prefijo {clave.prefijo}")
        return {clave.columna: cvegeo[len(clave.prefijo) :]}
    if clave.columna_entidad is not None:
        return {clave.columna_entidad: cvegeo[:2], clave.columna: cvegeo[2:]}
    return {clave.columna: cvegeo}
