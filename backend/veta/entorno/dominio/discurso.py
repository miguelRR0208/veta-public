"""Reglas del contrato de datos 1.1 aplicadas a las tablas del discurso (RT-18, IC-16). Puro, sin Django.

Entrada: el contenido del paquete (tablas como filas de texto y el texto de cada documento) y el catálogo de
actores ya sembrado. Salida: las filas válidas, normalizadas y con sus relaciones, y la lista de problemas.

Cada regla tiene su acción (D-05):
- `detener`: el registro no entra y va a la cuarentena con su motivo. Lo que depende de él se detiene
también.
- `avisar`: entra, y queda constancia (valores fuera de catálogo que pasan como «por clasificar», claves de
  municipio mal escritas, menciones que no se guardan).

Decisiones del 3 nov 2026: los actores se editan en la aplicación, así que solo cuentan los del
catálogo; una persona fuera del catálogo nunca se guarda como actor ni por su nombre (R4, R5); los
hechos de un actor retirado siguen valiendo. La cita directa se compara con su fragmento exacto, al
menos al 90 %.
"""

import re
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from .fragmentos import Fragmento, TextoInvalido, cobertura_de_cita, fragmentar, normalizar
from .ubicacion_cifras import NO_APARECE, ubicar

TEMA_POR_CLASIFICAR = "por_clasificar"
UMBRAL_CITA = 0.9

# Contrato 1.3 (3 dic 2026): `redes` con formato `publicacion` (publicaciones públicas de grupos, sin
# liga: R5).
TIPOS_DOCUMENTO = frozenset({"prensa", "video", "legislativo", "encuesta", "redes", "otro"})
FORMATOS_DOCUMENTO = frozenset(
    {"nota", "columna", "entrevista", "podcast", "contenido_propio", "registro_oficial", "publicacion"}
)
ESTADOS_VERIFICACION = frozenset({"verificado", "por_verificar_audio", "por_verificar_fuente", "contradicho"})
TIPOS_AFIRMACION = frozenset(
    {
        "vision",
        "diagnostico",
        "propuesta",
        "compromiso",
        "ataque",
        "defensa",
        "alianza",
        "dato_citado",
        "otro",
    }
)
CONCRECIONES = frozenset({"idea_general", "propuesta", "compromiso_cifra_fecha"})
FORMAS = frozenset({"cita_directa", "parafrasis"})
CONFIANZAS_HABLANTE = frozenset({"alta", "media", "baja", "na"})
ESTADOS_CIFRA = frozenset(
    {"por_verificar", "coincide", "difiere", "sin_fuente_oficial", "inconsistente_consigo_mismo"}
)
TIPOS_TRAYECTORIA = frozenset({"iniciativa", "punto_acuerdo", "votacion", "cargo", "comision", "candidatura"})
# Contrato 1.4 (9 dic 2026): qué tan precisa es la fecha de un registro. Una fecha de solo año va como
# AAAA-01-01 con precisión «anio», para mostrarla como «2019» y no como «1 ene 2019». Vacío = día.
PRECISIONES_FECHA = frozenset({"dia", "mes", "anio"})
_PRECISION_SINONIMOS = {"": "dia", "día": "dia", "año": "anio", "ano": "anio"}
AUTORIAS = frozenset({"propia", "suscriptor", "adhesion"})
TIPOS_BLANCO = frozenset({"actor", "partido", "gobierno", "legislativo", "otro"})
METODOS_ENCUESTA = frozenset({"vivienda", "telefonica", "app", "en_linea"})
METRICAS_ENCUESTA = frozenset(
    {
        "intencion_bruta",
        "intencion_efectiva",
        "intencion_interna",
        "preferencia_partido",
        "rechazo_partido",
        "conocimiento",
        "opinion_buena",
        "opinion_mala",
        "saldo_publicado",
        "aprobacion",
        "desaprobacion",
        "principal_problema",
        "preferencia_alternancia",
        "preferencia_genero_gobernante",
        "disposicion_voto_si",
        "disposicion_voto_no",
        "conformidad_si",
        "conformidad_no",
    }
)
REGISTRADA_ANTE = {
    "si": "ieez",
    "no": "no",
    "por_verificar": "por_verificar",
}  # el contrato dice registrada_ieez
SENTIDOS_VOTO = {
    "a favor": "a_favor",
    "en contra": "en_contra",
    "abstencion": "abstencion",
    "ausente": "ausente",
}

MIEMBRO = {
    "documentos": "tablas/documentos.csv",
    "afirmaciones": "tablas/afirmaciones.csv",
    "propuestas": "tablas/propuestas.csv",
    "cifras_citadas": "tablas/cifras_citadas.csv",
    "trayectoria": "tablas/trayectoria.csv",
    "encuestas": "tablas/encuestas.csv",
    "encuestas_resultados": "tablas/encuestas_resultados.csv",
    "demanda": "tablas/demanda.csv",  # contrato 1.2, opcional
    "percepcion": "tablas/percepcion.csv",  # contrato 1.3, opcional
}
TABLAS_OPCIONALES = frozenset({"demanda", "percepcion"})

# Contrato 1.2: catálogos de la demanda (los mismos de la captura manual, D-29 y D-30).
TIPOS_SENAL = frozenset({"queja", "peticion", "problema_reportado"})
FORMULA_SENAL = frozenset({"ciudadania", "organizacion", "autoridad", "medio", "no_se_sabe"})
NOTA_CITA_DUDOSA = "cita por verificar"

# Contrato 1.3: percepción (lo que se dice de un actor o de un gobierno). Valores del prototipo (3 dic 2026).
TONOS_PERCEPCION = frozenset({"favorable", "desfavorable", "mixto"})
QUIEN_PERCEPCION = frozenset(
    {"ciudadania", "organizacion", "politico", "columnista", "medio", "partido_propio"}
)

# Reglas de D-04 que usa el discurso
CLAVE_INEXISTENTE = "clave_inexistente"
DUPLICADO = "territorio_faltante_o_duplicado"
FUERA_DE_CATALOGO = "valor_fuera_catalogo"
LOCALIZADOR_INEXISTENTE = "localizador_inexistente"
CITA_NO_COINCIDE = "cita_no_coincide"
VALOR_ILEGIBLE = "valor_ilegible"
VALOR_IMPOSIBLE = "valor_imposible"
# 8 dic 2026: la cifra no está escrita en ningún párrafo de su documento (entra con aviso).
CIFRA_NO_APARECE = "cifra_no_aparece"

_ID_POR_TABLA = {
    "documentos": "doc_id",
    "afirmaciones": "afirmacion_id",
    "propuestas": "propuesta_id",
    "cifras_citadas": "cifra_id",
    "trayectoria": "registro_id",
    "encuestas": "encuesta_id",
    "encuestas_resultados": "resultado_id",
    "demanda": "senal_id",
    "percepcion": "percepcion_id",
}
_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUMERO = re.compile(r"-?\d+(?:\.\d+)?")
_RANGO = re.compile(r"(-?\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)")
_MUNICIPIO = re.compile(r"\d{5}")
_AFIRMACIONES_EN_NOTAS = re.compile(r"afirmaciones: ([^;]+)")


@dataclass(frozen=True)
class ActorConocido:
    tipo: str
    activo: bool
    nombre: str


@dataclass(frozen=True)
class Contenido:
    """Lo que trae el paquete: tablas como filas de texto y el texto de cada documento (por `doc_id`)."""

    tablas: Mapping[str, list[dict[str, str]]]
    textos: Mapping[str, str]


@dataclass(frozen=True)
class Problema:
    miembro: str
    fila: int | None
    regla: str
    detalle: str
    accion: str = "detener"
    alcance: str = "registro"
    columna: str | None = None
    valor: str | None = None
    registro: Mapping[str, str] | None = None


@dataclass
class ResultadoDiscurso:
    temas: list[dict[str, Any]] = field(default_factory=list)
    blancos: list[dict[str, Any]] = field(default_factory=list)
    medios: list[dict[str, Any]] = field(default_factory=list)
    documentos: list[dict[str, Any]] = field(default_factory=list)
    afirmaciones: list[dict[str, Any]] = field(default_factory=list)
    propuestas: list[dict[str, Any]] = field(default_factory=list)
    cifras: list[dict[str, Any]] = field(default_factory=list)
    trayectoria: list[dict[str, Any]] = field(default_factory=list)
    encuestas: list[dict[str, Any]] = field(default_factory=list)
    resultados: list[dict[str, Any]] = field(default_factory=list)
    demanda: list[dict[str, Any]] = field(default_factory=list)
    percepcion: list[dict[str, Any]] = field(default_factory=list)
    fragmentos: dict[str, list[Fragmento]] = field(default_factory=dict)
    # Ids de cada tabla que trae el paquete, estén o no detenidos: lo detenido conserva su versión anterior.
    ids_en_paquete: dict[str, set[str]] = field(default_factory=dict)
    problemas: list[Problema] = field(default_factory=list)
    filas_leidas: int = 0
    filas_cargadas: int = 0


def _lista(valor: str | None) -> list[str]:
    return [x.strip() for x in (valor or "").split(";") if x.strip()]


def _clave_de_medio(nombre: str) -> str:
    return normalizar(nombre).replace(" ", "_")


def _fecha(valor: str) -> date | None:
    if not _FECHA.fullmatch(valor.strip()):
        return None
    try:
        return date.fromisoformat(valor.strip())
    except ValueError:
        return None


def _numero(valor: str) -> Decimal | None:
    texto = valor.strip()
    if not _NUMERO.fullmatch(texto):
        return None
    try:
        return Decimal(texto)
    except InvalidOperation:  # pragma: no cover - el patrón ya lo impide
        return None


class _Fila:
    """Acumula los problemas de una fila; si alguno detiene, la fila no entra."""

    def __init__(self, miembro: str, numero: int, registro: Mapping[str, str]) -> None:
        self.miembro, self.numero, self.registro = miembro, numero, registro
        self.problemas: list[Problema] = []

    def detener(self, regla: str, detalle: str, columna: str | None = None) -> None:
        valor = self.registro.get(columna) if columna else None
        self.problemas.append(
            Problema(
                self.miembro,
                self.numero,
                regla,
                detalle,
                "detener",
                "registro",
                columna,
                valor,
                self.registro,
            )
        )

    def avisar(self, regla: str, detalle: str, columna: str | None = None) -> None:
        valor = self.registro.get(columna) if columna else None
        self.problemas.append(
            Problema(
                self.miembro, self.numero, regla, detalle, "avisar", "registro", columna, valor, self.registro
            )
        )

    @property
    def detenida(self) -> bool:
        return any(p.accion == "detener" for p in self.problemas)


def validar(
    contenido: Contenido, actores: Mapping[str, ActorConocido], *, entidades: Collection[str]
) -> ResultadoDiscurso:
    r = ResultadoDiscurso()
    t = contenido.tablas
    for tabla, columna in _ID_POR_TABLA.items():
        if tabla in TABLAS_OPCIONALES and tabla not in t:
            continue  # tabla opcional ausente: la importación no toca lo que cubre (paquete 1.1 o 1.2)
        r.ids_en_paquete[tabla] = {
            f.get(columna, "").strip() for f in t.get(tabla, []) if f.get(columna, "").strip()
        }

    _temas(t, r)
    _blancos(t, actores, r)
    documentos = _documentos(t, actores, r)
    _medios(t, documentos, r)
    _fragmentos(documentos, contenido.textos, r)
    afirmaciones = _afirmaciones(t, actores, documentos, entidades, r)
    _propuestas(t, actores, afirmaciones, entidades, r)
    _cifras(t, afirmaciones, contenido.textos, r)
    _trayectoria(t, actores, afirmaciones, r)
    encuestas = _encuestas(t, documentos, r)
    _resultados(t, actores, encuestas, r)
    _demanda(t, documentos, entidades, r)
    _percepcion(t, actores, documentos, entidades, r)

    r.filas_leidas = sum(len(t.get(n, [])) for n in MIEMBRO)
    r.filas_cargadas = (
        len(r.documentos)
        + len(r.afirmaciones)
        + len(r.propuestas)
        + len(r.cifras)
        + len(r.trayectoria)
        + len(r.encuestas)
        + len(r.resultados)
        + len(r.demanda)
        + len(r.percepcion)
    )
    return r


# --- demanda (contrato 1.2)


def _demanda(
    t: Mapping[str, list[dict[str, str]]],
    documentos: Mapping[str, dict[str, Any]],
    entidades: Collection[str],
    r: ResultadoDiscurso,
) -> None:
    """Señales de queja, petición o problema por municipio. Sin nombres de personas (R4, R5): la tabla solo
    dice qué, dónde y quién por categoría. El tema es el puente con los ámbitos; lo nuevo va en `asunto`."""
    miembro = MIEMBRO["demanda"]
    temas = {x["clave"] for x in r.temas}
    vistos: set[str] = set()
    for n, f in enumerate(t.get("demanda", []), 2):
        fila = _Fila(miembro, n, f)
        senal_id = f.get("senal_id", "").strip()
        if not senal_id:
            fila.detener(VALOR_ILEGIBLE, "La señal no trae senal_id", "senal_id")
        elif senal_id in vistos:
            fila.detener(DUPLICADO, f"senal_id repetido: {senal_id}", "senal_id")
        vistos.add(senal_id)

        doc_id = f.get("doc_id", "").strip()
        if doc_id not in documentos:
            fila.detener(CLAVE_INEXISTENTE, f"El documento «{doc_id}» no existe o fue detenido", "doc_id")
        municipio = f.get("municipio", "").strip()
        if not _MUNICIPIO.fullmatch(municipio) or municipio[:2] not in entidades:
            fila.detener(
                CLAVE_INEXISTENTE, f"El municipio «{municipio}» no es una clave del estado", "municipio"
            )
        for campo, permitidos in (("tipo", TIPOS_SENAL), ("formulada_por", FORMULA_SENAL)):
            if f.get(campo, "").strip() not in permitidos:
                fila.detener(FUERA_DE_CATALOGO, f"{campo} «{f.get(campo, '')}» fuera de catálogo", campo)
        tema = f.get("tema", "").strip()
        if tema not in temas:
            fila.avisar(
                FUERA_DE_CATALOGO,
                f"El tema «{tema}» no está en el catálogo: pasa como «por clasificar»",
                "tema",
            )
            tema = TEMA_POR_CLASIFICAR
        asunto = " ".join(f.get("asunto", "").split())
        if not asunto:
            fila.detener(VALOR_ILEGIBLE, "La señal no trae asunto", "asunto")

        localizador = f.get("localizador", "").strip()
        cita, coincide, notas = _cita(f, fila, documentos, r)

        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        _asegurar_por_clasificar(tema, r)
        r.demanda.append(
            {
                "senal_id": senal_id,
                "doc_id": doc_id,
                "localizador": localizador,
                "municipio": municipio,
                "tema": tema,
                "asunto": asunto,
                "tipo": f["tipo"].strip(),
                "formulada_por": f["formulada_por"].strip(),
                "cita": cita,
                "cita_coincide": coincide,
                "notas": notas,
                "lote_id": senal_id.rsplit("-d", 1)[0] if "-d" in senal_id else None,
            }
        )


def _asegurar_por_clasificar(tema: str, r: ResultadoDiscurso) -> None:
    if tema == TEMA_POR_CLASIFICAR and not any(x["clave"] == tema for x in r.temas):
        r.temas.append(
            {
                "clave": tema,
                "descripcion": "Tema fuera del catálogo: clasifícalo en el panel",
                "ambito": None,
            }
        )


def _cita(
    f: Mapping[str, str], fila: _Fila, documentos: Mapping[str, dict[str, Any]], r: ResultadoDiscurso
) -> tuple[str, bool, str]:
    """El párrafo debe existir (si no, detiene). La cita (`fragmento`) se compara con él al 90 %: si no
    coincide entra igual, con aviso y la nota «cita por verificar» (contrato 1.2). Devuelve la cita, si
    coincide y las notas."""
    doc_id = f.get("doc_id", "").strip()
    localizador = f.get("localizador", "").strip()
    notas = f.get("notas", "").strip()
    cita = " ".join(f.get("fragmento", "").split())
    if doc_id not in documentos:
        return cita, False, notas
    fragmento = next((x for x in r.fragmentos.get(doc_id, []) if x.localizador == localizador), None)
    if fragmento is None:
        fila.detener(
            LOCALIZADOR_INEXISTENTE,
            f"El localizador «{localizador}» no existe en el documento {doc_id}",
            "localizador",
        )
        return cita, False, notas
    if cita and cobertura_de_cita(cita, fragmento.texto) >= UMBRAL_CITA:
        return cita, True, notas
    fila.avisar(
        CITA_NO_COINCIDE,
        f"El fragmento no coincide al menos {UMBRAL_CITA:.0%} con {localizador}: "
        "entra como cita por verificar",
        "fragmento",
    )
    return cita, False, f"{notas}; {NOTA_CITA_DUDOSA}" if notas else NOTA_CITA_DUDOSA


# --- percepción (contrato 1.3)


def _percepcion(
    t: Mapping[str, list[dict[str, str]]],
    actores: Mapping[str, ActorConocido],
    documentos: Mapping[str, dict[str, Any]],
    entidades: Collection[str],
    r: ResultadoDiscurso,
) -> None:
    """Lo que se dice de un actor, un partido o un gobierno, con su tono y quién lo dice por categoría. Sin
    personas del público (R5): `sobre` solo puede ser un actor del catálogo o un blanco del catálogo; una
    clave fuera de ellos podría ser el nombre de alguien y se detiene (R4). El municipio puede faltar: lo
    estatal entra sin municipio (a diferencia de la demanda, que es por municipio)."""
    miembro = MIEMBRO["percepcion"]
    temas = {x["clave"] for x in r.temas}
    sobre_validos = set(actores) | {b["clave"] for b in r.blancos}
    vistos: set[str] = set()
    for n, f in enumerate(t.get("percepcion", []), 2):
        fila = _Fila(miembro, n, f)
        percepcion_id = f.get("percepcion_id", "").strip()
        if not percepcion_id:
            fila.detener(VALOR_ILEGIBLE, "La percepción no trae percepcion_id", "percepcion_id")
        elif percepcion_id in vistos:
            fila.detener(DUPLICADO, f"percepcion_id repetido: {percepcion_id}", "percepcion_id")
        vistos.add(percepcion_id)

        doc_id = f.get("doc_id", "").strip()
        if doc_id not in documentos:
            fila.detener(CLAVE_INEXISTENTE, f"El documento «{doc_id}» no existe o fue detenido", "doc_id")
        municipio = f.get("municipio", "").strip()
        if municipio and (not _MUNICIPIO.fullmatch(municipio) or municipio[:2] not in entidades):
            fila.detener(
                CLAVE_INEXISTENTE,
                f"El municipio «{municipio}» no es una clave del estado (vacío = estatal)",
                "municipio",
            )
        sobre = f.get("sobre", "").strip()
        if sobre not in sobre_validos:
            fila.detener(
                CLAVE_INEXISTENTE, f"«{sobre}» no está en el catálogo de actores ni en el de blancos", "sobre"
            )
        for campo, permitidos in (("tono", TONOS_PERCEPCION), ("quien", QUIEN_PERCEPCION)):
            if f.get(campo, "").strip() not in permitidos:
                fila.detener(FUERA_DE_CATALOGO, f"{campo} «{f.get(campo, '')}» fuera de catálogo", campo)
        tema = f.get("tema", "").strip()
        if tema not in temas:
            fila.avisar(
                FUERA_DE_CATALOGO,
                f"El tema «{tema}» no está en el catálogo: pasa como «por clasificar»",
                "tema",
            )
            tema = TEMA_POR_CLASIFICAR
        asunto = " ".join(f.get("asunto", "").split())
        if not asunto:
            fila.detener(VALOR_ILEGIBLE, "La percepción no trae asunto", "asunto")
        cita, coincide, notas = _cita(f, fila, documentos, r)

        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        _asegurar_por_clasificar(tema, r)
        lote = f.get("lote_id", "").strip() or (
            percepcion_id.rsplit("-p", 1)[0] if "-p" in percepcion_id else None
        )
        r.percepcion.append(
            {
                "percepcion_id": percepcion_id,
                "doc_id": doc_id,
                "localizador": f.get("localizador", "").strip(),
                "municipio": municipio or None,
                "sobre": sobre,
                "tono": f["tono"].strip(),
                "quien": f["quien"].strip(),
                "tema": tema,
                "asunto": asunto,
                "cita": cita,
                "cita_coincide": coincide,
                "notas": notas,
                "lote_id": lote,
            }
        )


# --- catálogos


def _temas(t: Mapping[str, list[dict[str, str]]], r: ResultadoDiscurso) -> None:
    ambitos = {f["tema"]: f for f in t.get("temas_ambitos", [])}
    for f in t.get("temas", []):
        clave = f.get("tema", "").strip()
        if not clave:
            continue
        ambito = ambitos.get(clave, {})
        nombre = ambito.get("ambito", "").strip()
        sin_numero = not ambito.get("ambito_num", "").strip()
        sin_ambito = not nombre or sin_numero or nombre.startswith("Sin ámbito")
        r.temas.append(
            {
                "clave": clave,
                "descripcion": f.get("descripcion", "").strip(),
                "ambito": None if sin_ambito else nombre,
            }
        )


def _blancos(
    t: Mapping[str, list[dict[str, str]]], actores: Mapping[str, ActorConocido], r: ResultadoDiscurso
) -> None:
    for f in t.get("blancos", []):
        clave = f.get("blanco", "").strip()
        if not clave:
            continue
        tipo = f.get("tipo", "").strip()
        r.blancos.append(
            {
                "clave": clave,
                "tipo": tipo if tipo in TIPOS_BLANCO else "otro",
                "descripcion": f.get("descripcion", "").strip(),
                "actor": clave if clave in actores else None,
            }
        )


# --- documentos y medios


def _documentos(
    t: Mapping[str, list[dict[str, str]]], actores: Mapping[str, ActorConocido], r: ResultadoDiscurso
) -> dict[str, dict[str, Any]]:
    miembro, vistos, validos = MIEMBRO["documentos"], set(), {}
    for n, f in enumerate(t.get("documentos", []), 2):
        fila = _Fila(miembro, n, f)
        doc_id = f.get("doc_id", "").strip()
        if not doc_id:
            fila.detener(VALOR_ILEGIBLE, "El documento no trae doc_id", "doc_id")
        elif doc_id in vistos:
            fila.detener(DUPLICADO, f"doc_id repetido: {doc_id}", "doc_id")
        vistos.add(doc_id)
        if f.get("tipo", "") not in TIPOS_DOCUMENTO:
            fila.detener(FUERA_DE_CATALOGO, f"tipo «{f.get('tipo', '')}» fuera de catálogo", "tipo")
        if f.get("formato", "") not in FORMATOS_DOCUMENTO:
            fila.detener(FUERA_DE_CATALOGO, f"formato «{f.get('formato', '')}» fuera de catálogo", "formato")
        fecha = _fecha(f.get("fecha", ""))
        if fecha is None:
            fila.detener(VALOR_ILEGIBLE, "La fecha debe ser AAAA-MM-DD", "fecha")
        if not f.get("titulo", "").strip():
            fila.detener(VALOR_ILEGIBLE, "El documento no trae título", "titulo")
        if not f.get("medio", "").strip():
            fila.detener(VALOR_ILEGIBLE, "El documento no trae medio", "medio")
        principal = f.get("actor_principal", "").strip()
        if principal and principal not in actores:
            fila.avisar(
                FUERA_DE_CATALOGO,
                f"actor_principal «{principal}» no está en el catálogo de actores",
                "actor_principal",
            )
            principal = ""
        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        validos[doc_id] = {
            "doc_id": doc_id,
            "tipo": f["tipo"],
            "medio": _clave_de_medio(f["medio"]),
            "_medio_nombre": f["medio"].strip(),
            "_medio_propio": f.get("medio_propio", "").strip() == "si",
            "formato": f["formato"],
            "fecha": fecha,
            "titulo": f["titulo"].strip(),
            "url": f.get("url", "").strip(),
            "actor_principal": principal or None,
            "notas": f.get("notas", "").strip(),
        }
    r.documentos = list(validos.values())
    return validos


_METODOS_DEL_PROTOTIPO = {
    "wp_api": ("wp_api", True),
    "web": ("web", True),
    "bloqueado": ("google_news", False),
}


def _medios(
    t: Mapping[str, list[dict[str, str]]], documentos: Mapping[str, dict[str, Any]], r: ResultadoDiscurso
) -> None:
    catalogo = {normalizar(f.get("medio", "")): f for f in t.get("medios", [])}
    aspirantes = [f["actor"] for f in t.get("actores", []) if f.get("rol") == "aspirante" and f.get("actor")]
    por_medio: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in documentos.values():
        por_medio[d["medio"]].append(d)
    for clave, docs in por_medio.items():
        nombre = docs[0]["_medio_nombre"]
        propios = {d["_medio_propio"] for d in docs}
        es_propio = True in propios
        if len(propios) > 1:
            r.problemas.append(
                Problema(
                    "tablas/documentos.csv",
                    None,
                    FUERA_DE_CATALOGO,
                    f"El medio «{nombre}» aparece como propio y como no propio; se marca propio (R8)",
                    "avisar",
                    "archivo",
                )
            )
        propio_de = None
        if es_propio:
            if len(aspirantes) == 1:
                propio_de = aspirantes[0]
            else:
                r.problemas.append(
                    Problema(
                        "catalogos/actores.csv",
                        None,
                        FUERA_DE_CATALOGO,
                        f"El medio «{nombre}» es propio, pero el catálogo no tiene un único aspirante: "
                        "queda sin dueño",
                        "avisar",
                        "archivo",
                    )
                )
        extra = catalogo.get(normalizar(nombre), {})
        metodo, lectura = _METODOS_DEL_PROTOTIPO.get(extra.get("metodo", ""), (None, None))
        r.medios.append(
            {
                "clave": clave,
                "nombre": nombre,
                "dominio": extra.get("dominio", "").strip() or None,
                "metodo": metodo,
                "lectura_automatica": lectura,
                "es_propio": es_propio,
                "propio_de": propio_de,
            }
        )
    for d in documentos.values():
        d.pop("_medio_nombre", None)
        d.pop("_medio_propio", None)


def _fragmentos(
    documentos: Mapping[str, dict[str, Any]], textos: Mapping[str, str], r: ResultadoDiscurso
) -> None:
    for doc_id, d in documentos.items():
        texto = textos.get(doc_id)
        if texto is None:
            r.fragmentos[doc_id] = [Fragmento("titular", d["titulo"], 1, False)]
            continue
        try:
            r.fragmentos[doc_id] = fragmentar(texto)
        except TextoInvalido as error:
            r.problemas.append(
                Problema(
                    f"textos/{doc_id}.txt", 1, LOCALIZADOR_INEXISTENTE, str(error), "detener", "registro"
                )
            )
            r.fragmentos[doc_id] = [Fragmento("titular", d["titulo"], 1, False)]


# --- afirmaciones


def _municipios(clave_texto: str, fila: _Fila, entidades: Collection[str]) -> list[str]:
    claves: list[str] = []
    for k in _lista(clave_texto):
        if not _MUNICIPIO.fullmatch(k) or not 1 <= int(k[:2]) <= 32:
            fila.avisar(
                CLAVE_INEXISTENTE, f"La clave de municipio «{k}» no es válida; se ignora", "municipios_clave"
            )
            continue
        if k[:2] not in entidades:
            fila.avisar(
                CLAVE_INEXISTENTE,
                f"El municipio «{k}» está fuera del universo del estado",
                "municipios_clave",
            )
        claves.append(k)
    return claves


def _afirmaciones(
    t: Mapping[str, list[dict[str, str]]],
    actores: Mapping[str, ActorConocido],
    documentos: Mapping[str, dict[str, Any]],
    entidades: Collection[str],
    r: ResultadoDiscurso,
) -> dict[str, dict[str, Any]]:
    miembro = MIEMBRO["afirmaciones"]
    temas = {x["clave"] for x in r.temas}
    blancos = {b["clave"] for b in r.blancos}
    indice_actores = {normalizar(c): c for c in actores} | {
        normalizar(a.nombre): c for c, a in actores.items()
    }
    por_clasificar = False
    sin_guardar: set[str] = set()
    vistos, validas = set(), {}
    for n, f in enumerate(t.get("afirmaciones", []), 2):
        fila = _Fila(miembro, n, f)
        afirmacion_id = f.get("afirmacion_id", "").strip()
        if not afirmacion_id:
            fila.detener(VALOR_ILEGIBLE, "La afirmación no trae afirmacion_id", "afirmacion_id")
        elif afirmacion_id in vistos:
            fila.detener(DUPLICADO, f"afirmacion_id repetido: {afirmacion_id}", "afirmacion_id")
        vistos.add(afirmacion_id)

        doc_id = f.get("doc_id", "").strip()
        if doc_id not in documentos:
            fila.detener(CLAVE_INEXISTENTE, f"El documento «{doc_id}» no existe o fue detenido", "doc_id")
        if f.get("actor", "") not in actores:
            fila.detener(
                CLAVE_INEXISTENTE,
                f"El actor «{f.get('actor', '')}» no está en el catálogo de actores",
                "actor",
            )
        for campo, permitidos in (
            ("forma", FORMAS),
            ("tipo", TIPOS_AFIRMACION),
            ("concrecion", CONCRECIONES),
            ("hablante_confianza", CONFIANZAS_HABLANTE),
            ("revisado", ESTADOS_VERIFICACION),
        ):
            if f.get(campo, "") not in permitidos:
                fila.detener(FUERA_DE_CATALOGO, f"{campo} «{f.get(campo, '')}» fuera de catálogo", campo)
        texto = f.get("afirmacion", "").strip()
        if not texto:
            fila.detener(VALOR_ILEGIBLE, "La afirmación no trae texto", "afirmacion")

        tema = f.get("tema", "").strip()
        if tema not in temas:
            fila.avisar(
                FUERA_DE_CATALOGO,
                f"El tema «{tema}» no está en el catálogo: pasa como «por clasificar»",
                "tema",
            )
            tema = TEMA_POR_CLASIFICAR

        localizador = f.get("localizador", "").strip()
        fragmento = None
        cita_dudosa = False
        if doc_id in documentos:
            fragmento = next((x for x in r.fragmentos.get(doc_id, []) if x.localizador == localizador), None)
            if fragmento is None:
                fila.detener(
                    LOCALIZADOR_INEXISTENTE,
                    f"El localizador «{localizador}» no existe en el documento {doc_id}",
                    "localizador",
                )
            elif f.get("forma") == "cita_directa" and cobertura_de_cita(texto, fragmento.texto) < UMBRAL_CITA:
                # Contrato 1.2 (decisión del 2 dic): entra con su nota y su párrafo (se conserva la
                # trazabilidad), pero queda por verificar y con aviso en la carga; no cuenta como verificada.
                cita_dudosa = True
                fila.avisar(
                    CITA_NO_COINCIDE,
                    f"La cita directa no coincide al menos {UMBRAL_CITA:.0%} con el fragmento {localizador}: "
                    "entra como por verificar",
                    "afirmacion",
                )

        tipo = f.get("tipo", "")
        blanco_pedidos = _lista(f.get("blanco"))
        guardar_blancos: list[str] = []
        if tipo in ("ataque", "defensa"):
            if not blanco_pedidos:
                fila.detener(FUERA_DE_CATALOGO, f"Un {tipo} necesita su blanco", "blanco")
            for b in blanco_pedidos:
                if b not in blancos:
                    fila.detener(
                        FUERA_DE_CATALOGO, f"El blanco «{b}» no está en el catálogo de blancos", "blanco"
                    )
            guardar_blancos = blanco_pedidos
        elif blanco_pedidos:
            fila.avisar(
                FUERA_DE_CATALOGO, f"Una afirmación de tipo {tipo} no lleva blanco: se ignora", "blanco"
            )

        municipios = _municipios(f.get("municipios_clave", ""), fila, entidades)
        pedidas = _lista(f.get("actores_mencionados"))
        menciones = [indice_actores[normalizar(m)] for m in pedidas if normalizar(m) in indice_actores]
        fuera = {normalizar(m) for m in pedidas if normalizar(m) not in indice_actores}

        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        por_clasificar = por_clasificar or tema == TEMA_POR_CLASIFICAR
        sin_guardar |= fuera
        validas[afirmacion_id] = {
            "afirmacion_id": afirmacion_id,
            "lote_id": f.get("lote_id", "").strip() or None,
            "doc_id": doc_id,
            "actor": f["actor"],
            "localizador": localizador,
            "forma": f["forma"],
            "hablante_confianza": f["hablante_confianza"],
            "texto": texto,
            "tema": tema,
            "subtema": f.get("subtema", "").strip(),
            "tipo": tipo,
            "concrecion": f["concrecion"],
            "datos_citados": f.get("datos_citados", "").strip(),
            "estado_verificacion": "por_verificar_fuente" if cita_dudosa else f["revisado"],
            "notas": f.get("notas", "").strip(),
            "origen_registro": "importado",
            "blancos": guardar_blancos,
            "municipios": municipios,
            "mencionados": list(dict.fromkeys(menciones)),
        }
    if por_clasificar:
        r.temas.append(
            {
                "clave": TEMA_POR_CLASIFICAR,
                "descripcion": "Tema fuera del catálogo: clasifícalo en el panel",
                "ambito": None,
            }
        )
    if sin_guardar:  # solo se cuenta: el nombre de una persona fuera del catálogo no se guarda (R4, R5)
        r.problemas.append(
            Problema(
                miembro,
                None,
                FUERA_DE_CATALOGO,
                f"{len(sin_guardar)} nombres de actores_mencionados no se guardaron "
                "por no estar en el catálogo de actores",
                "avisar",
                "archivo",
            )
        )
    r.afirmaciones = list(validas.values())
    return validas


# --- propuestas, cifras, trayectoria


def _propuestas(
    t: Mapping[str, list[dict[str, str]]],
    actores: Mapping[str, ActorConocido],
    afirmaciones: Mapping[str, dict[str, Any]],
    entidades: Collection[str],
    r: ResultadoDiscurso,
) -> None:
    temas = {x["clave"] for x in r.temas}
    vistos = set()
    for n, f in enumerate(t.get("propuestas", []), 2):
        fila = _Fila(MIEMBRO["propuestas"], n, f)
        propuesta_id = f.get("propuesta_id", "").strip()
        if not propuesta_id:
            fila.detener(VALOR_ILEGIBLE, "La propuesta no trae propuesta_id", "propuesta_id")
        elif propuesta_id in vistos:
            fila.detener(DUPLICADO, f"propuesta_id repetido: {propuesta_id}", "propuesta_id")
        vistos.add(propuesta_id)
        actor = f.get("actor_id", "")
        if actor not in actores:
            fila.detener(
                CLAVE_INEXISTENTE, f"El actor «{actor}» no está en el catálogo de actores", "actor_id"
            )
        if f.get("concrecion", "") not in CONCRECIONES:
            fila.detener(
                FUERA_DE_CATALOGO, f"concrecion «{f.get('concrecion', '')}» fuera de catálogo", "concrecion"
            )
        if not f.get("descripcion_corta", "").strip():
            fila.detener(VALOR_ILEGIBLE, "La propuesta no trae descripción", "descripcion_corta")
        ids = _lista(f.get("afirmaciones"))
        if not ids:
            fila.detener(CLAVE_INEXISTENTE, "La propuesta necesita al menos una afirmación", "afirmaciones")
        for i in ids:
            a = afirmaciones.get(i)
            if a is None:
                fila.detener(
                    CLAVE_INEXISTENTE, f"La afirmación «{i}» no existe o fue detenida", "afirmaciones"
                )
            elif a["actor"] != actor:
                fila.detener(
                    CLAVE_INEXISTENTE,
                    f"La afirmación «{i}» es de {a['actor']}, no de {actor}",
                    "afirmaciones",
                )
        tema = f.get("tema", "").strip()
        if tema not in temas:
            fila.avisar(
                FUERA_DE_CATALOGO,
                f"El tema «{tema}» no está en el catálogo: pasa como «por clasificar»",
                "tema",
            )
            tema = TEMA_POR_CLASIFICAR
        municipios = _municipios(f.get("municipios_clave", ""), fila, entidades)
        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        if tema == TEMA_POR_CLASIFICAR and TEMA_POR_CLASIFICAR not in {x["clave"] for x in r.temas}:
            r.temas.append(
                {
                    "clave": TEMA_POR_CLASIFICAR,
                    "descripcion": "Tema fuera del catálogo: clasifícalo en el panel",
                    "ambito": None,
                }
            )
        r.propuestas.append(
            {
                "propuesta_id": propuesta_id,
                "actor": actor,
                "tema": tema,
                "descripcion_corta": f["descripcion_corta"].strip(),
                "concrecion": f["concrecion"],
                "notas": f.get("notas", "").strip(),
                "afirmaciones": ids,
                "municipios": municipios,
            }
        )


def _cifras(
    t: Mapping[str, list[dict[str, str]]],
    afirmaciones: Mapping[str, dict[str, Any]],
    textos: Mapping[str, str],
    r: ResultadoDiscurso,
) -> None:
    vistos = set()
    for n, f in enumerate(t.get("cifras_citadas", []), 2):
        fila = _Fila(MIEMBRO["cifras_citadas"], n, f)
        cifra_id = f.get("cifra_id", "").strip()
        if not cifra_id:
            fila.detener(VALOR_ILEGIBLE, "La cifra no trae cifra_id", "cifra_id")
        elif cifra_id in vistos:
            fila.detener(DUPLICADO, f"cifra_id repetido: {cifra_id}", "cifra_id")
        vistos.add(cifra_id)
        a = afirmaciones.get(f.get("afirmacion_id", ""))
        if a is None:
            fila.detener(
                CLAVE_INEXISTENTE,
                f"La afirmación «{f.get('afirmacion_id', '')}» no existe o fue detenida",
                "afirmacion_id",
            )
        elif a["actor"] != f.get("actor_id", ""):
            fila.detener(
                CLAVE_INEXISTENTE,
                f"La afirmación es de {a['actor']}, no de {f.get('actor_id', '')}",
                "actor_id",
            )
        valor, maximo = _valor_o_rango(f.get("valor", ""), fila)
        oficial = None
        if f.get("valor_oficial", "").strip():
            oficial = _numero(f["valor_oficial"])
            if oficial is None:
                fila.detener(
                    VALOR_ILEGIBLE, f"valor_oficial «{f['valor_oficial']}» no es un número", "valor_oficial"
                )
        if not f.get("unidad", "").strip():
            fila.detener(VALOR_ILEGIBLE, "La cifra no trae unidad", "unidad")
        if f.get("estado", "") not in ESTADOS_CIFRA:
            fila.detener(FUERA_DE_CATALOGO, f"estado «{f.get('estado', '')}» fuera de catálogo", "estado")
        ubicacion = None
        if a is not None and valor is not None and not fila.detenida:
            # El fragmento que respalda la cifra es el que la contiene (decisión del 8 dic 2026).
            ubicacion = ubicar(
                valor,
                maximo,
                f["unidad"],
                f.get("indicador", ""),
                a["localizador"],
                r.fragmentos.get(a["doc_id"], []),
                con_texto=a["doc_id"] in textos,
            )
            if ubicacion.como == NO_APARECE:
                fila.avisar(
                    CIFRA_NO_APARECE,
                    f"La cifra {f.get('valor', '')} {f['unidad'].strip()} no aparece en ningún párrafo del "
                    "documento citado: entra con aviso",
                    "valor",
                )
        r.problemas.extend(fila.problemas)
        if fila.detenida or ubicacion is None:
            continue
        r.cifras.append(
            {
                "cifra_id": cifra_id,
                "afirmacion_id": f["afirmacion_id"],
                "indicador_texto": f.get("indicador", "").strip(),
                "valor": valor,
                "valor_maximo": maximo,
                "unidad": f["unidad"].strip(),
                "periodo_referido": f.get("periodo_referido", "").strip() or None,
                "fuente_que_cita": f.get("fuente_que_cita", "").strip() or None,
                "fuente_oficial_comparable": f.get("fuente_oficial_comparable", "").strip() or None,
                "valor_oficial": oficial,
                "estado": f["estado"],
                "notas": f.get("notas", "").strip(),
                "localizador": ubicacion.localizador,
                "ubicacion": ubicacion.como,
            }
        )


def _valor_o_rango(texto: str, fila: _Fila) -> tuple[Decimal | None, Decimal | None]:
    valor = _numero(texto)
    if valor is not None:
        return valor, None
    m = _RANGO.fullmatch(texto.strip())
    if m is None:
        fila.detener(VALOR_ILEGIBLE, f"valor «{texto}» no es un número ni un rango", "valor")
        return None, None
    bajo, alto = Decimal(m.group(1)), Decimal(m.group(2))
    if alto < bajo:
        fila.detener(VALOR_IMPOSIBLE, f"El rango «{texto}» va de mayor a menor", "valor")
        return None, None
    return bajo, alto


def _trayectoria(
    t: Mapping[str, list[dict[str, str]]],
    actores: Mapping[str, ActorConocido],
    afirmaciones: Mapping[str, dict[str, Any]],
    r: ResultadoDiscurso,
) -> None:
    vistos = set()
    for n, f in enumerate(t.get("trayectoria", []), 2):
        fila = _Fila(MIEMBRO["trayectoria"], n, f)
        registro_id = f.get("registro_id", "").strip()
        if not registro_id:
            fila.detener(VALOR_ILEGIBLE, "El registro no trae registro_id", "registro_id")
        elif registro_id in vistos:
            fila.detener(DUPLICADO, f"registro_id repetido: {registro_id}", "registro_id")
        vistos.add(registro_id)
        if f.get("actor_id", "") not in actores:
            fila.detener(
                CLAVE_INEXISTENTE,
                f"El actor «{f.get('actor_id', '')}» no está en el catálogo de actores",
                "actor_id",
            )
        fecha = _fecha(f.get("fecha", ""))
        if fecha is None:
            fila.detener(VALOR_ILEGIBLE, "La fecha debe ser AAAA-MM-DD", "fecha")
        if f.get("tipo", "") not in TIPOS_TRAYECTORIA:
            fila.detener(FUERA_DE_CATALOGO, f"tipo «{f.get('tipo', '')}» fuera de catálogo", "tipo")
        if not f.get("fuente_oficial_url", "").strip():
            fila.detener(
                VALOR_ILEGIBLE,
                "Todo registro de trayectoria necesita su fuente oficial",
                "fuente_oficial_url",
            )
        if not f.get("descripcion", "").strip():
            fila.detener(VALOR_ILEGIBLE, "El registro no trae descripción", "descripcion")
        autoria = f.get("autoria", "").strip()
        if autoria and autoria not in AUTORIAS:
            fila.detener(FUERA_DE_CATALOGO, f"autoria «{autoria}» fuera de catálogo", "autoria")
        resultado = f.get("resultado", "").strip()
        sentido = None
        if f.get("tipo") == "votacion":
            sentido = SENTIDOS_VOTO.get(normalizar(resultado))
            if sentido is None:
                fila.avisar(
                    FUERA_DE_CATALOGO,
                    f"El resultado «{resultado}» no es un sentido de voto conocido",
                    "resultado",
                )
        crudo = f.get("fecha_precision", "").strip().lower()
        precision = _PRECISION_SINONIMOS.get(crudo, crudo)
        if precision not in PRECISIONES_FECHA:
            fila.avisar(
                FUERA_DE_CATALOGO,
                f"fecha_precision «{crudo}» no es dia, mes ni anio; se toma como día",
                "fecha_precision",
            )
            precision = "dia"
        # Contrato 1.4: el tema tal como lo clasifica la fuente oficial (p. ej. el SIL), etiquetas separadas
        # por «;». VETA lo traduce a su catálogo con una semilla editable; aquí solo se limpia.
        temas_fuente = [x.strip() for x in f.get("tema_fuente", "").split(";") if x.strip()]
        ligadas = []
        en_notas = _AFIRMACIONES_EN_NOTAS.search(f.get("notas", ""))
        for i in [x.strip() for x in (en_notas.group(1) if en_notas else "").split(",") if x.strip()]:
            if i in afirmaciones:
                ligadas.append(i)
            else:
                fila.avisar(
                    CLAVE_INEXISTENTE,
                    f"La afirmación ligada «{i}» no existe o fue detenida; se ignora",
                    "notas",
                )
        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        r.trayectoria.append(
            {
                "registro_id": registro_id,
                "actor": f["actor_id"],
                "fecha": fecha,
                "tipo": f["tipo"],
                "descripcion": f["descripcion"].strip(),
                "autoria": autoria or None,
                "resultado": resultado or None,
                "sentido_voto": sentido,
                "fuente_oficial_url": f["fuente_oficial_url"].strip(),
                "notas": f.get("notas", "").strip(),
                "afirmaciones": ligadas,
                "fecha_precision": precision,
                "tema_fuente": ";".join(dict.fromkeys(temas_fuente)),
            }
        )


def actores_sin_catalogo(filas: Sequence[Mapping[str, str]], conocidos: Collection[str]) -> list[str]:
    """Claves de `actor_o_partido` de los resultados que no están en el catálogo, sin repetir y en orden. Se
    siembran como «por clasificar» para que el operador las clasifique en la aplicación."""
    vistos: dict[str, None] = {}
    for f in filas:
        clave = f.get("actor_o_partido", "").strip()
        if clave and clave not in conocidos:
            vistos.setdefault(clave, None)
    return list(vistos)


# --- encuestas


def _entero_positivo(texto: str) -> int | None:
    return int(texto) if texto.isdigit() and int(texto) > 0 else None


def _encuestas(
    t: Mapping[str, list[dict[str, str]]], documentos: Mapping[str, dict[str, Any]], r: ResultadoDiscurso
) -> dict[str, dict[str, Any]]:
    por_url = {d["url"]: d["doc_id"] for d in documentos.values() if d["url"]}
    vistos: set[str] = set()
    validas: dict[str, dict[str, Any]] = {}
    for n, f in enumerate(t.get("encuestas", []), 2):
        fila = _Fila(MIEMBRO["encuestas"], n, f)
        encuesta_id = f.get("encuesta_id", "").strip()
        if not encuesta_id:
            fila.detener(VALOR_ILEGIBLE, "La encuesta no trae encuesta_id", "encuesta_id")
        elif encuesta_id in vistos:
            fila.detener(DUPLICADO, f"encuesta_id repetido: {encuesta_id}", "encuesta_id")
        vistos.add(encuesta_id)
        if not f.get("casa", "").strip():
            fila.detener(VALOR_ILEGIBLE, "La encuesta no trae la casa encuestadora", "casa")
        fechas: dict[str, date | None] = {}
        for campo in ("levantamiento_inicio", "levantamiento_fin"):
            texto = f.get(campo, "").strip()
            fechas[campo] = _fecha(texto) if texto else None
            if texto and fechas[campo] is None:
                fila.detener(VALOR_ILEGIBLE, "La fecha debe ser AAAA-MM-DD", campo)
        inicio, fin = fechas["levantamiento_inicio"], fechas["levantamiento_fin"]
        if inicio and fin and fin < inicio:
            fila.detener(VALOR_IMPOSIBLE, "El levantamiento termina antes de empezar", "levantamiento_fin")
        muestra = None
        if f.get("muestra", "").strip():
            muestra = _entero_positivo(f["muestra"].strip())
            if muestra is None:
                fila.detener(
                    VALOR_IMPOSIBLE, f"muestra «{f['muestra']}» debe ser un entero mayor que 0", "muestra"
                )
        margen = None
        if f.get("margen_error", "").strip():
            margen = _numero(f["margen_error"])
            if margen is None or margen < 0:
                fila.detener(
                    VALOR_IMPOSIBLE,
                    f"margen_error «{f['margen_error']}» debe ser un número no negativo",
                    "margen_error",
                )
        metodo = f.get("metodo", "").strip()
        if metodo and metodo not in METODOS_ENCUESTA:
            fila.detener(FUERA_DE_CATALOGO, f"metodo «{metodo}» fuera de catálogo", "metodo")
        if f.get("registrada_ieez", "").strip() not in REGISTRADA_ANTE:
            fila.detener(
                FUERA_DE_CATALOGO,
                f"registrada_ieez «{f.get('registrada_ieez', '')}» fuera de catálogo",
                "registrada_ieez",
            )
        if f.get("metodologia_publica", "").strip() not in ("si", "no"):
            fila.detener(FUERA_DE_CATALOGO, "metodologia_publica debe ser si o no", "metodologia_publica")
        urls = [f.get("fuente_medio_url", "").strip(), f.get("fuente_primaria_url", "").strip()]
        documento = next((por_url[u] for u in urls if u and u in por_url), None)
        if documento is None and any(urls):
            fila.avisar(
                CLAVE_INEXISTENTE,
                "Ninguna de las URL de la encuesta es de un documento del paquete",
                "fuente_medio_url",
            )
        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        validas[encuesta_id] = {
            "encuesta_id": encuesta_id,
            "casa": f["casa"].strip(),
            "cliente": f.get("cliente", "").strip() or None,
            "levantamiento_inicio": inicio,
            "levantamiento_fin": fin,
            "muestra": muestra,
            "metodo": metodo or None,
            "margen_error": margen,
            "registrada_ante": REGISTRADA_ANTE[f["registrada_ieez"].strip()],
            "metodologia_publica": f["metodologia_publica"].strip() == "si",
            "fuente_primaria_url": f.get("fuente_primaria_url", "").strip() or None,
            "documento": documento,
            "notas": f.get("notas", "").strip(),
        }
    r.encuestas = list(validas.values())
    return validas


def _resultados(
    t: Mapping[str, list[dict[str, str]]],
    actores: Mapping[str, ActorConocido],
    encuestas: Mapping[str, dict[str, Any]],
    r: ResultadoDiscurso,
) -> None:
    vistos: set[str] = set()
    for n, f in enumerate(t.get("encuestas_resultados", []), 2):
        fila = _Fila(MIEMBRO["encuestas_resultados"], n, f)
        resultado_id = f.get("resultado_id", "").strip()
        if not resultado_id:
            fila.detener(VALOR_ILEGIBLE, "El resultado no trae resultado_id", "resultado_id")
        elif resultado_id in vistos:
            fila.detener(DUPLICADO, f"resultado_id repetido: {resultado_id}", "resultado_id")
        vistos.add(resultado_id)
        if f.get("encuesta_id", "") not in encuestas:
            fila.detener(
                CLAVE_INEXISTENTE,
                f"La encuesta «{f.get('encuesta_id', '')}» no existe o fue detenida",
                "encuesta_id",
            )
        if not f.get("escenario", "").strip():
            fila.detener(VALOR_ILEGIBLE, "El resultado no trae escenario", "escenario")
        if f.get("actor_o_partido", "") not in actores:
            fila.detener(
                CLAVE_INEXISTENTE,
                f"«{f.get('actor_o_partido', '')}» no está en el catálogo de actores",
                "actor_o_partido",
            )
        metrica = f.get("metrica", "")
        if metrica not in METRICAS_ENCUESTA:
            fila.detener(FUERA_DE_CATALOGO, f"metrica «{metrica}» fuera de catálogo", "metrica")
        valor = _numero(f.get("valor", ""))
        minimo = Decimal(-100) if metrica == "saldo_publicado" else Decimal(0)
        if valor is None:
            fila.detener(VALOR_ILEGIBLE, f"valor «{f.get('valor', '')}» no es un número", "valor")
        elif not minimo <= valor <= 100:
            fila.detener(VALOR_IMPOSIBLE, f"valor {valor} fuera del rango {minimo} a 100", "valor")
        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        r.resultados.append(
            {
                "resultado_id": resultado_id,
                "encuesta_id": f["encuesta_id"],
                "escenario": f["escenario"].strip(),
                "actor": f["actor_o_partido"],
                "metrica": metrica,
                "valor": valor,
                "nota": f.get("nota", "").strip(),
            }
        )


__all__: Sequence[str] = [
    "TEMA_POR_CLASIFICAR",
    "ActorConocido",
    "Contenido",
    "Problema",
    "ResultadoDiscurso",
    "actores_sin_catalogo",
    "validar",
]
