"""Extracción de un lote por archivo (C-61, 10 dic 2026; ADR-052): reglas puras.

VETA exporta un lote con su texto numerado y una plantilla del paquete de discurso 1.4. Quien extrae (una
persona o
un asistente de IA, R7) llena las tablas de afirmaciones, cifras, demanda y percepción y devuelve la
plantilla en un
ZIP. De ese ZIP VETA **solo toma esas cuatro tablas y dos datos del manifiesto** (el modelo y los documentos
leídos
sin nada que registrar): el manifiesto, los documentos, los textos y los catálogos se rearman desde la base
antes de
importar, así nada del archivo puede cambiar catálogos, textos ni retirar filas de otros lotes (revisión del
10 dic).

Estas reglas revisan que el archivo sea de **ese** lote y que no se salga de él:
- el manifiesto viene de «Exportar lote», nombra el mismo lote y no pide retirar nada;
- cada fila depende de documentos del lote (una cifra, de una afirmación del mismo archivo);
- los ids llevan el prefijo del lote (`<lote_id>.`), que no choca con `<lote>-<nnn>` (captura manual y
   prototipo);
- las tablas que no son de un lote vienen vacías.

Después de importar, un documento queda «capturado» si dejó filas y «sin_afirmaciones» **solo si el
manifiesto lo
declara leído sin nada que registrar**; el resto sigue pendiente y el lote no se termina (no se da por leído
lo que
un modelo pudo haber saltado).
"""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

CONTRATO = "1.4"
ORIGEN = "veta_lote"
CLAVE_SIN_REGISTROS = "leidos_sin_registros"
MAX_MODELO = 100
# Topes del ZIP subido (los del lector de paquetes de ingesta, con menos miembros: un lote no trae miles).
MAX_MIEMBROS = 4000
MAX_BYTES_MIEMBRO = 64 * 1024 * 1024
MAX_BYTES_TOTAL = 256 * 1024 * 1024

# Tablas que llena la extracción de un lote y la columna con el id de cada fila.
TABLAS_DEL_LOTE: dict[str, str] = {
    "tablas/afirmaciones.csv": "afirmacion_id",
    "tablas/cifras_citadas.csv": "cifra_id",
    "tablas/demanda.csv": "senal_id",
    "tablas/percepcion.csv": "percepcion_id",
}
# Tablas del contrato que no son de un lote: deben venir vacías (solo encabezados).
TABLAS_AJENAS = (
    "tablas/propuestas.csv",
    "tablas/trayectoria.csv",
    "tablas/encuestas.csv",
    "tablas/encuestas_resultados.csv",
    "tablas/eventos.csv",
    "tablas/hallazgos.csv",
)
# Columnas de cada tabla en la plantilla: las mismas que traen los paquetes 1.1 a 1.4 (todas están en los
# campos
# permitidos del conjunto «Contrato de discurso 1.1»).
COLUMNAS_PLANTILLA: dict[str, tuple[str, ...]] = {
    "tablas/documentos.csv": (
        "doc_id",
        "tipo",
        "medio",
        "medio_propio",
        "formato",
        "fecha",
        "titulo",
        "url",
        "actor_principal",
        "notas",
    ),
    "tablas/afirmaciones.csv": (
        "afirmacion_id",
        "lote_id",
        "doc_id",
        "actor",
        "localizador",
        "forma",
        "hablante_confianza",
        "tema",
        "subtema",
        "afirmacion",
        "tipo",
        "concrecion",
        "municipios",
        "municipios_clave",
        "actores_mencionados",
        "blanco",
        "datos_citados",
        "notas",
        "revisado",
    ),
    "tablas/cifras_citadas.csv": (
        "cifra_id",
        "afirmacion_id",
        "actor_id",
        "fecha",
        "indicador",
        "valor",
        "unidad",
        "periodo_referido",
        "fuente_que_cita",
        "fuente_oficial_comparable",
        "valor_oficial",
        "estado",
        "notas",
    ),
    "tablas/demanda.csv": (
        "senal_id",
        "doc_id",
        "localizador",
        "municipio",
        "tema",
        "asunto",
        "tipo",
        "formulada_por",
        "fragmento",
        "notas",
    ),
    "tablas/percepcion.csv": (
        "percepcion_id",
        "doc_id",
        "localizador",
        "municipio",
        "sobre",
        "tono",
        "quien",
        "tema",
        "asunto",
        "fragmento",
        "notas",
    ),
    "tablas/propuestas.csv": (
        "propuesta_id",
        "actor_id",
        "tema",
        "ambito",
        "descripcion_corta",
        "concrecion",
        "primera_mencion",
        "ultima_mencion",
        "num_menciones",
        "afirmaciones",
        "municipios_clave",
        "notas",
    ),
    "tablas/trayectoria.csv": (
        "registro_id",
        "actor_id",
        "fecha",
        "tipo",
        "descripcion",
        "autoria",
        "resultado",
        "fuente_oficial_url",
        "notas",
    ),
    "tablas/encuestas.csv": (
        "encuesta_id",
        "casa",
        "cliente",
        "levantamiento_inicio",
        "levantamiento_fin",
        "muestra",
        "metodo",
        "margen_error",
        "registrada_ieez",
        "metodologia_publica",
        "fuente_primaria_url",
        "fuente_medio_url",
        "notas",
    ),
    "tablas/encuestas_resultados.csv": (
        "resultado_id",
        "encuesta_id",
        "escenario",
        "actor_o_partido",
        "metrica",
        "valor",
        "nota",
    ),
    "tablas/eventos.csv": (
        "evento_id",
        "actor_id",
        "fecha",
        "fecha_es_publicacion",
        "municipio_clave",
        "localidad",
        "tipo",
        "con_quien",
        "doc_id",
        "notas",
    ),
    "tablas/hallazgos.csv": (
        "hallazgo_id",
        "fecha",
        "oracion",
        "tipo",
        "actores",
        "temas",
        "municipios_clave",
        "evidencia",
        "confianza",
        "caducidad",
        "estado_revision",
        "notas",
    ),
}
# Lo que reemplaza en el texto exportado un tramo que el detector marcó como posible nombre de una persona del
# público y que nadie ha resuelto (R5): el nombre nunca sale de VETA.
TAPADO = "[nombre por revisar]"


class ExtraccionInvalida(ValueError):
    """El archivo no es la extracción de este lote: no se registra ni se importa nada."""

    def __init__(self, errores: Sequence[str]) -> None:
        super().__init__("; ".join(errores))
        self.errores = list(errores)


def prefijo(lote_id: str) -> str:
    """Prefijo de los ids de un lote: `<lote_id>.` (la captura manual y el prototipo usan `<lote>-<nnn>`)."""
    return f"{lote_id}."


def tapar(texto: str, tramos: Sequence[tuple[int, int]]) -> str:
    """El texto con cada tramo marcado (inicio, fin) reemplazado por `TAPADO`, de atrás hacia adelante."""
    salida = texto
    for inicio, fin in sorted(set(tramos), reverse=True):
        if 0 <= inicio < fin <= len(texto):
            salida = salida[:inicio] + TAPADO + salida[fin:]
    return salida


def manifiesto(
    lote_id: str,
    documentos: Sequence[str],
    generado: str,
    *,
    modelo: str = "",
    sin_registros: Sequence[str] = (),
) -> str:
    """Manifiesto del paquete: contrato 1.4, el lote, sus documentos (el alcance), el modelo y los leídos sin
    nada."""
    return json.dumps(
        {
            "contrato": CONTRATO,
            "origen": ORIGEN,
            "lote_id": lote_id,
            "prefijo_ids": prefijo(lote_id),
            "documentos": list(documentos),
            CLAVE_SIN_REGISTROS: list(sin_registros),
            "generado": generado,
            "modelo": modelo,
        },
        ensure_ascii=False,
        indent=2,
    )


@dataclass(frozen=True)
class LecturaManifiesto:
    lote_id: str
    modelo: str
    sin_registros: frozenset[str] = frozenset()


def leer_manifiesto(texto: str | None) -> LecturaManifiesto:
    if not texto:
        raise ExtraccionInvalida(
            ["manifiesto.json: falta; devuelve el contenido de «paquete/» de la exportación"]
        )
    try:
        datos = json.loads(texto)
    except ValueError as error:
        raise ExtraccionInvalida(["manifiesto.json: no es un JSON válido"]) from error
    if not isinstance(datos, dict) or datos.get("origen") != ORIGEN:
        raise ExtraccionInvalida(["manifiesto.json: no viene de «Exportar lote» de VETA"])
    errores: list[str] = []
    lote_id = str(datos.get("lote_id") or "").strip()
    if not lote_id:
        errores.append("manifiesto.json: no dice de qué lote es")
    if datos.get("retirar"):
        errores.append("manifiesto.json: una extracción de lote no retira nada; quita «retirar»")
    crudo = datos.get(CLAVE_SIN_REGISTROS) or []
    if not isinstance(crudo, list) or not all(isinstance(d, str) for d in crudo):
        errores.append(f"manifiesto.json: «{CLAVE_SIN_REGISTROS}» debe ser una lista de doc_id")
        crudo = []
    if errores:
        raise ExtraccionInvalida(errores)
    modelo = str(datos.get("modelo") or "").strip()[:MAX_MODELO]
    return LecturaManifiesto(lote_id, modelo, frozenset(d.strip() for d in crudo if d.strip()))


def validar(
    lote_id: str,
    lectura: LecturaManifiesto,
    tablas: Mapping[str, Sequence[Mapping[str, str]]],
    documentos_del_lote: Collection[str],
    ids_en_otros_documentos: Collection[str] = (),
) -> None:
    """Revisa que el archivo sea la extracción de este lote y que no se salga de él (junta todos los errores).

    `ids_en_otros_documentos`: ids del archivo que ya existen en VETA ligados a un documento fuera del
    lote."""
    errores: list[str] = []
    if lectura.lote_id != lote_id:
        errores.append(f"manifiesto.json: es del lote «{lectura.lote_id}», no de «{lote_id}»")
    del_lote = set(documentos_del_lote)
    ajenos = sorted(lectura.sin_registros - del_lote)
    if ajenos:
        errores.append(
            f"manifiesto.json: «{CLAVE_SIN_REGISTROS}» trae documentos ajenos: {', '.join(ajenos[:5])}"
        )
    marca = prefijo(lote_id)
    afirmaciones = {
        f.get("afirmacion_id", "").strip(): f.get("doc_id", "").strip()
        for f in tablas.get("tablas/afirmaciones.csv", ())
    }
    for miembro, columna in TABLAS_DEL_LOTE.items():
        for n, fila in enumerate(tablas.get(miembro, ()), start=2):
            ident = fila.get(columna, "").strip()
            if not ident.startswith(marca):
                errores.append(f"{miembro} renglón {n}: «{ident}» debe empezar con «{marca}»")
            if miembro == "tablas/cifras_citadas.csv":
                padre = fila.get("afirmacion_id", "").strip()
                if padre not in afirmaciones:
                    errores.append(
                        f"{miembro} renglón {n}: la afirmación «{padre}» no está en afirmaciones.csv"
                    )
                    continue
                doc = afirmaciones[padre]
            else:
                doc = fila.get("doc_id", "").strip()
                if not doc:
                    errores.append(f"{miembro} renglón {n}: falta doc_id")
                    continue
            if doc not in del_lote:
                errores.append(f"{miembro} renglón {n}: el documento «{doc}» no es del lote")
            if miembro == "tablas/afirmaciones.csv" and fila.get("lote_id", "").strip() != lote_id:
                errores.append(f"{miembro} renglón {n}: lote_id debe ser «{lote_id}»")
    for miembro in TABLAS_AJENAS:
        if tablas.get(miembro):
            errores.append(f"{miembro}: debe venir vacía (no es parte de la extracción de un lote)")
    choques = sorted(ids_en_otros_documentos)
    if choques:
        errores.append(f"ids que ya existen en otro documento de VETA: {', '.join(choques[:5])}")
    if errores:
        raise ExtraccionInvalida(
            errores[:30] + ([f"… y {len(errores) - 30} más"] if len(errores) > 30 else [])
        )


def ids_del_archivo(tablas: Mapping[str, Sequence[Mapping[str, str]]]) -> dict[str, set[str]]:
    """Ids que trae cada tabla del lote (para buscar choques con VETA)."""
    return {
        miembro: {f.get(columna, "").strip() for f in tablas.get(miembro, ()) if f.get(columna, "").strip()}
        for miembro, columna in TABLAS_DEL_LOTE.items()
    }


ESTADO_CAPTURADO = "capturado"
ESTADO_SIN = "sin_afirmaciones"


@dataclass(frozen=True)
class EstadosLote:
    marcas: dict[str, str]  # doc_id → estado que se escribe
    sin_declarar: tuple[str, ...]  # documentos con texto sin filas y sin declarar: siguen pendientes


def estados_de_documentos(
    con_texto: Collection[str], con_filas: Collection[str], declarados_sin_registros: Collection[str]
) -> EstadosLote:
    """«capturado» si el documento dejó filas; «sin_afirmaciones» solo si el manifiesto lo declara leído sin
    nada;
    el resto no se toca (sigue pendiente y el lote no se puede terminar)."""
    llenos, declarados = set(con_filas), set(declarados_sin_registros)
    marcas: dict[str, str] = {}
    sin_declarar: list[str] = []
    for d in con_texto:
        if d in llenos:
            marcas[d] = ESTADO_CAPTURADO
        elif d in declarados:
            marcas[d] = ESTADO_SIN
        else:
            sin_declarar.append(d)
    return EstadosLote(marcas, tuple(sin_declarar))
