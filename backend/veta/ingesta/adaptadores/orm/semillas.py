"""Siembra idempotente de fuentes y conjuntos desde backend/catalogos (Plan, E1, tarea de semillas).

Solo columnas técnicas y públicas: quién publica, con qué licencia y cómo se obtiene cada conjunto. Lo
que es de una campaña (qué indicadores muestra, en qué orden) vive en el esquema `campana`, nunca aquí.

Correrla dos veces no cambia nada. Una fuente o un conjunto que sale del CSV no se borra (su historia de
versiones depende de él); se corrige en el CSV.

E6: la configuración de revisión de un conjunto (`revision_conjuntos.json`) y los dominios bloqueados
(`dominios_bloqueados.csv`) solo se escriben al crearlos: después se editan en el panel y la semilla no los
pisa. La revisión de los conjuntos sembrados queda apagada: el operador la enciende.
"""

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction

from veta.ingesta.dominio.filtro import validar_campos_permitidos
from veta.ingesta.dominio.red import normalizar_dominio

from .bronce import Conjunto, DominioBloqueado, Fuente

RUTA_FUENTES = Path(settings.BASE_DIR) / "catalogos" / "fuentes.csv"
RUTA_CONJUNTOS = Path(settings.BASE_DIR) / "catalogos" / "conjuntos.csv"
RUTA_REVISION = Path(settings.BASE_DIR) / "catalogos" / "revision_conjuntos.json"
RUTA_BLOQUEADOS = Path(settings.BASE_DIR) / "catalogos" / "dominios_bloqueados.csv"
# Lo único que la semilla de revisión puede escribir; `revision_activa` no está: la enciende el operador.
CAMPOS_REVISION = frozenset(
    {
        "configuracion",
        "secreto_token",
        "dias_entre_revisiones",
        "desfase_publicacion_dias",
        "tolerancia_retraso_dias",
        "umbral_cambio_brusco",
        "base_minima_cambio",
        "rupturas",
        "max_intentos",
    }
)

COLUMNAS_FUENTES: tuple[str, ...] = (
    "clave",
    "institucion",
    "siglas",
    "nivel",
    "confiabilidad",
    "licencia",
    "atribucion",
    "removible",
    "notas",
)
COLUMNAS_CONJUNTOS: tuple[str, ...] = (
    "fuente",
    "nombre",
    "mecanismo",
    "mecanismos_secundarios",
    "punto_acceso",
    "formato",
    "ritmo",
    "nivel_territorial",
    "nivel_mas_fino",
    "permitido",
    "requiere_token",
    "campos_permitidos",
)


@dataclass(frozen=True)
class FilaFuente:
    clave: str
    institucion: str
    siglas: str | None
    nivel: str
    confiabilidad: str | None
    licencia: str
    atribucion: str | None
    removible: bool
    notas: str | None


@dataclass(frozen=True)
class FilaConjunto:
    fuente: str
    nombre: str
    mecanismo: str
    mecanismos_secundarios: tuple[str, ...]
    punto_acceso: str
    formato: str
    ritmo: str
    nivel_territorial: str
    nivel_mas_fino: str | None
    permitido: bool
    requiere_token: bool
    campos_permitidos: tuple[str, ...]


@dataclass(frozen=True)
class ResultadoCarga:
    creados: int
    actualizados: int


def _filas(ruta: Path, columnas: tuple[str, ...]) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if tuple(lector.fieldnames or ()) != columnas:
            raise ValueError(f"{ruta.name}: las columnas deben ser exactamente {', '.join(columnas)}")
        return [{k: (v or "").strip() for k, v in fila.items()} for fila in lector]


def _opcional(valor: str) -> str | None:
    return valor or None


def _booleano(fila: dict[str, str], columna: str) -> bool:
    valor = fila[columna].lower()
    if valor not in ("true", "false"):
        raise ValueError(f"{columna}: «{fila[columna]}» debe ser true o false")
    return valor == "true"


def leer_fuentes(ruta: Path = RUTA_FUENTES) -> list[FilaFuente]:
    return [
        FilaFuente(
            clave=f["clave"],
            institucion=f["institucion"],
            siglas=_opcional(f["siglas"]),
            nivel=f["nivel"],
            confiabilidad=_opcional(f["confiabilidad"]),
            licencia=f["licencia"],
            atribucion=_opcional(f["atribucion"]),
            removible=_booleano(f, "removible"),
            notas=_opcional(f["notas"]),
        )
        for f in _filas(ruta, COLUMNAS_FUENTES)
    ]


def _lista(valor: str) -> tuple[str, ...]:
    return tuple(parte.strip() for parte in valor.split(";") if parte.strip())


def leer_conjuntos(ruta: Path = RUTA_CONJUNTOS) -> list[FilaConjunto]:
    filas = [
        FilaConjunto(
            fuente=f["fuente"],
            nombre=f["nombre"],
            mecanismo=f["mecanismo"],
            mecanismos_secundarios=_lista(f["mecanismos_secundarios"]),
            punto_acceso=f["punto_acceso"],
            formato=f["formato"],
            ritmo=f["ritmo"],
            nivel_territorial=f["nivel_territorial"],
            nivel_mas_fino=_opcional(f["nivel_mas_fino"]),
            permitido=_booleano(f, "permitido"),
            requiere_token=_booleano(f, "requiere_token"),
            campos_permitidos=_lista(f["campos_permitidos"]),
        )
        for f in _filas(ruta, COLUMNAS_CONJUNTOS)
    ]
    for fila in filas:
        validar_campos_permitidos(fila.campos_permitidos)
    return filas


def _guardar(
    modelo: type[Fuente] | type[Conjunto],
    llave: dict[str, object],
    valores: dict[str, object],
    *,
    actualizar: bool = True,
) -> str:
    """Crea o actualiza una fila; dice «creado», «actualizado» o «igual».

    Con `actualizar=False` solo crea lo que falta (E6: la configuración de un conjunto se edita en el panel
    y la semilla no la pisa).
    """
    objeto, creado = modelo._default_manager.get_or_create(**llave, defaults=valores)
    if creado:
        return "creado"
    if not actualizar:
        return "igual"
    if any(getattr(objeto, campo) != valor for campo, valor in valores.items()):
        modelo._default_manager.filter(pk=objeto.pk).update(**valores)
        return "actualizado"
    return "igual"


def leer_revision(ruta: Path = RUTA_REVISION) -> dict[tuple[str, str], dict[str, object]]:
    """Configuración de revisión por (fuente, nombre del conjunto)."""
    if not ruta.exists():
        return {}
    revision: dict[tuple[str, str], dict[str, object]] = {}
    for entrada in json.loads(ruta.read_text(encoding="utf-8")):
        valores = {k: v for k, v in entrada.items() if k not in ("fuente", "nombre")}
        ajenos = set(valores) - CAMPOS_REVISION
        if ajenos:
            raise ValueError(f"{ruta.name}: campos que la semilla no escribe: {', '.join(sorted(ajenos))}")
        revision[(entrada["fuente"], entrada["nombre"])] = valores
    return revision


def cargar_dominios_bloqueados(ruta: Path = RUTA_BLOQUEADOS) -> int:
    """Crea los dominios que faltan y devuelve cuántos; los que ya existen se editan en el panel."""
    with ruta.open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    creados = 0
    for fila in filas:
        _, creado = DominioBloqueado.objects.get_or_create(
            dominio=normalizar_dominio(fila["dominio"]), defaults={"motivo": fila["motivo"].strip()}
        )
        creados += int(creado)
    return creados


def cargar_fuentes_y_conjuntos(
    ruta_fuentes: Path = RUTA_FUENTES,
    ruta_conjuntos: Path = RUTA_CONJUNTOS,
    ruta_revision: Path = RUTA_REVISION,
) -> ResultadoCarga:
    fuentes = leer_fuentes(ruta_fuentes)
    conjuntos = leer_conjuntos(ruta_conjuntos)
    revision = leer_revision(ruta_revision)
    nombres = {(c.fuente, c.nombre) for c in conjuntos}
    huerfanos = [f"{f} · {n}" for f, n in revision if (f, n) not in nombres]
    if huerfanos:
        raise ValueError(f"Configuración de revisión sin conjunto en el CSV: {'; '.join(huerfanos)}")
    resultados: list[str] = []
    with transaction.atomic():
        for fuente in fuentes:
            valores = asdict(fuente)
            clave = valores.pop("clave")
            valores["nivel_id"] = valores.pop("nivel")
            valores["confiabilidad_id"] = valores.pop("confiabilidad")
            resultados.append(_guardar(Fuente, {"clave": clave}, valores))

        ids = dict(Fuente.objects.values_list("clave", "id"))
        for conjunto in conjuntos:
            if conjunto.fuente not in ids:
                raise ValueError(f"Conjunto «{conjunto.nombre}»: la fuente {conjunto.fuente} no existe")
            valores = {
                "mecanismo_id": conjunto.mecanismo,
                "mecanismos_secundarios": list(conjunto.mecanismos_secundarios) or None,
                "punto_acceso": conjunto.punto_acceso,
                "formato_id": conjunto.formato,
                "ritmo_id": conjunto.ritmo,
                "nivel_territorial_id": conjunto.nivel_territorial,
                "nivel_mas_fino": conjunto.nivel_mas_fino,
                "permitido": conjunto.permitido,
                "requiere_token": conjunto.requiere_token,
                "campos_permitidos": list(conjunto.campos_permitidos) or None,
            }
            valores.update(revision.get((conjunto.fuente, conjunto.nombre), {}))
            llave = {"fuente_id": ids[conjunto.fuente], "nombre": conjunto.nombre}
            resultados.append(_guardar(Conjunto, llave, valores, actualizar=False))
    return ResultadoCarga(resultados.count("creado"), resultados.count("actualizado"))
