"""Corrida de prensa (E10, sesión 3; IC-09, RT-01, RT-02, RT-18): buscar, leer, depurar a plata y armar lotes.

Porta `p1_recolectar.py`, `p2_textos.py` y `p3_depurar.py` del prototipo con sus reglas (ya probadas en el
dominio). Diferencias decididas el 9 nov:
- Cada corrida es una versión del conjunto «Recolección de discurso» (F-40) con su manifiesto en bronce.
- `robots.txt` solo deja una nota y se guarda en el documento; lo bloqueado de verdad va a la cola de lectura
  manual, igual que lo que no tiene URL, el texto corto y el error tras agotar los intentos. Nunca se evade.
- La depuración corre sobre todo el universo de prensa (las plantillas por dominio y los boletines se
  calculan entre notas), pero **no toca el texto de plata de lo que ya está en un lote**: si cambiaría, avisa.
- Las personas del público se anonimizan antes de llegar a plata (ADR-033); el original queda en bronce.
- La relevancia se calcula para todos los contendientes activos del catálogo (una sola lectura).
"""

import json
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from veta.entorno.dominio import prensa, programacion, rotacion
from veta.entorno.dominio import texto as reglas_texto
from veta.entorno.dominio.anonimizacion import DiccionarioPublico, ReglasAnonimizacion, anonimizar
from veta.entorno.dominio.depuracion import ESTADOS_CON_TEXTO, Candidato, DocumentoDepurado, depurar
from veta.entorno.dominio.fragmentos import Fragmento, normalizar
from veta.entorno.dominio.lotes import numerar
from veta.entorno.dominio.parametros import ParametrosRecoleccion
from veta.entorno.puertos.captura import RepositorioCaptura
from veta.entorno.puertos.recoleccion import (
    CrudoParaDepurar,
    FuentePrensa,
    MedioConocido,
    RepositorioRecoleccion,
    TextoPlata,
)
from veta.ingesta.aplicacion import red
from veta.plataforma.aplicacion import catalogo_actores, operacion

FUENTE, CONJUNTO = "F-40", "Recolección de discurso"
REINTENTAR = ("pendiente", "error", "sin_url")
ORIGEN_PREFERIDO = "wordpress"
_ORIGENES_TEXTO_PLANO = frozenset({"manual", "archivo", "transcripcion"})


@dataclass(frozen=True)
class ConfiguracionRecoleccion:
    """Semillas versionadas (`catalogos/discurso/`): las arma quien llama (tarea, comando o panel)."""

    parametros: ParametrosRecoleccion
    limpieza: Sequence[re.Pattern[str]]
    columnas: Sequence[str]
    vocabulario_publico: Sequence[str]
    reglas_anonimizacion: ReglasAnonimizacion


@dataclass
class ResultadoCorrida:
    version_id: int | None
    desde: date
    hasta: date
    consultas: int = 0
    encontradas: int = 0
    nuevas: int = 0
    estados: dict[str, int] = field(default_factory=dict)
    a_lectura_manual: int = 0
    lotes: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)
    saturados: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    fuera_de_rotacion: int = 0  # búsquedas de demanda que no tocan esta semana (E11)

    def resumen(self) -> dict[str, object]:
        return {
            "version_id": self.version_id,
            "desde": self.desde.isoformat(),
            "hasta": self.hasta.isoformat(),
            "consultas": self.consultas,
            "encontradas": self.encontradas,
            "nuevas": self.nuevas,
            "estados": self.estados,
            "a_lectura_manual": self.a_lectura_manual,
            "lotes": self.lotes,
            "errores": len(self.errores),
            "saturados": len(self.saturados),
            "avisos": len(self.avisos),
            "fuera_de_rotacion": self.fuera_de_rotacion,
            "valida": self.valida,
        }

    @property
    def valida(self) -> bool:
        """C-34: si cubrió su rango (al menos una consulta y no todas fallidas)."""
        return programacion.corrida_valida(self.consultas, len(self.errores))


# ---------------------------------------------------------------------------------------------- buscar


def _por_dominio(medios: Sequence[MedioConocido]) -> dict[str, MedioConocido]:
    return {m.dominio: m for m in medios if m.dominio}


def _por_nombre(medios: Sequence[MedioConocido]) -> dict[str, MedioConocido]:
    return {normalizar(m.nombre): m for m in medios}


def buscar(
    repo: RepositorioRecoleccion,
    fuente: FuentePrensa,
    desde: date,
    hasta: date,
    p: ParametrosRecoleccion,
    resultado: ResultadoCorrida,
) -> list[tuple[int, prensa.PiezaEncontrada]]:
    """Corre las búsquedas activas (Google News por tramos; WordPress en todo el rango, como el prototipo).
    Las de demanda por municipio y tema rotan: cada semana corre un grupo de municipios (E11)."""
    medios = _por_dominio(repo.medios())
    encontradas: list[tuple[int, prensa.PiezaEncontrada]] = []
    activas = repo.busquedas_activas()
    municipios = [b.cvegeo for b in activas if b.tipo == rotacion.MUNICIPIO_TEMA and b.cvegeo]
    for b in activas:
        if not rotacion.toca(b.tipo, b.cvegeo, municipios, hasta, p.grupos_rotacion_demanda):
            resultado.fuera_de_rotacion += 1
            continue
        if b.mecanismo == "google_news":
            for a, z in prensa.tramos(desde, hasta, p.dias_tramo):
                resultado.consultas += 1
                try:
                    piezas = fuente.buscar_google_news(b.consulta, a, z)
                except (red.ErrorRed, red.AccesoDetenido) as error:
                    resultado.errores.append(f"Google News «{b.consulta}» {a}: {error}")
                    continue
                if len(piezas) >= prensa.TRAMO_SATURADO:
                    resultado.saturados.append(f"«{b.consulta}» {a}..{z}: {len(piezas)} resultados")
                encontradas += [(b.id, x) for x in piezas]
        elif b.mecanismo == "wordpress" and b.sitio:
            resultado.consultas += 1
            medio = medios.get(b.sitio)
            try:
                piezas = fuente.buscar_wordpress(
                    b.sitio, medio.nombre if medio else b.sitio, b.consulta, desde, hasta
                )
            except prensa.PrensaBloqueada as error:
                resultado.errores.append(f"WordPress {b.sitio}: bloqueado ({error})")
                continue
            except (red.ErrorRed, red.AccesoDetenido) as error:
                resultado.errores.append(f"WordPress {b.sitio} «{b.consulta}»: {error}")
                continue
            encontradas += [(b.id, x) for x in piezas]
    resultado.encontradas = len(encontradas)
    return encontradas


def _manifiesto(
    desde: date, hasta: date, encontradas: Sequence[tuple[int, prensa.PiezaEncontrada]], ahora: datetime
) -> bytes:
    """Lo que trajo la corrida (sin textos): búsquedas y piezas. Es el archivo de la versión en bronce."""
    return json.dumps(
        {
            "conjunto": CONJUNTO,
            "desde": desde.isoformat(),
            "hasta": hasta.isoformat(),
            "corrida": ahora.isoformat(),
            "piezas": [
                {
                    "busqueda_id": b,
                    "doc_id": reglas_texto.doc_id_prensa(x.titulo, x.medio),
                    "mecanismo": x.mecanismo,
                    "medio": x.medio,
                    "titulo": x.titulo,
                    "fecha_publicacion": x.fecha_publicacion.isoformat() if x.fecha_publicacion else None,
                    "url": x.url or x.enlace_agregador,
                }
                for b, x in encontradas
            ],
        },
        ensure_ascii=False,
        indent=1,
    ).encode()


def registrar(
    repo: RepositorioRecoleccion,
    encontradas: Sequence[tuple[int, prensa.PiezaEncontrada]],
    version_id: int,
) -> int:
    medios = repo.medios()
    por_dominio, por_nombre = _por_dominio(medios), _por_nombre(medios)
    nuevas = 0
    for busqueda_id, pieza in encontradas:
        doc_id = reglas_texto.doc_id_prensa(pieza.titulo, pieza.medio)
        medio = (reglas_texto.medio_de(pieza.url, por_dominio) if pieza.url else None) or por_nombre.get(
            normalizar(pieza.medio)
        )
        if medio is None and pieza.medio:
            medio = repo.medio_por_clasificar(pieza.medio)
            por_nombre[normalizar(pieza.medio)] = medio
        original = red.guardar_original(f"{doc_id}.html", pieza.html.encode()) if pieza.html else None
        nuevas += repo.registrar_pieza(
            pieza,
            doc_id=doc_id,
            busqueda_id=busqueda_id,
            medio_id=medio.id if medio else None,
            version_id=version_id,
            original=original,
        )
    return nuevas


# ---------------------------------------------------------------------------------------------- leer


def leer_textos(
    repo: RepositorioRecoleccion, fuente: FuentePrensa, config: ConfiguracionRecoleccion
) -> dict[str, int]:
    """Port de `p2_textos.py`: resolver, revisar el medio, descargar, guardar el original y extraer."""
    p = config.parametros
    por_dominio = _por_dominio(repo.medios())
    estados: Counter[str] = Counter()
    for pieza in repo.por_leer(REINTENTAR, p.max_intentos):
        intentos = pieza.intentos + 1

        def guardar(estado: str, nota: str, **datos: Any) -> None:
            estados[estado] += 1
            repo.guardar_lectura(pieza.id, estado=estado, nota=nota, intentos=intentos, **datos)  # noqa: B023

        try:
            if pieza.texto_ruta:
                datos: dict[str, Any] = {}
                url, html = pieza.url, red.leer_original(pieza.texto_ruta)
            else:
                url = pieza.url or (
                    fuente.resolver_google_news(pieza.enlace_agregador) if pieza.enlace_agregador else ""
                )
                if not url:
                    guardar("sin_url", "no se pudo resolver el enlace de Google News")
                    continue
                medio = reglas_texto.medio_de(url, por_dominio)
                medio_id = medio.id if medio else None
                if medio is not None and medio.lectura_automatica is False:
                    guardar(
                        "bloqueado", "medio marcado como bloqueado en el catálogo", url=url, medio_id=medio_id
                    )
                    continue
                descarga = fuente.descargar(url)
                datos = {"url": url, "medio_id": medio_id, "robots": descarga.robots_permitido}
                if prensa.es_bloqueo(descarga.codigo, descarga.cuerpo):
                    guardar("bloqueado", f"HTTP {descarga.codigo} o verificación humana", **datos)
                    continue
                if descarga.codigo != 200:
                    guardar("error", f"HTTP {descarga.codigo}", **datos)
                    continue
                html = descarga.cuerpo
                datos["original"] = red.guardar_original(f"{pieza.doc_id}.html", html)
            limpio = reglas_texto.limpiar(fuente.extraer(html, url), config.limpieza)
            estado = prensa.estado_por_palabras(reglas_texto.contar_palabras(limpio), p.min_palabras_texto)
            nota = "" if estado == "ok" else "pocas palabras: revisar (muro de pago o solo video)"
            guardar(estado, nota, **datos)
        except red.AccesoDetenido as error:
            guardar("bloqueado", str(error)[:200])
        except red.ErrorRed as error:
            guardar("error", str(error)[:200])
    return dict(estados)


# ---------------------------------------------------------------------------------------------- plata


def diccionario_publico(config: ConfiguracionRecoleccion) -> DiccionarioPublico:
    """Nombres que se conservan al anonimizar: los patrones de todos los actores y el vocabulario público."""
    patrones = catalogo_actores.patrones_de_busqueda()
    return DiccionarioPublico.crear(
        (reglas_texto.patron_de_actor(x) for x in patrones.values()), config.vocabulario_publico
    )


def resumen_texto(texto: str, config: ConfiguracionRecoleccion) -> tuple[int, int, int]:
    """(palabras, personas reemplazadas, nombres por revisar) de un texto pegado, ya limpio."""
    limpio = reglas_texto.limpiar(texto, config.limpieza)
    dic = diccionario_publico(config)
    reemplazos = revisar = 0
    for parrafo in (x for x in limpio.splitlines() if x.strip()):
        r = anonimizar(parrafo, dic, config.reglas_anonimizacion)
        reemplazos += r.reemplazos
        revisar += len(r.por_revisar)
    return reglas_texto.contar_palabras(limpio), reemplazos, revisar


def _texto_de(c: CrudoParaDepurar, fuente: FuentePrensa, limpieza: Sequence[re.Pattern[str]]) -> str | None:
    if c.estado_texto not in ESTADOS_CON_TEXTO or not c.texto_ruta:
        return None
    original = red.leer_original(c.texto_ruta)
    if c.origen_texto in _ORIGENES_TEXTO_PLANO:
        crudo = original.decode("utf-8", "replace")
    else:
        crudo = fuente.extraer(original, c.url)
    return reglas_texto.limpiar(crudo, limpieza)


def _a_plata(d: DocumentoDepurado, dic: DiccionarioPublico, reglas: ReglasAnonimizacion) -> TextoPlata:
    fragmentos: list[Fragmento] = []
    marcas: list[dict[str, object]] = []
    reemplazos = 0
    for f in numerar(d.titulo, d.texto):
        r = anonimizar(f.texto, dic, reglas)
        reemplazos += r.reemplazos
        marcas += [{"localizador": f.localizador, "inicio": a, "fin": b} for a, b in r.por_revisar]
        fragmentos.append(Fragmento(f.localizador, r.texto, f.orden, f.dudoso))
    palabras = sum(len(f.texto.split()) for f in fragmentos[1:])
    derivada, contencion = d.derivada_de if d.derivada_de else (None, None)
    return TextoPlata(
        doc_id=d.doc_id,
        palabras=palabras,
        tipo_pieza=d.tipo_pieza,
        relevancia={a: {"nivel": r.nivel, "menciones": r.menciones} for a, r in d.relevancia.items()},
        grupo_boletin=d.grupo_boletin,
        es_representante=d.representante,
        copias=d.copias,
        medios_copia=tuple(d.medios_copia),
        derivada_de=None if derivada is None else reglas_texto.PREFIJO_PRENSA + derivada,
        contencion_derivada=contencion,
        lineas_plantilla=d.lineas_quitadas,
        personas_anonimizadas=reemplazos,
        por_revisar=tuple(marcas),
        fragmentos=tuple(fragmentos),
    )


def pasar_a_plata(
    repo: RepositorioRecoleccion, fuente: FuentePrensa, config: ConfiguracionRecoleccion
) -> list[str]:
    """Depura todo el universo de prensa y escribe plata salvo lo congelado. Devuelve los avisos."""
    p = config.parametros
    crudos = {c.doc_id: c for c in repo.para_depurar()}
    textos: dict[str, str] = {}
    for c in crudos.values():
        t = _texto_de(c, fuente, config.limpieza)
        if t is not None:
            textos[c.doc_id.removeprefix(reglas_texto.PREFIJO_PRENSA)] = t
    candidatos = [
        Candidato(
            id=c.doc_id.removeprefix(reglas_texto.PREFIJO_PRENSA),
            actores=(),
            origen=c.mecanismo,
            medio=c.medio,
            dominio=reglas_texto.dominio_de(c.url),
            medio_propio=c.medio_propio,
            fecha_publicacion=c.fecha_publicacion,
            titulo=c.titulo,
            url=c.url,
            estado_texto=c.estado_texto,
            palabras=None,
        )
        for c in crudos.values()
    ]
    medios = _por_dominio(repo.medios())
    actores = catalogo_actores.catalogo()
    patrones = catalogo_actores.patrones_de_busqueda()
    contendientes = {
        a.clave: reglas_texto.patron_de_actor(patrones.get(a.clave, ()))
        for a in actores.values()
        if a.activo and a.tipo == "contendiente"
    }
    docs = depurar(
        candidatos,
        textos,
        patrones=contendientes,
        columnas=config.columnas,
        nombre_de_medio=lambda url: m.nombre if (m := reglas_texto.medio_de(url, medios)) else None,
        origen_preferido=ORIGEN_PREFERIDO,
        parametros=p,
    )
    dic = diccionario_publico(config)
    avisos: list[str] = []
    salida: list[TextoPlata] = []
    for d in docs:
        crudo = crudos.get(d.doc_id)
        if crudo is None:
            continue
        nuevo = _a_plata(d, dic, config.reglas_anonimizacion)
        if crudo.congelado:
            if tuple(f.texto for f in nuevo.fragmentos) != crudo.fragmentos_congelados:
                aviso = f"{d.doc_id}: su texto cambió después de entrar a un lote; se conserva el que se leyó"
                if crudo.palabras_congeladas < p.min_palabras_texto <= nuevo.palabras:
                    aviso += " (se leyó con texto corto: conviene una relectura)"
                avisos.append(aviso)
            continue
        salida.append(nuevo)
    repo.guardar_plata(salida)
    return avisos


# ---------------------------------------------------------------------------------------------- corrida


def correr(
    desde: date,
    hasta: date,
    *,
    repo: RepositorioRecoleccion,
    fuente: FuentePrensa,
    config: ConfiguracionRecoleccion,
    armar_lotes: Callable[[], tuple[list[str], list[str]]],
    obtenido_por: str,
    usuario_id: int | None = None,
    ahora: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> ResultadoCorrida:
    """Una corrida completa. Idempotente: lo ya encontrado no se duplica (clave `doc_id`) y lo leído no se
    vuelve a bajar. Nada se detiene por una pieza (RT-18): cada falla queda anotada."""
    if desde >= hasta:
        raise ValueError("«desde» debe ser anterior a «hasta» (hasta no se incluye)")
    resultado = ResultadoCorrida(None, desde, hasta)
    encontradas = buscar(repo, fuente, desde, hasta, config.parametros, resultado)
    momento = ahora()
    resultado.version_id = red.registrar_corrida(
        FUENTE,
        CONJUNTO,
        f"recoleccion-{momento:%Y%m%dT%H%M%S}.json",
        _manifiesto(desde, hasta, encontradas, momento),
        obtenido_por=obtenido_por,
        ficha={
            "desde": desde.isoformat(),
            "hasta": hasta.isoformat(),
            "piezas": len(encontradas),
            "consultas": resultado.consultas,
            "errores": len(resultado.errores),
        },
    )
    resultado.nuevas = registrar(repo, encontradas, resultado.version_id)
    resultado.estados = leer_textos(repo, fuente, config)
    resultado.a_lectura_manual = repo.encolar_lectura_manual(config.parametros.max_intentos)
    resultado.avisos = pasar_a_plata(repo, fuente, config)
    resultado.lotes, avisos_lotes = armar_lotes()
    resultado.avisos += avisos_lotes
    operacion.registrar_en_bitacora(
        "alta",
        objeto_tipo="bronce.version",
        objeto_id=resultado.version_id,
        usuario_id=usuario_id,
        detalle={"paso": "recoleccion_prensa", **resultado.resumen()},
    )
    return resultado


def armar_lotes_con(
    repo_captura: RepositorioCaptura, parametros: ParametrosRecoleccion, hoy: date, usuario_id: int | None
) -> Callable[[], tuple[list[str], list[str]]]:
    from veta.entorno.aplicacion.captura import armar_lotes

    return lambda: armar_lotes(repo_captura, parametros, hoy=hoy, usuario_id=usuario_id)


def contencion_decimal(valor: float | None) -> Decimal | None:
    return None if valor is None else Decimal(str(round(valor, 2)))
