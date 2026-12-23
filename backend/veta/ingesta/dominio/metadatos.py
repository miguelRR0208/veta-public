"""Metadatos de un paquete del INEGI para prellenar la ficha de M-08 (E6, sesión 3; RT-02).

Revisado contra paquetes reales (6 nov):
- **Texto «Clave: valor»** (`metadatos/metadato_mg_2025.txt` del Marco Geoestadístico; cp1252): `Title`,
  `Modified` (AAAA-MM-DD), `License`, `Temporal` (AAAA-MM-DD.), `Distribution` (URL).
- **XML** (`metadatos/*.xml` de localidades amanzanadas; declara ISO-8859-1 pero viene en UTF-16): `title`,
  pares `date`/`dateType` (se toma la de «Publicación») y `CI_OnlineResource_linkage`.

Solo se leen las llaves de la lista blanca: los metadatos traen nombre, teléfono y correo de personas
(`ContactPoint`, `Mbox`, `CI_ResponsibleParty_*`), que nunca se leen ni se guardan (R4, R9). Lo que no se
puede leer sin adivinar se deja vacío: el operador revisa y completa la ficha.
"""

import re
from datetime import date

# Llave del texto → campo de la ficha.
LLAVES_TEXTO = {
    "Title": "version",
    "Modified": "fecha_publicacion",
    "License": "licencia",
    "Temporal": "fecha_corte",
    "Distribution": "url_origen",
}
CAMPOS_FECHA = ("fecha_publicacion", "fecha_corte")
_FECHA = re.compile(r"(\d{4}-\d{2}-\d{2})")
_LINEA = re.compile(r"^([A-Za-z]+):\s*(.*)$")


def _fecha(texto: str) -> str:
    coincidencia = _FECHA.search(texto)
    if not coincidencia:
        return ""
    try:
        return date.fromisoformat(coincidencia.group(1)).isoformat()
    except ValueError:
        return ""


def _limpiar(campo: str, valor: str) -> str:
    valor = " ".join(valor.split())
    if campo in CAMPOS_FECHA:
        return _fecha(valor)
    if campo == "url_origen":
        url = valor.split()[0] if valor else ""
        return url if url.startswith("https://") else ""
    if campo == "licencia":
        return valor
    return valor.rstrip(".")


def de_texto(texto: str) -> dict[str, str]:
    """Campos de la ficha de un metadato «Clave: valor» (solo las llaves de la lista blanca)."""
    salida: dict[str, str] = {}
    for linea in texto.splitlines():
        coincidencia = _LINEA.match(linea.strip())
        if not coincidencia or coincidencia.group(1) not in LLAVES_TEXTO:
            continue
        campo = LLAVES_TEXTO[coincidencia.group(1)]
        valor = _limpiar(campo, coincidencia.group(2))
        if valor and campo not in salida:
            salida[campo] = valor
    return salida


def _etiqueta(texto: str, nombre: str) -> list[str]:
    return [" ".join(v.split()) for v in re.findall(rf"<{nombre}>(.*?)</{nombre}>", texto, re.S)]


def de_xml(texto: str) -> dict[str, str]:
    """Campos de la ficha de un metadato XML del INEGI (título, publicación y enlace)."""
    salida: dict[str, str] = {}
    titulo = next(iter(_etiqueta(texto, "title")), "")
    if titulo:
        salida["version"] = titulo.rstrip(".")
    fechas, tipos = _etiqueta(texto, "date"), _etiqueta(texto, "dateType")
    for valor, tipo in zip(fechas, tipos, strict=False):
        if "publicaci" in tipo.lower() and _fecha(valor):
            salida["fecha_publicacion"] = _fecha(valor)
            break
    enlace = next(iter(_etiqueta(texto, "CI_OnlineResource_linkage")), "")
    if enlace.startswith("https://"):
        salida["url_origen"] = enlace
    return salida
