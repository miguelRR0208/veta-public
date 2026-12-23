"""Forma del paquete de discurso 1.1 a 1.4 (puro): miembros y columnas obligatorios, y cómo se arma.

Contrato 1.4 (9 dic 2026): la trayectoria admite el tipo `candidatura` y dos columnas opcionales,
`fecha_precision` y `tema_fuente` (las reglas de `discurso.py` las leen si vienen).

El paquete lo arma `recoleccion/7_veta/v2_paquete.py`: tablas en `tablas/`, catálogos en `catalogos/` y
el texto de cada documento en `textos/<doc_id>.txt`. Aquí solo se traduce a lo que entienden las reglas
del contrato.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .discurso import Contenido

# Miembros que esta etapa necesita (el resto de las tablas del contrato las importan los commits siguientes).
COLUMNAS_REQUERIDAS: dict[str, tuple[str, ...]] = {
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
        "afirmacion",
        "tipo",
        "concrecion",
        "municipios_clave",
        "actores_mencionados",
        "blanco",
        "revisado",
    ),
    "tablas/propuestas.csv": (
        "propuesta_id",
        "actor_id",
        "tema",
        "descripcion_corta",
        "concrecion",
        "afirmaciones",
        "municipios_clave",
    ),
    "tablas/cifras_citadas.csv": (
        "cifra_id",
        "afirmacion_id",
        "actor_id",
        "indicador",
        "valor",
        "unidad",
        "valor_oficial",
        "estado",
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
    ),
    "tablas/encuestas_resultados.csv": (
        "resultado_id",
        "encuesta_id",
        "escenario",
        "actor_o_partido",
        "metrica",
        "valor",
    ),
    "catalogos/actores.csv": ("actor", "nombre", "rol", "partido", "patrones", "tipo"),
    "catalogos/opciones_encuesta.csv": ("clave", "nombre", "tipo"),
    "catalogos/temas.csv": ("tema", "descripcion"),
    "catalogos/temas_ambitos.csv": ("tema", "ambito_num", "ambito"),
    "catalogos/blancos.csv": ("blanco", "tipo", "descripcion"),
    "catalogos/medios.csv": ("medio", "dominio", "medio_propio", "metodo"),
}

# Contrato 1.2 (2 dic 2026): tablas que pueden faltar. Si vienen, sus columnas son obligatorias; si no, la
# importación no toca lo que cubren (un paquete 1.1 sigue siendo válido).
COLUMNAS_OPCIONALES: dict[str, tuple[str, ...]] = {
    "tablas/demanda.csv": (
        "senal_id",
        "doc_id",
        "localizador",
        "municipio",
        "tema",
        "asunto",
        "tipo",
        "formulada_por",
    ),
    # Contrato 1.3 (3 dic 2026): lo que se dice de actores y gobiernos (municipio vacío = estatal).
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
    ),
}

# Versiones del contrato que entiende esta importación (`contrato` del manifiesto). Un manifiesto sin esa
# clave se acepta: los paquetes 1.1 más antiguos no la traían.
CONTRATOS_ADMITIDOS = ("1.1", "1.2", "1.3", "1.4")

_NOMBRE_CORTO = {
    "tablas/demanda.csv": "demanda",
    "tablas/percepcion.csv": "percepcion",
    "tablas/documentos.csv": "documentos",
    "tablas/afirmaciones.csv": "afirmaciones",
    "tablas/propuestas.csv": "propuestas",
    "tablas/cifras_citadas.csv": "cifras_citadas",
    "tablas/trayectoria.csv": "trayectoria",
    "tablas/encuestas.csv": "encuestas",
    "tablas/encuestas_resultados.csv": "encuestas_resultados",
    "catalogos/actores.csv": "actores",
    "catalogos/opciones_encuesta.csv": "opciones_encuesta",
    "catalogos/temas.csv": "temas",
    "catalogos/temas_ambitos.csv": "temas_ambitos",
    "catalogos/blancos.csv": "blancos",
    "catalogos/medios.csv": "medios",
}


@dataclass(frozen=True)
class Falta:
    miembro: str
    columna: str | None  # nulo = falta la tabla entera


def faltantes(tablas: Mapping[str, Sequence[Mapping[str, str]]]) -> list[Falta]:
    """Tablas que faltan y columnas obligatorias que no trae la primera fila (comparten encabezado). Una tabla
    opcional solo se revisa si viene."""
    faltas: list[Falta] = []
    for miembro, columnas in COLUMNAS_REQUERIDAS.items():
        filas = tablas.get(miembro)
        if filas is None:
            faltas.append(Falta(miembro, None))
        elif filas:
            faltas.extend(Falta(miembro, c) for c in columnas if c not in filas[0])
    for miembro, columnas in COLUMNAS_OPCIONALES.items():
        filas = tablas.get(miembro)
        if filas:
            faltas.extend(Falta(miembro, c) for c in columnas if c not in filas[0])
    return faltas


def contrato_no_admitido(textos: Mapping[str, str]) -> str | None:
    """El motivo para detener el archivo si el manifiesto declara un contrato que esta versión no entiende;
    None si se admite (o si el manifiesto no lo dice)."""
    crudo = textos.get("manifiesto.json")
    if crudo is None:
        return None
    try:
        manifiesto = json.loads(crudo)
    except ValueError:
        return "El manifiesto no es un JSON válido"
    contrato = manifiesto.get("contrato") if isinstance(manifiesto, dict) else None
    if contrato is None or str(contrato) in CONTRATOS_ADMITIDOS:
        return None
    return f"El contrato «{contrato}» no se admite (se admiten {', '.join(CONTRATOS_ADMITIDOS)})"


def a_contenido(tablas: Mapping[str, list[dict[str, str]]], textos: Mapping[str, str]) -> Contenido:
    """Nombres cortos para las tablas y el texto de cada documento por su `doc_id`."""
    cortas = {corto: list(tablas[miembro]) for miembro, corto in _NOMBRE_CORTO.items() if miembro in tablas}
    por_documento = {
        m[len("textos/") : -len(".txt")]: t
        for m, t in textos.items()
        if m.startswith("textos/") and m.endswith(".txt")
    }
    return Contenido(tablas=cortas, textos=por_documento)


@dataclass(frozen=True)
class ActorDelPaquete:
    clave: str
    nombre: str
    tipo: str
    patrones: tuple[str, ...]
    activo: bool
    notas: str


def actores_del_paquete(
    actores: Sequence[Mapping[str, str]], opciones: Sequence[Mapping[str, str]]
) -> list[ActorDelPaquete]:
    """Los actores del paquete: contendientes de `actores.csv` y el resto de `opciones_encuesta.csv`.

    El `partido` que dice el prototipo no crea vínculos (las alianzas se arman en la aplicación): queda
    como nota. Un contendiente con rol «inactivo» entra retirado."""
    salida: list[ActorDelPaquete] = []
    for f in actores:
        partido = f.get("partido", "").strip()
        salida.append(
            ActorDelPaquete(
                clave=f["actor"].strip(),
                nombre=f["nombre"].strip(),
                tipo=f["tipo"].strip(),
                patrones=tuple(p.strip() for p in f.get("patrones", "").split("|") if p.strip()),
                activo=f.get("rol", "").strip() != "inactivo",
                notas=f"Partido según el prototipo: {partido}" if partido else "",
            )
        )
    for f in opciones:
        salida.append(
            ActorDelPaquete(f["clave"].strip(), f["nombre"].strip(), f["tipo"].strip(), (), True, "")
        )
    return salida
