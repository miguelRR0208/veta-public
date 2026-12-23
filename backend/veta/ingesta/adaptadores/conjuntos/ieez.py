"""Procesadores de los cómputos por casilla del IEEZ (I-131, I-132). Un conjunto por archivo (opción A,
4 nov): el procesador lee todas las hojas y separa por elección.

2021, `computo_eleccion_pe2020-2021.xlsx`: hojas `…_COMP_GOB_Zac`, `…_COMP_DIP_Zac` y `…_COMP_AYU_Zac`, con
el título en la fila 1 y el encabezado en la 2. `ID_TIPO_CANDIDATURA` dice la elección: 10 gubernatura (9 en
la casilla del voto desde el extranjero), 12 diputación de mayoría, 13 el acta de representación proporcional
de una especial, 11 ayuntamiento.

2024, `resultados_computos_ayuntamiento_diputaciones_casilla_2024.xlsx`: hojas `AYUNTAMIENTOS` (encabezado en
la fila 3) y `DIPUTACIONES` (en la 4). `DISTRITO` dice «ZACATECAS I»: el número romano del final es el
distrito local. `CASILLA` es texto («Básica», «Contigua 2», «Extraordinaria 1 Contigua 2», «Especial»,
«Especial RP», «Voto Anticipado 1») y se guarda tal cual; territorial lo lee como D-24. El voto anticipado no
trae sección (en diputaciones tampoco municipio). Una celda de votos vacía es una opción que no compitió
(`null`). Al final de cada hoja vienen dos notas al pie («Sin Dato» y «*»): se saltan sin contarlas.

Solo se leen las columnas de `campos_permitidos` del conjunto (RT-13). Las de votos son las permitidas que no
identifican la casilla; se guardan con su encabezado original y territorial las lee como opciones de boleta.

Reglas (RT-18), las mismas en 2021 y 2024 salvo lo indicado:
- Hoja que no es de gubernatura, diputaciones ni ayuntamientos, o columna de identificación que falta: se
  detiene el archivo (el formato cambió).
- Casilla repetida (misma elección, sección, tipo, número, contigua y tipo de candidatura): si las actas son
  idénticas (votos, total y lista nominal), se detienen todas sus copias, no el archivo. Si su contenido es
  distinto, son casillas distintas mal numeradas por el IEEZ y pasan con la marca `identificador_repetido`
  (caso real: sección 194 de Fresnillo, ayuntamientos 2021: la Extraordinaria 1 y sus contiguas; 918 votos
  que el cómputo oficial sí cuenta; decisión del 4 nov, sesión 3).
- Las partes no suman el total: pasa con la marca `suma_fuera_tolerancia` en el total, que se guarda tal
  como se publicó. Tolerancia exacta. No se usa `NUMERO_VOTOS_VALIDOS` (no cuadra en 1,249 casillas).
- «Ilegible» en una columna de votos: se guarda 0 con marca. «Sin dato»: vacío. Otro texto, un número no
  entero o negativo: se detiene el registro. Acta sin total: se detiene el registro.
- Tipo de casilla o tipo de candidatura fuera de lo esperado para la hoja: se detiene el registro.
- 2024: casilla anulada por el TRIJEZ («*» delante de la sección, «* 1036»; solo en ayuntamientos): pasa
  con `anulada = true` y sin votos ni total, aunque el archivo traiga ceros (Plan, «E3 en curso»). Distrito
  sin número romano al final, sección vacía fuera del voto anticipado o «Especial RP» en ayuntamientos: se
  detiene el registro. La 1036 Contigua 2 de diputaciones no lleva «*» y viene sin total: se detiene.
"""

import re
import unicodedata
from collections.abc import Callable, Hashable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from veta.ingesta.dominio.reglas import (
    FORMATO_NO_ADMITIDO,
    VALOR_FUERA_CATALOGO,
    VALOR_ILEGIBLE,
    VALOR_IMPOSIBLE,
    Accion,
    Alcance,
    Incidencia,
    regla_columnas_faltantes,
    regla_registros_duplicados,
    regla_suma_fuera_tolerancia,
    regla_valor_ilegible,
)
from veta.ingesta.dominio.valores import Lectura, convertir
from veta.ingesta.puertos.bronce import FormatoNoAdmitido
from veta.ingesta.puertos.plata import FilaPlata, Lote

from ..archivos.xlsx import Hoja, hojas
from ..orm.plata_ieez import ComputoCasillaIeez
from ..orm.semillas import leer_conjuntos

TABLA = "plata.ieez_computo_casilla"
ENTIDAD = "32"  # el IEEZ es el instituto electoral de Zacatecas
FILAS_POR_HOJA = 100_000

CONJUNTO_IEEZ_2021 = ("F-19", "Cómputos 2020-2021 por casilla")

_HOJA_2021 = re.compile(r"COMP_(GOB|DIP|AYU)_", re.IGNORECASE)
_CARGO_2021 = {"GOB": "gubernatura", "DIP": "diputacion", "AYU": "ayuntamiento"}
_CANDIDATURA_2021 = {"gubernatura": {9, 10}, "diputacion": {12, 13}, "ayuntamiento": {11}}
_RP_2021 = 13
_TIPOS_2021 = {"B", "C", "E", "S"}
IDENTIFICACION_2021 = (
    "ID_DISTRITO_LOCAL",
    "ID_MUNICIPIO_LOCAL",
    "MUNICIPIO_LOCAL",
    "SECCION",
    "ID_CASILLA",
    "TIPO_CASILLA",
    "EXT_CONTIGUA",
    "ID_TIPO_CANDIDATURA",
    "ESTATUS_ACTA",
    "CASILLA_INSTALADA",
    "LISTA_NOMINAL_CASILLA",
    "TOTAL_VOTOS",
)
REQUERIDAS_2021 = (*IDENTIFICACION_2021, "NUM_VOTOS_NULOS", "NO_REGISTRADOS")

CONJUNTO_IEEZ_2024 = ("F-19", "Cómputos 2023-2024 por casilla")

_HOJAS_2024 = {"AYUNTAMIENTOS": "ayuntamiento", "DIPUTACIONES": "diputacion"}
IDENTIFICACION_2024 = ("DISTRITO", "MUNICIPIO", "SECCIÓN", "CASILLA", "LISTA NOMINAL", "VTOTAL")
_REQUERIDAS_AYU_2024 = ("MUNICIPIO", "SECCIÓN", "CASILLA", "LISTA NOMINAL", "NOREG", "NULOS", "VTOTAL")
REQUERIDAS_2024 = {
    "ayuntamiento": _REQUERIDAS_AYU_2024,
    "diputacion": ("DISTRITO", *_REQUERIDAS_AYU_2024),
}
_CASILLA_2024 = re.compile(
    r"basica|contigua \d+|extraordinaria \d+(?: contigua \d+)?|especial(?P<rp> rp)?|voto anticipado \d+"
)
_ANULADA_2024 = re.compile(r"\*\s*(\d+)")
_NOTAS_AL_PIE = {"*", "sin dato"}


def _a_romano(numero: int) -> str:
    texto = ""
    for valor, letras in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while numero >= valor:
            texto += letras
            numero -= valor
    return texto


_ROMANOS = {_a_romano(n): n for n in range(1, 40)}


def numero_romano(texto: str) -> int | None:
    """Número romano bien escrito del 1 al 39 («XVIII» → 18); None si no lo es («IIII», «VX»)."""
    return _ROMANOS.get(texto.strip().upper())


def distrito_2024(celda: object) -> int | None:
    """Distrito local de «ZACATECAS I» o «TLALTENANGO DE SÁNCHEZ ROMÁN XVI»: el romano del final."""
    if not isinstance(celda, str) or len(partes := celda.split()) < 2:
        return None
    return numero_romano(partes[-1])


def seccion_2024(celda: object) -> tuple[object, bool]:
    """Sección y si la casilla está anulada por el TRIJEZ («* 1036» → (1036, True)). Sin la marca, la celda
    se devuelve tal cual para que la lea `entero`."""
    if isinstance(celda, str) and (marcada := _ANULADA_2024.fullmatch(celda.strip())):
        return int(marcada.group(1)), True
    return celda, False


def _sin_acentos(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_marcas = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return " ".join(sin_marcas.lower().split())


def casilla_2024_valida(texto: str) -> bool:
    """Si la columna `CASILLA` de 2024 dice un tipo conocido («Básica», «Extraordinaria 1 Contigua 2»…)."""
    return _CASILLA_2024.fullmatch(_sin_acentos(texto)) is not None


def es_nota_al_pie(primera: object, casilla: object) -> bool:
    """Las notas al pie de 2024 («Sin Dato» y «*» en la primera columna) no traen casilla."""
    return _vacia(casilla) and isinstance(primera, str) and _sin_acentos(primera) in _NOTAS_AL_PIE


def campos_permitidos(conjunto: tuple[str, str]) -> tuple[str, ...]:
    """Las columnas que el catálogo permite leer de este conjunto (la misma lista que aplica RT-13)."""
    (fila,) = [c for c in leer_conjuntos() if (c.fuente, c.nombre) == conjunto]
    return fila.campos_permitidos


def _archivo(regla: str, detalle: str, columna: str | None = None) -> Incidencia:
    return Incidencia(regla, Accion.DETENER, Alcance.ARCHIVO, None, columna, None, detalle, None, None)


def _registro(regla: str, fila: int, columna: str | None, detalle: str, valor: object = None) -> Incidencia:
    texto = None if valor is None else str(valor)
    return Incidencia(regla, Accion.DETENER, Alcance.REGISTRO, fila, columna, texto, detalle, None, None)


def _vacia(celda: object) -> bool:
    return celda is None or (isinstance(celda, str) and not celda.strip())


def entero(
    fila: int, columna: str, celda: object, *, es_voto: bool = False
) -> tuple[int | None, list[Incidencia]]:
    """Celda numérica del IEEZ a entero no negativo, con sus incidencias."""
    if _vacia(celda):
        return None, []
    if isinstance(celda, bool):
        return None, [_registro(VALOR_IMPOSIBLE, fila, columna, "Se esperaba un número", celda)]
    if isinstance(celda, str):
        texto = celda.strip()
        if texto.lower() == "ilegible":
            # Se carga como 0 en votos (Plan, «E3 en curso»); en otra columna queda vacío. Siempre con marca.
            marca = regla_valor_ilegible(fila, columna, texto, Lectura(None, False), accion=Accion.MARCAR)
            return (0 if es_voto else None), marca
        if texto.lower() == "sin dato":
            return None, []
        lectura = convertir(texto, nulos={})
        if not lectura.legible:
            return None, regla_valor_ilegible(fila, columna, texto, lectura)
        valor: Decimal | int | float | None = lectura.valor
    elif isinstance(celda, (int, float)):
        valor = celda
    else:
        return None, [_registro(VALOR_ILEGIBLE, fila, columna, "No es un número", celda)]
    if valor is None or valor != int(valor) or valor < 0:
        return None, [_registro(VALOR_IMPOSIBLE, fila, columna, "Se esperaba un entero no negativo", celda)]
    return int(valor), []


def _texto(celda: object) -> str | None:
    return None if _vacia(celda) else " ".join(str(celda).split())


def _instalada(celda: object) -> bool | None:
    texto = (_texto(celda) or "").upper()
    return {"SI": True, "SÍ": True, "NO": False}.get(texto)


class _Lector:
    """Estado de la lectura de un archivo: filas, incidencias, registros originales y claves de casilla."""

    def __init__(self) -> None:
        self.filas: list[FilaPlata] = []
        self.incidencias: list[Incidencia] = []
        self.originales: dict[int, dict[str, Any]] = {}
        self.claves: list[tuple[int, str, Hashable]] = []  # fila, identificador de la casilla, contenido
        self.leidas = 0

    def lote(self) -> Lote:
        self.incidencias.extend(regla_registros_duplicados(self.claves))
        return Lote(self.leidas, self.filas, self.incidencias, self.originales)

    def detenido(self, regla: str, detalle: str) -> Lote:
        return Lote(self.leidas, [], [_archivo(regla, detalle)], {})


class ProcesadorComputos2021:
    tabla = TABLA
    proceso = "2020-2021"

    def __init__(self, permitidas: Callable[[], Sequence[str]] | None = None) -> None:
        self._permitidas = permitidas or (lambda: campos_permitidos(CONJUNTO_IEEZ_2021))

    def leer(self, ruta: Path) -> Lote:
        lector = _Lector()
        permitidas = set(self._permitidas())
        try:
            for indice, hoja in enumerate(hojas(ruta), start=1):
                encontrada = _HOJA_2021.search(hoja.nombre)
                if encontrada is None:
                    return lector.detenido(
                        FORMATO_NO_ADMITIDO, f"La hoja «{hoja.nombre}» no es de un cómputo"
                    )
                faltantes = regla_columnas_faltantes(REQUERIDAS_2021, hoja.encabezados)
                if faltantes:
                    return Lote(lector.leidas, [], faltantes, {})
                self._leer_hoja(lector, indice, hoja, _CARGO_2021[encontrada.group(1).upper()], permitidas)
        except FormatoNoAdmitido as error:
            return lector.detenido(FORMATO_NO_ADMITIDO, str(error))
        return lector.lote()

    def _leer_hoja(self, lector: _Lector, indice: int, hoja: Hoja, cargo: str, permitidas: set[str]) -> None:
        posiciones = {c: i for i, c in enumerate(hoja.encabezados) if c in permitidas}
        de_votos = [c for c in posiciones if c not in IDENTIFICACION_2021]
        for numero, valores in hoja.filas:
            if all(_vacia(v) for v in valores):
                continue
            fila = indice * FILAS_POR_HOJA + numero
            celdas = {c: valores[i] if i < len(valores) else None for c, i in posiciones.items()}
            lector.leidas += 1
            lector.originales[fila] = {"hoja": hoja.nombre, "fila": numero, **_como_texto(celdas)}
            self._leer_casilla(lector, fila, numero, hoja.nombre, cargo, celdas, de_votos)

    def _leer_casilla(
        self,
        lector: _Lector,
        fila: int,
        numero: int,
        hoja: str,
        cargo: str,
        celdas: Mapping[str, object],
        de_votos: Sequence[str],
    ) -> None:
        incidencias: list[Incidencia] = []

        def numero_de(columna: str, *, es_voto: bool = False) -> int | None:
            valor, propias = entero(fila, columna, celdas.get(columna), es_voto=es_voto)
            incidencias.extend(propias)
            return valor

        votos = {c: numero_de(c, es_voto=True) for c in de_votos}
        total = numero_de("TOTAL_VOTOS")
        seccion = numero_de("SECCION")
        id_casilla = numero_de("ID_CASILLA")
        ext_contigua = numero_de("EXT_CONTIGUA")
        candidatura = numero_de("ID_TIPO_CANDIDATURA")
        distrito = numero_de("ID_DISTRITO_LOCAL")
        id_municipio = numero_de("ID_MUNICIPIO_LOCAL")
        lista_nominal = numero_de("LISTA_NOMINAL_CASILLA")
        tipo = _texto(celdas.get("TIPO_CASILLA")) or ""

        if tipo.upper() not in _TIPOS_2021:
            incidencias.append(
                _registro(VALOR_FUERA_CATALOGO, fila, "TIPO_CASILLA", "Tipo de casilla desconocido", tipo)
            )
        if candidatura not in _CANDIDATURA_2021[cargo]:
            incidencias.append(
                _registro(
                    VALOR_FUERA_CATALOGO,
                    fila,
                    "ID_TIPO_CANDIDATURA",
                    f"Tipo de candidatura inesperado en la hoja de {cargo}",
                    candidatura,
                )
            )
        if total is None:
            incidencias.append(_registro(VALOR_IMPOSIBLE, fila, "TOTAL_VOTOS", "El acta no trae total"))
        elif not any(i.accion is Accion.DETENER for i in incidencias):
            partes = sum(v for v in votos.values() if v is not None)
            incidencias.extend(regla_suma_fuera_tolerancia(fila, "TOTAL_VOTOS", partes, total))

        lector.incidencias.extend(incidencias)
        lector.claves.append(
            (
                fila,
                f"{cargo}, sección {seccion}, {tipo} {id_casilla}, contigua {ext_contigua}, {candidatura}",
                _contenido(votos, total, lista_nominal),
            )
        )
        lector.filas.append(
            FilaPlata(
                fila_origen=fila,
                cvegeo=ENTIDAD,
                valores={
                    "proceso": self.proceso,
                    "cargo": cargo,
                    "hoja": hoja,
                    "fila_hoja": numero,
                    "distrito_local": distrito,
                    "municipio_ieez": _texto(celdas.get("MUNICIPIO_LOCAL")) or "",
                    "id_municipio_ieez": id_municipio,
                    "seccion": seccion or None,  # 0 = voto desde el extranjero
                    "tipo_casilla": tipo,
                    "id_casilla": id_casilla,
                    "ext_contigua": ext_contigua,
                    "id_tipo_candidatura": candidatura,
                    "principio": "rp" if cargo == "diputacion" and candidatura == _RP_2021 else "mr",
                    "anulada": False,
                    "lista_nominal": lista_nominal,
                    "total_votos": total,
                    "estatus_acta": _texto(celdas.get("ESTATUS_ACTA")),
                    "instalada": _instalada(celdas.get("CASILLA_INSTALADA")),
                    "votos": votos,
                },
                tabla=TABLA,
            )
        )

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        return guardar_computos(version_id, carga_id, filas)


class ProcesadorComputos2024:
    tabla = TABLA
    proceso = "2023-2024"

    def __init__(self, permitidas: Callable[[], Sequence[str]] | None = None) -> None:
        self._permitidas = permitidas or (lambda: campos_permitidos(CONJUNTO_IEEZ_2024))

    def leer(self, ruta: Path) -> Lote:
        lector = _Lector()
        permitidas = set(self._permitidas())
        try:
            for indice, hoja in enumerate(hojas(ruta), start=1):
                cargo = _HOJAS_2024.get(hoja.nombre.strip().upper())
                if cargo is None:
                    return lector.detenido(
                        FORMATO_NO_ADMITIDO, f"La hoja «{hoja.nombre}» no es de un cómputo"
                    )
                faltantes = regla_columnas_faltantes(REQUERIDAS_2024[cargo], hoja.encabezados)
                if faltantes:
                    return Lote(lector.leidas, [], faltantes, {})
                self._leer_hoja(lector, indice, hoja, cargo, permitidas)
        except FormatoNoAdmitido as error:
            return lector.detenido(FORMATO_NO_ADMITIDO, str(error))
        return lector.lote()

    def _leer_hoja(self, lector: _Lector, indice: int, hoja: Hoja, cargo: str, permitidas: set[str]) -> None:
        posiciones = {c: i for i, c in enumerate(hoja.encabezados) if c in permitidas}
        de_votos = [c for c in posiciones if c not in IDENTIFICACION_2024]
        primera = "DISTRITO" if cargo == "diputacion" else "MUNICIPIO"
        for numero, valores in hoja.filas:
            if all(_vacia(v) for v in valores):
                continue
            celdas = {c: valores[i] if i < len(valores) else None for c, i in posiciones.items()}
            if es_nota_al_pie(celdas.get(primera), celdas.get("CASILLA")):
                continue
            fila = indice * FILAS_POR_HOJA + numero
            lector.leidas += 1
            lector.originales[fila] = {"hoja": hoja.nombre, "fila": numero, **_como_texto(celdas)}
            self._leer_casilla(lector, fila, numero, hoja.nombre, cargo, celdas, de_votos)

    def _leer_casilla(
        self,
        lector: _Lector,
        fila: int,
        numero: int,
        hoja: str,
        cargo: str,
        celdas: Mapping[str, object],
        de_votos: Sequence[str],
    ) -> None:
        incidencias: list[Incidencia] = []

        def numero_de(columna: str, celda: object, *, es_voto: bool = False) -> int | None:
            valor, propias = entero(fila, columna, celda, es_voto=es_voto)
            incidencias.extend(propias)
            return valor

        casilla = _texto(celdas.get("CASILLA")) or ""
        tipo = _CASILLA_2024.fullmatch(_sin_acentos(casilla))
        if tipo is None:
            incidencias.append(
                _registro(VALOR_FUERA_CATALOGO, fila, "CASILLA", "Tipo de casilla desconocido", casilla)
            )
        elif tipo.group("rp") and cargo != "diputacion":
            incidencias.append(
                _registro(
                    VALOR_FUERA_CATALOGO,
                    fila,
                    "CASILLA",
                    "Solo las diputaciones tienen acta de representación proporcional",
                    casilla,
                )
            )
        celda_seccion, anulada = seccion_2024(celdas.get("SECCIÓN"))
        seccion = numero_de("SECCIÓN", celda_seccion)
        anticipado = _sin_acentos(casilla).startswith("voto anticipado")
        if _vacia(celda_seccion) and not anticipado:
            incidencias.append(_registro(VALOR_IMPOSIBLE, fila, "SECCIÓN", "La casilla no trae sección"))
        distrito = None
        if cargo == "diputacion":
            distrito = distrito_2024(celdas.get("DISTRITO"))
            if distrito is None:
                incidencias.append(
                    _registro(
                        VALOR_FUERA_CATALOGO,
                        fila,
                        "DISTRITO",
                        "El distrito no termina en número romano",
                        celdas.get("DISTRITO"),
                    )
                )
        lista_nominal = numero_de("LISTA NOMINAL", celdas.get("LISTA NOMINAL"))

        # Anulada por el TRIJEZ: sin votos ni total, aunque el archivo traiga ceros.
        votos: dict[str, int | None] = {}
        total = None
        if not anulada:
            votos = {c: numero_de(c, celdas.get(c), es_voto=True) for c in de_votos}
            total = numero_de("VTOTAL", celdas.get("VTOTAL"))
            if total is None:
                incidencias.append(_registro(VALOR_IMPOSIBLE, fila, "VTOTAL", "El acta no trae total"))
            elif not any(i.accion is Accion.DETENER for i in incidencias):
                partes = sum(v for v in votos.values() if v is not None)
                incidencias.extend(regla_suma_fuera_tolerancia(fila, "VTOTAL", partes, total))

        municipio = _texto(celdas.get("MUNICIPIO")) or ""
        lector.incidencias.extend(incidencias)
        lector.claves.append(
            (
                fila,
                f"{cargo}, distrito {distrito}, {municipio}, sección {seccion}, {casilla}",
                _contenido(votos, total, lista_nominal),
            )
        )
        lector.filas.append(
            FilaPlata(
                fila_origen=fila,
                cvegeo=ENTIDAD,
                valores={
                    "proceso": self.proceso,
                    "cargo": cargo,
                    "hoja": hoja,
                    "fila_hoja": numero,
                    "distrito_local": distrito,
                    "municipio_ieez": municipio,
                    "id_municipio_ieez": None,
                    "seccion": seccion,
                    "tipo_casilla": casilla,
                    "id_casilla": None,
                    "ext_contigua": None,
                    "id_tipo_candidatura": None,
                    "principio": "rp" if tipo is not None and tipo.group("rp") else "mr",
                    "anulada": anulada,
                    "lista_nominal": lista_nominal,
                    "total_votos": total,
                    "estatus_acta": None,
                    "instalada": None,
                    "votos": votos,
                },
                tabla=TABLA,
            )
        )

    def guardar(self, version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
        return guardar_computos(version_id, carga_id, filas)


def _contenido(votos: Mapping[str, int | None], total: int | None, lista: int | None) -> Hashable:
    """Lo que distingue dos actas con el mismo identificador: si coincide, son copias."""
    return (tuple(sorted(votos.items())), total, lista)


def _como_texto(celdas: Mapping[str, object]) -> dict[str, str | None]:
    return {c: None if v is None else str(v) for c, v in celdas.items()}


def guardar_computos(version_id: int, carga_id: int, filas: Sequence[FilaPlata]) -> dict[int, int]:
    guardadas = ComputoCasillaIeez.objects.bulk_create(
        [
            ComputoCasillaIeez(
                version_id=version_id,
                carga_id=carga_id,
                cvegeo=str(f.cvegeo),
                fila_origen=f.fila_origen,
                **f.valores,
            )
            for f in filas
        ],
        batch_size=1000,
    )
    return {f.fila_origen: o.pk for f, o in zip(filas, guardadas, strict=True)}
