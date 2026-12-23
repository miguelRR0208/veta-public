"""Configuración de la revisión automática por mecanismo (E6, RF-G-11, RT-13): qué exige cada uno.

`bronce.conjunto.configuracion` es un JSON que se edita en el panel. Cada mecanismo pide sus llaves; la
validación es la misma en el panel (al guardar) y en el revisor (antes de pedir nada a la red): una
configuración incompleta deja el conjunto en pausa con un aviso, nunca adivina.

- **M-01** URL fija: `url`.
- **M-02** API: `api` = `banxico` (`series`), `inegi` (`indicadores`, `area`, `fuente`), `datastore`
  (`resource_id`, `filtros`) o `denue` (`area`, `actividad`, `estrato`, `condicion`). Banxico, INEGI y
  DENUE exigen el nombre del token; el DataStore exige la lista de campos permitidos, que es lo único
  que se pide (R4, RT-13). El token de la API de indicadores del INEGI también sirve para el DENUE
  (verificado con una consulta el 8 nov 2026); cada conjunto guarda el nombre de su variable.
- **M-03** catálogo CKAN con descarga asistida (sesión 3): `paquete` (nombre o id del conjunto en el catálogo)
  y `motivo` (por qué el archivo se baja a mano: P-17, un bloqueo del sitio…; nunca se evade); opcionales
  `base` (API del catálogo; por omisión la de datos.gob.mx), `recurso` (expresión regular sobre el nombre,
  el formato o la URL de los recursos que cuentan) y `url_navegador` (dónde bajarlo; por omisión, la URL del
  recurso más reciente).
- **M-04** página con adjuntos: `pagina` y `patron_enlace` (expresión regular sobre la URL del adjunto).
- **M-05** PDF (sesión 3): `url` (PDF fijo) o `pagina` y `patron_enlace` (PDF publicado en una página, como
  M-04). Las tablas que se extraen esperan revisión humana (R7).
- Comunes y opcionales: `espera_entre_peticiones_s`, `tiempo_espera_s` y `max_mb`.
- Cualquier mecanismo (E13): `tablas`, la lista de tablas del archivo que el procesador lee (miembros de
  un ZIP por su nombre, hojas de un XLSX por su título). El filtro RT-13 revisa solo esas; si falta una,
  el archivo no entra.

Las URL se validan además contra los dominios bloqueados (R1): un conjunto no puede apuntar al IEEZ.
"""

import re
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from .red import dominio_bloqueado, esquema_permitido

API_BANXICO = "banxico"
API_INEGI = "inegi"
API_DATASTORE = "datastore"
API_DENUE = "denue"
APIS = (API_BANXICO, API_INEGI, API_DATASTORE, API_DENUE)

BASE_BANXICO = "https://www.banxico.org.mx/SieAPIRest/service/v1/"
BASE_INEGI = "https://www.inegi.org.mx/app/api/indicadores/desarrolladores/jsonxml/"
BASE_DATASTORE = "https://www.datos.gob.mx/api/3/action/"
BASE_DENUE = "https://www.inegi.org.mx/app/api/denue/v1/consulta/"

SERIES_POR_PETICION = 20
LIMITE_DATASTORE = 10_000
FUENTES_INEGI = ("BISE", "BIE")
ELECCION_ENLACE = ("mayor", "primero", "ultimo")

_SERIE_BANXICO = re.compile(r"[A-Z]{2}\d+")
_INDICADOR_INEGI = re.compile(r"\d+")
_AREA_INEGI = re.compile(r"\d{2,9}")
_PAQUETE_CKAN = re.compile(r"[a-z0-9][a-z0-9_\-]{1,99}")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

# Límites de los comunes: (mínimo, máximo).
COMUNES: dict[str, tuple[int, int]] = {
    "espera_entre_peticiones_s": (1, 600),
    "tiempo_espera_s": (5, 600),
    "max_mb": (1, 2000),
}


def _entero(config: Mapping[str, Any], llave: str, minimo: int, maximo: int, errores: list[str]) -> None:
    if llave not in config:
        return
    valor = config[llave]
    if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
        errores.append(f"«{llave}» debe ser un entero entre {minimo} y {maximo}")


def _url(
    config: Mapping[str, Any],
    llave: str,
    errores: list[str],
    bloqueados: Iterable[str],
    *,
    obligatoria: bool = True,
    permitir_local: bool = False,
) -> None:
    valor = config.get(llave)
    if valor is None and not obligatoria:
        return
    if not isinstance(valor, str) or not esquema_permitido(valor, permitir_local=permitir_local):
        errores.append(f"«{llave}» debe ser una URL https")
        return
    bloqueado = dominio_bloqueado(valor, bloqueados)
    if bloqueado:
        errores.append(f"«{llave}» apunta a {bloqueado}, que está en la lista de dominios bloqueados")


def _lista(config: Mapping[str, Any], llave: str, patron: re.Pattern[str], errores: list[str]) -> None:
    valor = config.get(llave)
    if not isinstance(valor, list) or not valor:
        errores.append(f"«{llave}» debe ser una lista no vacía")
        return
    malos = [str(v) for v in valor if not isinstance(v, str) or not patron.fullmatch(v)]
    if malos:
        errores.append(f"«{llave}» trae claves con formato inválido: {', '.join(malos[:5])}")
    if len(set(map(str, valor))) != len(valor):
        errores.append(f"«{llave}» trae claves repetidas")


def _m01(config: Mapping[str, Any], errores: list[str], bloqueados: Iterable[str], local: bool) -> None:
    _url(config, "url", errores, bloqueados, permitir_local=local)


def _banxico(config: Mapping[str, Any], errores: list[str]) -> None:
    _lista(config, "series", _SERIE_BANXICO, errores)
    _entero(config, "series_por_peticion", 1, 100, errores)
    if "fecha_inicio" in config:
        try:
            date.fromisoformat(str(config["fecha_inicio"]))
        except ValueError:
            errores.append("«fecha_inicio» debe ser una fecha AAAA-MM-DD")


def _inegi(config: Mapping[str, Any], errores: list[str]) -> None:
    _lista(config, "indicadores", _INDICADOR_INEGI, errores)
    area = config.get("area")
    if not isinstance(area, str) or not _AREA_INEGI.fullmatch(area):
        errores.append("«area» debe ser la clave de área geográfica del INEGI (dígitos, por ejemplo 00)")
    if config.get("fuente") not in FUENTES_INEGI:
        errores.append(f"«fuente» debe ser una de: {', '.join(FUENTES_INEGI)}")


def _datastore(config: Mapping[str, Any], errores: list[str], campos_permitidos: tuple[str, ...]) -> None:
    recurso = config.get("resource_id")
    if not isinstance(recurso, str) or not _UUID.fullmatch(recurso):
        errores.append("«resource_id» debe ser el identificador (UUID) del recurso en el DataStore")
    filtros = config.get("filtros", {})
    if not isinstance(filtros, dict) or not all(
        isinstance(k, str) and isinstance(v, str | int) and not isinstance(v, bool)
        for k, v in filtros.items()
    ):
        errores.append("«filtros» debe ser un objeto de campo a valor (texto o número)")
    _entero(config, "limite", 1, 32_000, errores)
    if not campos_permitidos:
        errores.append("el DataStore exige la lista de campos permitidos: solo se piden esos (RT-13)")


def _denue(config: Mapping[str, Any], errores: list[str]) -> None:
    """Configuración del DENUE (E7, Sesión 3, Q6): los filtros del método `Cuantificar`.

    `areas` son las claves municipales de 5 dígitos que se cuentan (Zacatecas, 32001-32058);
    `actividad` es `0` (todas) o claves de 2 a 6 dígitos separadas por comas; `estrato` es `0`
    (todos los tamaños) o un dígito del 1 al 7. Cuantificar no lleva texto de búsqueda: si
    aparece `condicion` (de BuscarAreaAct) se rechaza, y la vieja `area` de 2 dígitos también.
    """
    areas = config.get("areas")
    if (
        not isinstance(areas, list)
        or not areas
        or len(set(areas)) != len(areas)
        or not all(isinstance(a, str) and re.fullmatch(r"\d{5}", a) for a in areas)
    ):
        errores.append(
            "«areas» debe ser la lista de claves municipales de 5 dígitos (Zacatecas, 32001-32058)"
        )
    actividad = config.get("actividad")
    if not isinstance(actividad, str) or not (
        actividad == "0"
        or (actividad and all(p.isdigit() and 2 <= len(p) <= 6 for p in actividad.split(",")))
    ):
        errores.append("«actividad» debe ser «0» (todas) o claves de 2 a 6 dígitos separadas por comas")
    estrato = config.get("estrato")
    if not isinstance(estrato, str) or estrato not in ("0", "1", "2", "3", "4", "5", "6", "7"):
        errores.append("«estrato» debe ser «0» (todos) o un dígito del 1 al 7")
    if "condicion" in config:
        errores.append("«condicion» ya no existe: Cuantificar no lleva texto de búsqueda")
    if "area" in config:
        errores.append("«area» ya no existe: Cuantificar pide «areas» (claves municipales de 5 dígitos)")


def _m02(
    config: Mapping[str, Any],
    errores: list[str],
    bloqueados: Iterable[str],
    local: bool,
    campos_permitidos: tuple[str, ...],
    secreto_token: str | None,
) -> None:
    api = config.get("api")
    if api not in APIS:
        errores.append(f"«api» debe ser una de: {', '.join(APIS)}")
        return
    _url(config, "base", errores, bloqueados, obligatoria=False, permitir_local=local)
    if api == API_BANXICO:
        _banxico(config, errores)
    elif api == API_INEGI:
        _inegi(config, errores)
    elif api == API_DENUE:
        _denue(config, errores)
    else:
        _datastore(config, errores, campos_permitidos)
    if api in (API_BANXICO, API_INEGI, API_DENUE) and not secreto_token:
        errores.append(f"la API de {api} exige el nombre del token (VETA_TOKEN_…)")


def _m04(config: Mapping[str, Any], errores: list[str], bloqueados: Iterable[str], local: bool) -> None:
    _url(config, "pagina", errores, bloqueados, permitir_local=local)
    patron = config.get("patron_enlace")
    if not isinstance(patron, str) or not patron:
        errores.append("«patron_enlace» debe ser una expresión regular")
    else:
        try:
            compilado = re.compile(patron)
        except re.error as error:
            errores.append(f"«patron_enlace» no es una expresión regular válida: {error}")
        else:
            if compilado.groups > 1:
                errores.append("«patron_enlace» admite a lo más un grupo (el que ordena las versiones)")
    if config.get("elegir", "mayor") not in ELECCION_ENLACE:
        errores.append(f"«elegir» debe ser uno de: {', '.join(ELECCION_ENLACE)}")


def _patron(config: Mapping[str, Any], llave: str, errores: list[str], *, obligatorio: bool) -> None:
    patron = config.get(llave)
    if patron is None and not obligatorio:
        return
    if not isinstance(patron, str) or not patron:
        errores.append(f"«{llave}» debe ser una expresión regular")
        return
    try:
        re.compile(patron)
    except re.error as error:
        errores.append(f"«{llave}» no es una expresión regular válida: {error}")


def _m03(config: Mapping[str, Any], errores: list[str], bloqueados: Iterable[str], local: bool) -> None:
    paquete = config.get("paquete")
    if not isinstance(paquete, str) or not (_PAQUETE_CKAN.fullmatch(paquete) or _UUID.fullmatch(paquete)):
        errores.append(
            "«paquete» debe ser el nombre (minúsculas, dígitos, - y _) o el id del conjunto en el catálogo"
        )
    motivo = config.get("motivo")
    if not isinstance(motivo, str) or not motivo.strip():
        errores.append("«motivo» debe decir por qué el archivo se baja a mano (nunca se evade un bloqueo)")
    _url(config, "base", errores, bloqueados, obligatoria=False, permitir_local=local)
    _url(config, "url_navegador", errores, bloqueados, obligatoria=False, permitir_local=local)
    _patron(config, "recurso", errores, obligatorio=False)


def _m05(config: Mapping[str, Any], errores: list[str], bloqueados: Iterable[str], local: bool) -> None:
    if "url" in config and "pagina" in config:
        errores.append("M-05 lleva «url» (PDF fijo) o «pagina» con «patron_enlace», no los dos")
    elif "pagina" in config:
        _m04(config, errores, bloqueados, local)
    else:
        _url(config, "url", errores, bloqueados, permitir_local=local)


LLAVES_URL = ("url", "pagina", "base", "url_navegador")


def bloqueo_de_configuracion(
    configuracion: Mapping[str, Any] | None, bloqueados: Iterable[str]
) -> str | None:
    """El dominio bloqueado al que apunta alguna URL de la configuración, o `None` (R1)."""
    if not isinstance(configuracion, Mapping):
        return None
    bloqueados = tuple(bloqueados)
    for llave in LLAVES_URL:
        valor = configuracion.get(llave)
        if isinstance(valor, str):
            dominio = dominio_bloqueado(valor, bloqueados)
            if dominio:
                return dominio
    return None


def validar_configuracion(
    mecanismo: str,
    configuracion: Mapping[str, Any] | None,
    *,
    campos_permitidos: tuple[str, ...] = (),
    secreto_token: str | None = None,
    bloqueados: Iterable[str] = (),
    permitir_local: bool = False,
) -> list[str]:
    """Errores de la configuración del mecanismo; lista vacía si está completa.

    Solo valida los mecanismos con revisor (M-01 a M-05); los demás no llevan configuración de red.
    """
    config = configuracion or {}
    if not isinstance(config, Mapping):
        return ["la configuración debe ser un objeto JSON"]
    errores: list[str] = []
    bloqueados = tuple(bloqueados)
    for llave, (minimo, maximo) in COMUNES.items():
        _entero(config, llave, minimo, maximo, errores)
    tablas = config.get("tablas")
    if tablas is not None and not (
        isinstance(tablas, list) and tablas and all(isinstance(t, str) and t.strip() for t in tablas)
    ):
        errores.append("«tablas» debe ser una lista de nombres de tabla (miembros del ZIP u hojas del XLSX)")
    if mecanismo == "M-01":
        _m01(config, errores, bloqueados, permitir_local)
    elif mecanismo == "M-02":
        _m02(config, errores, bloqueados, permitir_local, campos_permitidos, secreto_token)
    elif mecanismo == "M-03":
        _m03(config, errores, bloqueados, permitir_local)
    elif mecanismo == "M-04":
        _m04(config, errores, bloqueados, permitir_local)
    elif mecanismo == "M-05":
        _m05(config, errores, bloqueados, permitir_local)
    return errores
