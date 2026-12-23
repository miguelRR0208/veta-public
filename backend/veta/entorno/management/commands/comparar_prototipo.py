"""Compara lo que encontró VETA con las salidas del prototipo sobre el mismo rango (ADR-026; E10 sesión 5).

`python manage.py comparar_prototipo --prototipo /prototipo --desde 2026-10-20 --hasta 2026-10-31`

Lee `datos/prensa/documentos.csv` y `datos/extraccion/afirmaciones.csv` de la carpeta `recoleccion/` (montada
de solo lectura) y las piezas de prensa de `bronce.documento_crudo`. Escribe un informe en Markdown con la
diferencia documento por documento y, para la semana en paralelo, los conteos de afirmaciones por actor y
tema.
No sale a la red ni escribe en la base.
"""

import csv
import os
from argparse import ArgumentParser
from collections import Counter
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError

from veta.entorno.adaptadores.orm.discurso import Afirmacion
from veta.entorno.adaptadores.orm.recoleccion import BusquedaDiscurso, DocumentoCrudo
from veta.entorno.dominio.comparacion import Pieza, comparar, informe

ZONA = ZoneInfo("America/Mexico_City")
PRENSA = ("google_news", "wordpress", "lectura_manual")


def _csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def _origen(origenes: str) -> str:
    return "wordpress" if origenes.startswith("wp") else "google_news"


class Command(BaseCommand):
    help = "Compara la prensa encontrada por VETA con la del prototipo en un rango [desde, hasta)."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--prototipo", default=os.environ.get("VETA_PROTOTIPO", ""))
        parser.add_argument("--desde", required=True, type=date.fromisoformat)
        parser.add_argument("--hasta", required=True, type=date.fromisoformat)
        parser.add_argument("--salida", default="", help="Archivo .md (vacío: a la salida estándar)")

    def handle(self, *args: Any, **o: Any) -> None:
        raiz = Path(o["prototipo"])
        docs = raiz / "datos" / "prensa" / "documentos.csv"
        if not docs.exists():
            raise CommandError(f"No encuentro {docs}: monta recoleccion/ y pasa --prototipo")
        desde, hasta = o["desde"].isoformat(), o["hasta"].isoformat()
        filas = _csv(docs)
        prototipo = [
            Pieza(
                f["doc_id"],
                f["fecha_publicacion"][:10],
                f["medio"],
                f["dominio"],
                f["titulo"],
                f["estado_texto"],
                _origen(f["origenes"]),
            )
            for f in filas
        ]
        corte = max((p.fecha for p in prototipo if p.fecha), default="")
        inicio = datetime.combine(o["desde"], time(0), ZONA)
        fin = datetime.combine(o["hasta"], time(0), ZONA)
        crudos = (
            DocumentoCrudo.objects.filter(
                mecanismo_id__in=PRENSA, fecha_publicacion__gte=inicio, fecha_publicacion__lt=fin
            )
            .select_related("medio")
            .prefetch_related("busquedas")
        )
        veta = [
            Pieza(
                d.doc_id,
                d.fecha_publicacion.astimezone(ZONA).date().isoformat() if d.fecha_publicacion else "",
                d.medio.nombre if d.medio else "",
                (d.medio.dominio or "") if d.medio else "",
                d.titulo,
                str(d.estado_texto_id),
                str(d.mecanismo_id),
                tuple(b.consulta for b in d.busquedas.all()),
            )
            for d in crudos
        ]
        sitios = set(
            BusquedaDiscurso.objects.filter(mecanismo_id="wordpress", activa=True)
            .exclude(sitio=None)
            .values_list("sitio", flat=True)
        )
        c = comparar(
            prototipo, veta, desde, hasta, sitios_wp_veta={str(s) for s in sitios}, corte_prototipo=corte
        )
        texto = informe(c) + self._afirmaciones(raiz, filas, desde, hasta, inicio, fin)
        if o["salida"]:
            Path(o["salida"]).write_text(texto, encoding="utf-8")
            self.stdout.write(f"Informe en {o['salida']}: {len(c.diferencias)} diferencias")
        else:
            self.stdout.write(texto)

    def _afirmaciones(
        self, raiz: Path, docs: list[dict[str, str]], desde: str, hasta: str, inicio: datetime, fin: datetime
    ) -> str:
        """Conteos por actor y tema (la semana en paralelo compara así las capturas, no fila por fila)."""
        ruta = raiz / "datos" / "extraccion" / "afirmaciones.csv"
        en_rango = {f["doc_id"] for f in docs if desde <= f["fecha_publicacion"][:10] < hasta}
        proto: Counter[tuple[str, str]] = Counter()
        if ruta.exists():
            proto.update((a["actor"], a["tema"]) for a in _csv(ruta) if a["doc_id"] in en_rango)
        veta: Counter[tuple[str, str]] = Counter(
            Afirmacion.objects.filter(
                vigente=True,
                lote_captura__isnull=False,
                documento__fecha__gte=inicio.date(),
                documento__fecha__lt=fin.date(),
            ).values_list("actor__clave", "tema__clave")
        )
        claves = sorted(proto.keys() | veta.keys())
        lineas = ["", "## Afirmaciones por actor y tema (conteos)", "", "| Actor | Tema | Prototipo | VETA |"]
        lineas.append("| --- | --- | ---: | ---: |")
        lineas += [f"| {a} | {t} | {proto[(a, t)]} | {veta[(a, t)]} |" for a, t in claves]
        if not claves:
            lineas.append("| — | — | 0 | 0 |")
        return "\n".join(lineas) + "\n"
