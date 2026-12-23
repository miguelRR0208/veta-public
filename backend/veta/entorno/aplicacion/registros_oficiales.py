"""Registros legislativos del SITL y textos de la Gaceta (IC-11, E10 sesión 5).

- **Inventario** (`inventariar`): port de `t1_inventario_lxii.py` para una legislatura de un actor (semilla
  `registro_legislativo.csv`). Lee el índice y los periodos de iniciativas, proposiciones y votaciones; cada
  corrida es una versión del conjunto «Registros legislativos» (F-40) con su manifiesto, y sus filas entran a
  `oro.trayectoria` (hechos públicos, verificados por ser registro oficial). Lo que ya trajo el paquete del
  prototipo no se toca: el paquete y VETA se reparten por la primera versión de cada registro.
- **Texto de la Gaceta** (`traer_gaceta`): port de `t2_textos.py` para una pieza que el operador elige en el
  panel (en el prototipo, la columna `relevante`). Recorta la pieza por su ancla, lee la autoría en el
  encabezado, guarda el texto como original en bronce y en plata (anonimizado, ADR-033) y lo manda al
  siguiente lote de trayectoria. Un PDF no se lee (aviso: pegar a mano).
- Solo a pedido y por el cliente HTTP común (certificados verificados, dominios bloqueados, espera entre
  peticiones). Nada se evade: un error queda en el resultado y en la bitácora.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from datetime import time as hora
from zoneinfo import ZoneInfo

from veta.entorno.aplicacion.recolectar import ConfiguracionRecoleccion
from veta.entorno.aplicacion.transcribir import texto_plata_documento
from veta.entorno.dominio import sitl
from veta.entorno.puertos.recoleccion import RepositorioRecoleccion
from veta.entorno.puertos.registros import ConteoTrayectoria, RepositorioRegistros
from veta.entorno.puertos.transcripcion import DocumentoNuevo
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import operacion

FUENTE = "F-40"
CONJUNTO = "Registros legislativos"
MEDIO_LEGISLATIVO = "Cámara de Diputados (Gaceta Parlamentaria / SITL)"  # el nombre del prototipo (v1)
ZONA = ZoneInfo("America/Mexico_City")

ExtraerSinAncla = Callable[[str], str]  # página sin anclas (p. ej. Gaceta del Senado): trafilatura en t2
ArmarLotes = Callable[[], tuple[list[str], list[str]]]


class ErrorSitl(Exception):
    pass


def leer(cliente: red.ClienteWeb, url: str) -> str:
    r = cliente.obtener(url)
    if r.codigo != 200 or r.cuerpo is None:
        raise ErrorSitl(f"{url}: respuesta {r.codigo}")
    return r.cuerpo.decode("utf-8", "replace")  # el contenido viene en UTF-8 (t1)


@dataclass
class ResultadoSitl:
    registro: str
    version_id: int | None = None
    asuntos: int = 0
    votaciones: int = 0
    periodos: dict[str, int] = field(default_factory=dict)
    conteo: ConteoTrayectoria = field(default_factory=ConteoTrayectoria)
    avisos: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)

    def resumen(self) -> dict[str, object]:
        c = self.conteo
        return {
            "registro": self.registro,
            "version_id": self.version_id,
            "asuntos": self.asuntos,
            "votaciones": self.votaciones,
            "periodos": self.periodos,
            "nuevas": c.nuevas,
            "actualizadas": c.actualizadas,
            "sin_cambio": c.sin_cambio,
            "del_paquete": c.del_paquete,
            "avisos": self.avisos[:50],
            "errores": self.errores[:50],
        }


def inventariar(
    reg: sitl.RegistroLegislativo,
    cliente: red.ClienteWeb,
    repo: RepositorioRegistros,
    *,
    obtenido_por: str,
    usuario_id: int | None,
    hoy: date,
) -> ResultadoSitl:
    r = ResultadoSitl(reg.clave)
    asuntos: list[dict[str, str]] = []
    paginas: list[str] = []
    votos: list[dict[str, str]] = []
    try:
        for prefijo, tipo in sitl.PREFIJOS:
            lista = sitl.periodos(leer(cliente, reg.indice(prefijo)), prefijo, reg)
            r.periodos[tipo] = len(lista)
            for p in lista:
                url = reg.periodo(prefijo, p)
                filas = sitl.filas_asuntos(leer(cliente, url), tipo, reg.base_url)
                asuntos += filas
                paginas += [url] * len(filas)
        lista = sitl.periodos(leer(cliente, reg.indice("votaciones")), "votaciones", reg)
        r.periodos["votacion"] = len(lista)
        for p in lista:
            votos += sitl.votaciones(leer(cliente, reg.periodo("votaciones", p)), p)
    except (ErrorSitl, red.ErrorRed, red.AccesoDetenido) as error:
        r.errores.append(str(error))
        _bitacora("inventario_sitl", None, usuario_id, r.resumen())
        return r  # sin inventario completo no se escribe nada: una corrida a medias retiraría registros
    for tipo, n in r.periodos.items():
        if n == 0:
            r.avisos.append(
                f"{tipo}: el índice no trae periodos (¿cambió el sitio o el sufijo de las páginas?)"
            )
    r.asuntos, r.votaciones = len(asuntos), len(votos)
    trayectoria = sitl.a_trayectoria(reg, asuntos, votos, paginas)
    validas, vistos = [], set()
    for f in trayectoria:
        if not f["fecha"]:
            r.avisos.append(f"{f['registro_id']}: sin fecha legible; no entra")
        elif f["registro_id"] in vistos:
            r.avisos.append(f"{f['registro_id']}: id repetido; se conserva el primero")
        else:
            vistos.add(f["registro_id"])
            validas.append(f)
    manifiesto = {
        "registro": asdict(reg),
        "leido_en": datetime.now(ZONA).isoformat(),  # dos lecturas iguales son dos versiones
        "asuntos": asuntos,
        "votaciones": votos,
    }
    contenido = json.dumps(manifiesto, ensure_ascii=False, indent=1).encode()
    r.version_id = red.registrar_corrida(
        FUENTE,
        CONJUNTO,
        f"sitl-{reg.clave}-{hoy.isoformat()}.json",
        contenido,
        obtenido_por=obtenido_por,
        ficha={"registro": reg.clave, "asuntos": r.asuntos, "votaciones": r.votaciones},
    )
    r.conteo = repo.guardar_trayectoria(validas, r.version_id)
    _bitacora("inventario_sitl", None, usuario_id, r.resumen())
    return r


@dataclass
class ResultadoGaceta:
    registro_id: str
    estado: str  # ok | no_existe | sin_texto | sin_url | ya_existe | pdf_manual | no_encontrado | error
    palabras: int = 0
    autoria: str | None = None
    lotes: list[str] = field(default_factory=list)
    mensaje: str = ""


def _fecha_hora(fecha: str) -> datetime | None:
    try:
        return datetime.combine(date.fromisoformat(fecha), hora(0, 0), ZONA)
    except ValueError:
        return None


def traer_gaceta(
    registro_id: str,
    registros: dict[str, sitl.RegistroLegislativo],
    cliente: red.ClienteWeb,
    repo: RepositorioRegistros,
    plata: RepositorioRecoleccion,
    config: ConfiguracionRecoleccion,
    *,
    extraer_sin_ancla: ExtraerSinAncla,
    armar_lotes: ArmarLotes,
    obtenido_por: str,
    usuario_id: int | None,
) -> ResultadoGaceta:
    """`registros` = {actor: registro} para leer la autoría; sin registro, la autoría queda como estaba."""
    pieza = repo.pieza(registro_id)
    if pieza is None:
        return ResultadoGaceta(registro_id, "no_existe", mensaje="No existe ese registro de trayectoria")
    if pieza.tipo not in sitl.TIPOS_CON_TEXTO:
        return ResultadoGaceta(
            registro_id, "sin_texto", mensaje="Solo iniciativas y puntos de acuerdo traen texto"
        )
    url = pieza.fuente_oficial_url
    if "gaceta" not in url and "senado.gob.mx" not in url:
        return ResultadoGaceta(registro_id, "sin_url", mensaje="El registro no enlaza a la Gaceta")
    if repo.documento_existe(registro_id):
        return ResultadoGaceta(registro_id, "ya_existe", mensaje="Su texto ya está en VETA (paquete o VETA)")
    if sitl.es_pdf(url):
        return ResultadoGaceta(
            registro_id, "pdf_manual", mensaje="La Gaceta lo publica en PDF: se lee a mano"
        )
    pagina_url, ancla = sitl.partir_url(url)
    try:
        pagina = leer(cliente, pagina_url)
    except (ErrorSitl, red.ErrorRed, red.AccesoDetenido) as error:
        resultado = ResultadoGaceta(registro_id, "error", mensaje=str(error))
        _bitacora("gaceta", registro_id, usuario_id, asdict(resultado))
        return resultado
    texto = sitl.recortar(pagina, ancla) if ancla else extraer_sin_ancla(pagina)
    palabras = sitl.palabras(texto)
    if palabras < sitl.MIN_PALABRAS_GACETA:
        resultado = ResultadoGaceta(
            registro_id, "no_encontrado", palabras, mensaje="Enlace roto o página cambiada: se busca a mano"
        )
        _bitacora("gaceta", registro_id, usuario_id, asdict(resultado))
        return resultado
    reg = registros.get(pieza.actor)
    etiqueta = sitl.autoria_gaceta(texto, reg.apellido_gaceta, reg.nombre_gaceta) if reg else None
    autoria = sitl.AUTORIA_CONTRATO[etiqueta] if etiqueta else None
    contenido = texto.encode()
    original = red.guardar_original(f"{registro_id}.txt", contenido)
    version = red.registrar_corrida(
        FUENTE,
        CONJUNTO,
        f"{registro_id}.txt",
        contenido,
        obtenido_por=obtenido_por,
        ficha={"registro_id": registro_id, "url": url, "palabras": palabras, "autoria": autoria},
    )
    if autoria and pieza.autoria != "adhesion":
        repo.fijar_autoria(registro_id, autoria, version)
    medio = plata.medio_por_clasificar(MEDIO_LEGISLATIVO)
    repo.registrar_documento(
        DocumentoNuevo(
            registro_id,
            "gaceta",
            url,
            medio.id,
            pieza.descripcion,
            _fecha_hora(pieza.fecha),
            "automatico",
            original,
            version,
        )
    )
    plata.guardar_plata([texto_plata_documento(registro_id, pieza.descripcion, texto, config)])
    lotes, _ = armar_lotes()
    resultado = ResultadoGaceta(registro_id, "ok", palabras, autoria, lotes)
    _bitacora("gaceta", registro_id, usuario_id, asdict(resultado))
    return resultado


def _bitacora(paso: str, clave: str | None, usuario_id: int | None, detalle: dict[str, object]) -> None:
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo="oro.trayectoria",
        objeto_id=None,
        usuario_id=usuario_id,
        detalle={"paso": paso, **({"registro_id": clave} if clave else {}), **detalle},
    )
