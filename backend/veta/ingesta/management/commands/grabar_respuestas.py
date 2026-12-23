"""Graba respuestas reales de las fuentes para las pruebas de los revisores (E6). Se corre a mano, nunca en
las pruebas ni en `verificar.sh`:

    docker compose run --rm --no-deps web python manage.py grabar_respuestas [nombre ...]

Cada especificación de `veta/ingesta/tests/grabadas/especificaciones.json` dice qué URL pedir y, si hace
falta, qué token (`VETA_TOKEN_*`) y dónde va (encabezado o `{token}` en la URL). Se pide con el mismo cliente
que usan los revisores: HTTPS verificado, `robots.txt`, agente identificable, espera entre peticiones y
dominios bloqueados (se leen de la semilla, sin base de datos).

Antes de escribir nada se comprueba que la respuesta no lleve el token ni nombres de campo de datos
personales (RT-13): en los registros que leerá el revisor (`rutas_registros`) o, si la especificación no
las da, en todo el JSON. Al HTML se le retiran los datos de contacto que traiga (R9). Por cada nombre quedan
dos archivos: el cuerpo (`<nombre>.<ext>`) y sus metadatos (`<nombre>.meta.json`: URL sin secretos, código,
ETag, Last-Modified y tipo de contenido).
"""

import csv
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from openpyxl import load_workbook

from veta.compartido.datos_personales import retirar_datos_personales
from veta.ingesta.adaptadores.archivos.xlsx import encabezados_xlsx
from veta.ingesta.adaptadores.red.cliente import ClienteHttp
from veta.ingesta.adaptadores.secretos import SecretosEntorno
from veta.ingesta.dominio.filtro import Sensibilidad, clasificar_columna, filtrar
from veta.ingesta.dominio.reglas import regla_campos_personales
from veta.ingesta.dominio.respuestas import registros
from veta.ingesta.puertos.bronce import FormatoNoAdmitido
from veta.ingesta.puertos.revision import ErrorRevision, RevisionEnPausa

CARPETA = Path(settings.BASE_DIR) / "veta" / "ingesta" / "tests" / "grabadas"
ENCABEZADOS_GUARDADOS = ("etag", "last-modified", "content-type", "content-length", "retry-after")
SEMILLA_BLOQUEADOS = Path(settings.BASE_DIR) / "catalogos" / "dominios_bloqueados.csv"


def _bloqueados() -> list[str]:
    if not SEMILLA_BLOQUEADOS.exists():
        return []
    with SEMILLA_BLOQUEADOS.open(encoding="utf-8", newline="") as archivo:
        return [fila["dominio"] for fila in csv.DictReader(archivo)]


def _llaves(valor: Any, salida: dict[str, None]) -> None:
    if isinstance(valor, dict):
        for llave, interno in valor.items():
            salida.setdefault(str(llave))
            _llaves(interno, salida)
    elif isinstance(valor, list):
        for interno in valor:
            _llaves(interno, salida)


def _personales(columnas: list[str], solo_absolutas: bool = False) -> list[str]:
    """Columnas que detienen la grabación. Con `solo_absolutas` (revisado a mano y anotado en la
    especificación) solo detienen CURP, RFC, correo y clave de elector: «nombre de la institución» o
    «cuentas por celular» son conteos agregados."""
    if solo_absolutas:
        return [c for c in columnas if clasificar_columna(c) is Sensibilidad.ABSOLUTA]
    resultado = filtrar(columnas, permitido=True, campos_permitidos=None)
    return [i.columna or i.detalle for i in regla_campos_personales(resultado)]


def _textos_xlsx(ruta: Path, filas: int = 15) -> dict[str, list[str]]:
    """Encabezados de cada hoja; si una hoja no tiene uno reconocible (un menú), los textos de sus primeras
    filas. Así se revisa todo el libro aunque el lector de RT-13 no lo admita tal cual."""
    try:
        return encabezados_xlsx(ruta)
    except FormatoNoAdmitido:
        libro = load_workbook(ruta, read_only=True, data_only=True)
        try:
            return {
                hoja.title: [
                    str(v).strip()
                    for fila in hoja.iter_rows(max_row=filas, values_only=True)
                    for v in fila
                    if isinstance(v, str) and v.strip()
                ]
                for hoja in libro.worksheets
            }
        finally:
            libro.close()


class Command(BaseCommand):
    help = "Graba respuestas reales de las fuentes para las pruebas de los revisores (solo a mano)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("nombres", nargs="*", help="Solo estas especificaciones (por defecto, todas)")
        parser.add_argument("--especificaciones", default=str(CARPETA / "especificaciones.json"))

    def handle(self, *args: Any, **opciones: Any) -> None:
        especificaciones = json.loads(Path(opciones["especificaciones"]).read_text(encoding="utf-8"))
        elegidas = [
            e for e in especificaciones if not opciones["nombres"] or e["nombre"] in opciones["nombres"]
        ]
        if not elegidas:
            raise CommandError("Ninguna especificación con esos nombres")
        secretos = SecretosEntorno()
        tokens = {e["token"]: secretos.obtener(e["token"]) for e in elegidas if e.get("token")}
        faltan = [nombre for nombre, valor in tokens.items() if not valor]
        if faltan:
            raise CommandError(f"Faltan en el entorno: {', '.join(faltan)}")
        cliente = ClienteHttp(
            agente=settings.VETA_RED_AGENTE,
            bloqueados=_bloqueados(),
            espera_minima_s=max(float(settings.VETA_RED_ESPERA_S), 5.0),
            intermedios=Path(settings.VETA_RED_INTERMEDIOS),
            secretos=[v for v in tokens.values() if v],
        )
        CARPETA.mkdir(parents=True, exist_ok=True)
        fallidas: list[str] = []
        for especificacion in elegidas:
            try:
                self._grabar(cliente, especificacion, tokens.get(especificacion.get("token") or "") or "")
            except (ErrorRevision, RevisionEnPausa) as error:
                fallidas.append(especificacion["nombre"])
                self.stderr.write(f"{especificacion['nombre']}: no se grabó ({error})")
        self.stdout.write(f"Peticiones hechas: {cliente.peticiones}")
        if fallidas:
            raise CommandError(f"Sin grabar: {', '.join(fallidas)}")

    def _grabar(self, cliente: ClienteHttp, e: dict[str, Any], token: str) -> None:
        nombre, extension = e["nombre"], e["extension"]
        url = str(e["url"]).replace("{token}", token)
        encabezados = {str(k): str(v).replace("{token}", token) for k, v in e.get("encabezados", {}).items()}
        respuesta = cliente.obtener(url, encabezados=encabezados)
        cuerpo = respuesta.cuerpo or b""
        if token and token.encode() in cuerpo:
            raise RevisionEnPausa("la respuesta trae el token; no se graba")
        if extension == "json":
            contenido = json.loads(cuerpo.decode("utf-8-sig"))
            llaves: dict[str, None] = {}
            if e.get("rutas_registros"):  # lo mismo que leerá el filtro RT-13 del revisor
                for ruta in e["rutas_registros"]:
                    for registro in registros(contenido, ruta):
                        llaves.update(dict.fromkeys(map(str, registro)))
            else:
                _llaves(contenido, llaves)
            personales = _personales(list(llaves), bool(e.get("solo_absolutas")))
            if personales:
                raise RevisionEnPausa(f"campos de datos personales {personales}; no se graba")
        elif extension in ("html", "txt"):
            texto = cuerpo.decode("utf-8", errors="replace")
            cuerpo = retirar_datos_personales(texto).encode("utf-8")
        destino = CARPETA / f"{nombre}.{extension}"
        destino.write_bytes(cuerpo)
        if extension == "xlsx":
            absolutas = bool(e.get("solo_absolutas"))
            personales = [c for cols in _textos_xlsx(destino).values() for c in _personales(cols, absolutas)]
            if personales:
                destino.unlink()
                raise RevisionEnPausa(f"columnas de datos personales {personales}; no se graba")
        meta = {
            "url": cliente.ocultar(respuesta.url).replace(token, "{token}") if token else respuesta.url,
            "codigo": respuesta.codigo,
            "encabezados": {k: v for k, v in respuesta.encabezados.items() if k in ENCABEZADOS_GUARDADOS},
            "grabada": date.today().isoformat(),
        }
        (CARPETA / f"{nombre}.meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        self.stdout.write(f"{nombre}: {respuesta.codigo}, {len(cuerpo):,} bytes")
        if os.environ.get("VETA_GRABAR_DETALLE"):
            self.stdout.write(json.dumps(meta, ensure_ascii=False))
