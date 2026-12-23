"""Archivos propios del operador (E10, sesión 4): reglas puras.

El operador sube audio, video o documentos que ya tiene, con ficha obligatoria. Audio y video (mp3, m4a, wav,
mp4) van a la cola de transcripción sin pasar por yt-dlp; documentos (PDF, texto, docx) van a la extracción de
texto. Decisiones del 9 nov 2026:

- **Formato:** por extensión y por la firma de los primeros bytes; si no coinciden, se rechaza. Las hojas de
  cálculo no entran aquí: son datos tabulares y van por la carpeta de entrada de M-08, con su filtro.
- **Ficha:** medio o canal (del catálogo, o uno nuevo que entra «por clasificar»), fecha, tipo, actor
  principal, URL de origen si existe y procedencia de una lista cerrada (D-76), **sin nombres** (R4, R9).
  La marca de medio propio sale del catálogo de medios (R8), no se escribe a mano.
- **Datos personales (RT-13, R1, R4):** el filtro de E6 trabaja por columnas y no sirve para un texto. Un
  documento se rechaza si trae una CURP, una clave de elector o un RFC de persona, o una lista de correos o de
  teléfonos. El motivo nunca lleva el contenido, solo cuántos hay. El audio no se puede revisar antes de
  transcribirlo: su transcripción pasa por la anonimización al ingresar (ADR-033), como todo texto.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import PurePath
from urllib.parse import urlsplit

from veta.entorno.dominio import transcripcion
from veta.entorno.dominio.parametros import ParametrosRecoleccion

AUDIO = frozenset({"mp3", "m4a", "wav", "mp4"})
DOCUMENTO = frozenset({"pdf", "txt", "docx"})
HOJAS = frozenset({"csv", "tsv", "xlsx", "xls", "ods"})
CLASE_AUDIO = "audio"
CLASE_DOCUMENTO = "documento"
BYTES_FIRMA = 16  # bytes del inicio que bastan para reconocer el formato

_CURP = re.compile(
    r"\b[A-Z][AEIOUX][A-Z]{2}\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[HMX]"
    r"(?:AS|BC|BS|CC|CL|CM|CS|CH|DF|DG|GT|GR|HG|JC|MC|MN|MS|NT|NL|OC|PL|QT|QR|SP|SL|SR|TC|TS|TL|VZ|YN|ZS|NE)"
    r"[B-DF-HJ-NP-TV-Z]{3}[A-Z\d]\d\b"
)
_CLAVE_ELECTOR = re.compile(r"\b[A-Z]{6}\d{8}[HM]\d{3}\b")
_RFC_PERSONA = re.compile(r"\b[A-ZÑ&]{4}\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[A-Z\d]{2}[A\d]\b")
_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TELEFONO = re.compile(r"(?<![\d\w])(?:\+?52[\s.-]?)?(?:\(?\d{2,3}\)?[\s.-]?)\d{3,4}[\s.-]?\d{4}(?![\d\w])")


class ArchivoInvalido(ValueError):
    """El archivo o su ficha no se aceptan; `errores` dice qué y por qué (todos juntos, sin contenido)."""

    def __init__(self, errores: Sequence[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = tuple(errores)


def extension(nombre: str) -> str:
    return PurePath(nombre).suffix.lower().lstrip(".")


def _firma_valida(ext: str, c: bytes) -> bool:
    if ext == "mp3":
        return c.startswith(b"ID3") or (len(c) > 1 and c[0] == 0xFF and c[1] & 0xE0 == 0xE0)
    if ext in ("m4a", "mp4"):
        return c[4:8] == b"ftyp"
    if ext == "wav":
        return c[:4] == b"RIFF" and c[8:12] == b"WAVE"
    if ext == "pdf":
        return c.startswith(b"%PDF-")
    if ext == "docx":
        return c.startswith(b"PK\x03\x04")
    if ext == "txt":
        return b"\x00" not in c
    return False


def clase_de_archivo(nombre: str, cabecera: bytes) -> str:
    """`audio` o `documento` según la extensión, confirmada con la firma de los primeros bytes."""
    ext = extension(nombre)
    if ext in HOJAS:
        raise ArchivoInvalido(
            [
                "archivo: las hojas de cálculo no se suben aquí; los datos tabulares entran por la carpeta "
                "de entrada (M-08), con su filtro por campo"
            ]
        )
    if ext not in AUDIO | DOCUMENTO:
        permitidos = ", ".join(sorted(AUDIO | DOCUMENTO))
        raise ArchivoInvalido([f"archivo: formato «{ext or 'sin extensión'}» no admitido ({permitidos})"])
    if not _firma_valida(ext, cabecera[:BYTES_FIRMA]):
        raise ArchivoInvalido([f"archivo: el contenido no corresponde a un archivo {ext}"])
    return CLASE_AUDIO if ext in AUDIO else CLASE_DOCUMENTO


def revisar_tamano(clase: str, n_bytes: int, p: ParametrosRecoleccion) -> None:
    limite_mb = p.max_mb_audio if clase == CLASE_AUDIO else p.max_mb_documento
    if n_bytes <= 0:
        raise ArchivoInvalido(["archivo: está vacío"])
    if n_bytes > limite_mb * 1024 * 1024:
        raise ArchivoInvalido([f"archivo: pasa del máximo de {limite_mb} MB para {clase}"])


@dataclass(frozen=True)
class CatalogosFicha:
    medios: Collection[int]
    tipos: Collection[str]
    actores: Collection[str]
    procedencias: Collection[str]


@dataclass(frozen=True)
class EntradaFicha:
    medio_id: int | None  # del catálogo de medios
    medio_nuevo: str  # o el nombre de uno que no está (entra «por clasificar»)
    fecha: date | None
    tipo: str
    actor: str
    url: str
    procedencia: str
    modelo: str = ""  # modelo de transcripción de un audio; vacío = el de por omisión


def validar_ficha(
    e: EntradaFicha, cat: CatalogosFicha, hoy: date, modelos: Collection[str] | None = None
) -> None:
    """Sin ficha completa no se acepta el archivo (criterio de E10). `modelos`: los de Whisper permitidos."""
    errores: list[str] = []
    nuevo = e.medio_nuevo.strip()
    if e.medio_id is None and not nuevo:
        errores.append("medio: falta el medio o canal (elige uno del catálogo o escribe uno nuevo)")
    elif e.medio_id is not None and nuevo:
        errores.append("medio: elige uno del catálogo o escribe uno nuevo, no los dos")
    elif e.medio_id is not None and e.medio_id not in cat.medios:
        errores.append("medio: no está en el catálogo de medios")
    if e.fecha is None:
        errores.append("fecha: falta la fecha")
    elif e.fecha > hoy:
        errores.append("fecha: no puede ser posterior a hoy")
    if e.tipo not in cat.tipos:
        errores.append(f"tipo: «{e.tipo}» no es un tipo válido")
    if e.actor not in cat.actores:
        errores.append("actor: falta el actor principal o no está en el catálogo de actores")
    if e.procedencia not in cat.procedencias:
        errores.append("procedencia: elige de quién se recibió (lista cerrada, sin nombres)")
    url = e.url.strip()
    if url and urlsplit(url).scheme not in ("http", "https"):
        errores.append("url: la URL de origen debe empezar con http:// o https://")
    error_modelo = None if modelos is None else transcripcion.error_de_modelo(e.modelo, modelos)
    if error_modelo:
        errores.append(error_modelo)
    if errores:
        raise ArchivoInvalido(errores)


def _telefonos(texto: str) -> set[str]:
    salida: set[str] = set()
    for m in _TELEFONO.finditer(texto):
        digitos = re.sub(r"\D", "", m.group(0))
        if len(digitos) == 12 and digitos.startswith("52"):
            digitos = digitos[2:]
        if len(digitos) == 10:
            salida.add(digitos)
    return salida


def datos_personales(texto: str, p: ParametrosRecoleccion) -> list[str]:
    """Motivos por los que un documento parece un padrón o una lista de personas (vacío: se acepta)."""
    mayus = texto.upper()
    motivos: list[str] = []
    for nombre, patron in (
        ("CURP", _CURP),
        ("clave de elector", _CLAVE_ELECTOR),
        ("RFC de persona", _RFC_PERSONA),
    ):
        n = len(set(patron.findall(mayus)))
        if n:
            motivos.append(f"datos personales: el documento trae {n} {nombre}; no se acepta (R1, R4)")
    correos = {c.lower() for c in _CORREO.findall(texto)}
    if len(correos) >= p.max_correos_documento:
        motivos.append(
            f"datos personales: el documento trae {len(correos)} correos distintos; "
            "parece una lista de personas"
        )
    telefonos = _telefonos(texto)
    if len(telefonos) >= p.max_telefonos_documento:
        motivos.append(
            f"datos personales: el documento trae {len(telefonos)} teléfonos distintos; "
            "parece una lista de personas"
        )
    return motivos


def titulo_de_ficha(tipo: str, medio: str, fecha: date) -> str:
    """Título del documento propio: sale de la ficha, nunca del nombre del archivo (puede traer nombres)."""
    return f"{tipo} · {medio} · {fecha.isoformat()}"
