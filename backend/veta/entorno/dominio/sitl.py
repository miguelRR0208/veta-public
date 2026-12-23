"""Registros legislativos (IC-11, E10 sesión 5): reglas puras portadas de `recoleccion/3_trayectoria`.

`t1_inventario_lxii.py` leía la ficha de un diputado en el SITL de la LXII Legislatura (iniciativas,
proposiciones con punto de acuerdo y votaciones nominales por periodo) y `t2_textos.py` bajaba el texto de la
Gaceta Parlamentaria de las piezas que una persona marcaba como relevantes y leía su autoría en el
encabezado. Aquí se conservan sus expresiones y umbrales; lo único que cambia es que la legislatura, el
sitio, el sufijo de las páginas, el id del diputado y el apellido con que se reconoce la autoría vienen del
registro legislativo de cada actor (semilla `registro_legislativo.csv`, que llena el usuario: no se supone
qué rivales fueron diputados). Solo la Cámara de Diputados y solo a pedido (decisión del 9 nov 2026).

Lo que no se porta: el conteo de asistencias y el resumen en Markdown (no tienen tabla en VETA) y la
sugerencia de relevancia por palabras (en VETA el operador elige en el panel qué piezas traen su texto).
"""

import html
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

MESES = {
    m: i
    for i, m in enumerate(
        [
            "enero",
            "febrero",
            "marzo",
            "abril",
            "mayo",
            "junio",
            "julio",
            "agosto",
            "septiembre",
            "octubre",
            "noviembre",
            "diciembre",
        ],
        1,
    )
}
PREFIJOS = (("iniciativas", "iniciativa"), ("proposiciones", "punto_acuerdo"))
MIN_PALABRAS_GACETA = 80  # t2: menos palabras = enlace roto o página cambiada («no_encontrado»)
TIPOS_CON_TEXTO = ("iniciativa", "punto_acuerdo")


@dataclass(frozen=True)
class RegistroLegislativo:
    """Una legislatura de un actor en el SITL (semilla `registro_legislativo.csv`)."""

    actor: str
    legislatura: str  # LXII
    base_url: str  # https://sitllxii.diputados.gob.mx/
    sufijo: str  # lxii: las páginas se llaman `…_por_pernplxii.php`
    dipt: int
    apellido_gaceta: str  # se busca en «a cargo del diputado …» para leer la autoría
    nombre_gaceta: str  # «suscrita por los diputados <nombre>»: el actor encabeza la lista
    ids_prototipo: bool  # True: ids iguales a los del prototipo (sin el id del diputado)

    @property
    def clave(self) -> str:
        return f"{self.actor}-{self.legislatura.lower()}"

    def url(self, pagina: str) -> str:
        return self.base_url.rstrip("/") + "/" + pagina

    def ficha(self) -> str:
        return self.url(f"curricula.php?dipt={self.dipt}")

    def indice(self, prefijo: str) -> str:
        return self.url(f"{prefijo}_diputados_xperiodonp{self.sufijo}.php?dipt={self.dipt}")

    def periodo(self, prefijo: str, pert: str) -> str:
        return self.url(f"{prefijo}_por_pernp{self.sufijo}.php?iddipt={self.dipt}&pert={pert}")


# ------------------------------------------------------------------------------------------------ t1


def texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def fecha_iso(t: str | None) -> str:
    m = re.search(r"(\d{1,2})[- ]([A-Za-zé]+)[- ](\d{4})", t or "")
    if not m or m.group(2).lower() not in MESES:
        return ""
    return f"{m.group(3)}-{MESES[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"


def periodos(pagina: str, prefijo: str, reg: RegistroLegislativo) -> list[str]:
    patron = rf"{prefijo}_por_pernp{re.escape(reg.sufijo)}\.php\?iddipt={reg.dipt}&pert=(\d+)"
    return sorted(set(re.findall(patron, pagina)), key=int)


def filas_asuntos(pagina: str, tipo: str, base_url: str) -> list[dict[str, str]]:
    """Iniciativas: 4 celdas (título+rol | fecha+comisiones | sinopsis | estatus+Gaceta).
    Proposiciones: 5 celdas (proposición+rol | turno | resolutivos del proponente | resolutivos aprobados |
    trámite). Igual que `t1.filas_asuntos`."""
    salida = []
    for bloque in pagina.split("</tr>"):
        celdas = re.findall(r"<td[^>]*>(.*?)</td>", bloque, re.S)
        if len(celdas) < 4 or "Fecha de presentaci" not in bloque:
            continue
        if tipo == "punto_acuerdo" and len(celdas) >= 5:
            c0, c1, c2, _, c3 = celdas[-5:]
        else:
            c0, c1, c2, c3 = celdas[-4:]
        t0 = texto(c0)
        num = re.match(r"(\d+)\s+(.*)", t0)
        rol = "adherente" if "Adherente" in t0 else "proponente"
        titulo = re.split(r"\s(Proponente|Adherente|Suscribe|A nombre)", num.group(2) if num else t0)[
            0
        ].strip()
        comisiones = [texto(x) for x in re.findall(r"<b>\s*-\s*(.*?)</b>", c1, re.S)]
        unidas = "Unidas: " if "Unidas" in c1 else ""
        t3 = texto(c3)
        enlaces = [u.strip() for u in re.findall(r"href=['\"]([^'\"]+)['\"]", c3)]
        gaceta = [u for u in enlaces if "gaceta" in u or "senado.gob.mx" in u]
        dictamen = [u for u in enlaces if "dictamen" in u]
        salida.append(
            {
                "tipo": tipo,
                "numero": num.group(1) if num else "",
                "rol": rol,
                "fecha": fecha_iso(texto(c1)),
                "titulo": titulo,
                "comision": unidas + " ; ".join(comisiones),
                "sinopsis": texto(c2)[:2000],
                "estatus": t3.split(" con fecha")[0].split(" Publicación")[0].strip(),
                "fecha_estatus": fecha_iso(t3.split("con fecha")[1]) if "con fecha" in t3 else "",
                "url": gaceta[0] if gaceta else "",
                "url_dictamen": (base_url + dictamen[0]) if dictamen else "",
            }
        )
    return salida


_VOTOS = re.compile(
    r'class="TitulosVerde">\s*([^<]+?)\s*<|'
    r'class="smallVerde">\s*(\d+)\s*</td>\s*<td class="smallVerde">(.*?)</td>\s*'
    r'<td class="smallVerde">.*?</td>\s*<td class="smallVerde">(.*?)</td>',
    re.S | re.I,
)


def votaciones(pagina: str, periodo: str) -> list[dict[str, str]]:
    """Votaciones nominales de un periodo: la fecha llega como título verde y aplica a las filas que siguen
    (igual que el ciclo de `t1.main`)."""
    votos = []
    fecha = ""
    for m in _VOTOS.finditer(pagina):
        if m.group(1):
            fecha = fecha_iso(m.group(1).replace(" ", "-")) or fecha
        elif fecha:
            votos.append(
                {
                    "fecha": fecha,
                    "periodo": periodo,
                    "numero": m.group(2),
                    "asunto": texto(m.group(3)),
                    "sentido": texto(m.group(4)),
                }
            )
    return votos


# ------------------------------------------------------------------------------- hacia oro.trayectoria

# Autoría del prototipo (t2: autor, suscriptor; el SITL: adherente) → D-autoría del contrato, como
# `v1_tablas_veta.construir_trayectoria` (el suscriptor cuenta como adhesión, para dar el mismo resultado).
AUTORIA_CONTRATO = {"autor": "propia", "suscriptor": "adhesion", "adherente": "adhesion"}


def id_asunto(reg: RegistroLegislativo, a: dict[str, str], posicion: int) -> str:
    pref = "ini" if a["tipo"] == "iniciativa" else "pa"
    leg = reg.legislatura.lower() if reg.ids_prototipo else f"{reg.legislatura.lower()}-{reg.dipt}"
    return f"t-{leg}-{pref}-{a['fecha'].replace('-', '')}-{a['numero'] or posicion}"


def id_voto(reg: RegistroLegislativo, v: dict[str, str]) -> str:
    base = f"{v['fecha'].replace('-', '')}-{v['periodo']}-{v['numero']}"
    return f"v-{base}" if reg.ids_prototipo else f"v-{reg.legislatura.lower()}-{reg.dipt}-{base}"


def _sentido(resultado: str) -> str | None:
    normal = resultado.strip().lower().replace("ó", "o")
    return {
        "a favor": "a_favor",
        "en contra": "en_contra",
        "abstencion": "abstencion",
        "ausente": "ausente",
    }.get(normal)


def a_trayectoria(
    reg: RegistroLegislativo,
    asuntos: Sequence[dict[str, str]],
    votos: Sequence[dict[str, str]],
    paginas: Sequence[str],
) -> list[dict[str, object]]:
    """Filas de `oro.trayectoria` con las reglas de `v1_tablas_veta.construir_trayectoria`. Una pieza sin
    enlace a la Gaceta toma como fuente oficial la página del periodo en el SITL (el prototipo la marcaba como
    error «sin fuente oficial»); `paginas` trae, en el orden de `asuntos`, la página de la que salió cada
    uno."""
    filas: list[dict[str, object]] = []
    for i, a in enumerate(asuntos):
        notas = [f"rol en el SITL: {a['rol']}"]
        if a.get("comision"):
            notas.append(f"comisión: {a['comision']}")
        autoria = AUTORIA_CONTRATO.get(a["rol"]) if a["rol"] == "adherente" else None
        if autoria is None:
            notas.append("autoría por verificar en la Gaceta")
        resultado = a.get("estatus", "")
        if a.get("fecha_estatus"):
            resultado += f" ({a['fecha_estatus'][:10]})"
        filas.append(
            {
                "registro_id": id_asunto(reg, a, i),
                "actor": reg.actor,
                "fecha": a["fecha"][:10],
                "tipo": a["tipo"],
                "descripcion": a["titulo"],
                "autoria": autoria,
                "resultado": resultado or None,
                "sentido_voto": None,
                "fuente_oficial_url": a["url"] or (paginas[i] if i < len(paginas) else reg.ficha()),
                "notas": "; ".join(notas),
            }
        )
    for v in votos:
        filas.append(
            {
                "registro_id": id_voto(reg, v),
                "actor": reg.actor,
                "fecha": v["fecha"],
                "tipo": "votacion",
                "descripcion": v["asunto"],
                "autoria": None,
                "resultado": v["sentido"] or None,
                "sentido_voto": _sentido(v["sentido"]),
                "fuente_oficial_url": reg.periodo("votaciones", v["periodo"]),
                "notas": "",
            }
        )
    return filas


def duplicados(filas: Sequence[dict[str, object]]) -> list[str]:
    vistos: set[object] = set()
    repetidos = []
    for f in filas:
        if f["registro_id"] in vistos:
            repetidos.append(str(f["registro_id"]))
        vistos.add(f["registro_id"])
    return repetidos


# ------------------------------------------------------------------------------------------------ t2


def a_texto(fragmento: str) -> str:
    fragmento = re.sub(r"\s*\n\s*", " ", fragmento)  # la Gaceta corta renglones a ancho fijo: se unen
    f = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>|</li>|</tr>", "\n", fragmento)
    f = html.unescape(re.sub(r"<[^>]+>", " ", f))
    lineas = [" ".join(linea.split()) for linea in f.splitlines()]
    return "\n".join(linea for linea in lineas if linea)


def recortar(pagina: str, ancla: str) -> str:
    m = re.search(rf"<a[^>]+(?:name|id)=[\"']?{re.escape(ancla)}[\"']?[^>]*>", pagina)
    if not m:
        return ""
    sig = re.search(r"<a[^>]+(?:name|id)=[\"']?[A-Za-z]+\d+[\"']?[^>]*>", pagina[m.end() :])
    fin = m.end() + sig.start() if sig else len(pagina)
    return a_texto(pagina[m.start() : fin])


def _sin_acentos(t: str) -> str:
    """E8, sesión 5: el SITL escribe «Renteria» y la Gaceta puede escribir «Renteria»."""
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def autoria_gaceta(texto_pieza: str, apellido: str, nombre: str) -> str:
    """Lee el encabezado de la Gaceta: «a cargo del diputado X» o «suscrita por los diputados X y …».
    Devuelve la etiqueta del prototipo (`autor` o `suscriptor`; ver `AUTORIA_CONTRATO`).
    El prototipo buscaba «arriaga» y «suscrita por
    los diputados eduardo arriaga»; aquí el apellido y el nombre salen del registro del actor."""
    inicio = _sin_acentos(" ".join(texto_pieza.split()[:80]).lower())
    apellido = _sin_acentos(apellido.strip().lower())
    m = re.search(
        r"a cargo (?:del diputado |de la diputada |de )?([a-záéíóúñ .]+?)(?:,| y | del | de los| suscrita)",
        inicio,
    )
    if apellido and m and apellido in m.group(1):
        return "autor"
    nombre = _sin_acentos(nombre.strip().lower())
    if nombre and re.search(rf"suscrita por los diputados {re.escape(nombre)}", inicio):
        return "autor"
    return "suscriptor"


def partir_url(url: str) -> tuple[str, str]:
    """(página, ancla) de un enlace a la Gaceta."""
    pagina, _, ancla = url.strip().partition("#")
    return pagina, ancla.strip()


def es_pdf(url: str) -> bool:
    return partir_url(url)[0].lower().endswith(".pdf")


def palabras(t: str) -> int:
    return len(t.split())
