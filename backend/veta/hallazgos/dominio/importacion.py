"""Reglas de la tabla 8 del contrato de datos 1.1: hallazgos del prototipo (RF-G-10, RT-18). Puro, sin Django.

Un hallazgo es una interpretación, no un hecho: por eso entra siempre **en borrador**, aunque el paquete
diga otra cosa (lo revisa una persona en VETA), y solo si tiene evidencia que se pueda abrir. Reglas:

- Sin evidencia ubicada en las tablas de hechos, el hallazgo no pasa (RF-G-10). Si solo algunos ids existen,
  pasa con un aviso por cada uno que falta. Un id que está en dos tablas no se adivina.
- Los actores, temas y municipios de un hallazgo son referencias: las que no están en el catálogo se omiten
  con aviso (R4, R5: el nombre de quien no es del catálogo ni siquiera se repite en el aviso).
- Lo que la campaña ya tiene (mismo `hallazgo_id`) no se toca: ya es de la campaña y puede estar revisado.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

MIEMBRO = "tablas/hallazgos.csv"
COLUMNAS_REQUERIDAS: dict[str, tuple[str, ...]] = {
    MIEMBRO: (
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
    )
}
TIPOS_HALLAZGO = frozenset(
    {
        "oportunidad",
        "riesgo",
        "contraste",
        "tema_vacio",
        "tema_exclusivo",
        "tema_disputado",
        "inconsistencia",
        "alerta",
    }
)
CONFIANZAS = frozenset({"alta", "media", "baja"})
ESTADOS_DEL_PAQUETE = frozenset({"borrador", "revisado", "descartado"})

CLAVE_INEXISTENTE = "clave_inexistente"
DUPLICADO = "territorio_faltante_o_duplicado"
FUERA_DE_CATALOGO = "valor_fuera_catalogo"
VALOR_ILEGIBLE = "valor_ilegible"
VALOR_IMPOSIBLE = "valor_imposible"
SIN_EVIDENCIA = "hallazgo_sin_evidencia"
EVIDENCIA_AMBIGUA = "evidencia_ambigua"
ESTADO_NO_IMPORTADO = "estado_no_importado"

_ID = re.compile(r"h-\d+")
_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
_MUNICIPIO = re.compile(r"\d{5}")


@dataclass(frozen=True)
class Ubicada:
    """Dónde está un id de evidencia: la tabla de hechos (`tipo_evidencia`), su llave y su id de negocio."""

    tipo: str
    referencia_id: int
    clave: str


@dataclass(frozen=True)
class Problema:
    fila: int | None
    regla: str
    detalle: str
    accion: str = "detener"
    alcance: str = "registro"
    columna: str | None = None
    valor: str | None = None
    registro: Mapping[str, str] | None = None
    miembro: str = MIEMBRO


@dataclass
class ResultadoHallazgos:
    hallazgos: list[dict[str, Any]] = field(default_factory=list)
    problemas: list[Problema] = field(default_factory=list)
    filas_leidas: int = 0
    filas_cargadas: int = 0
    ya_existentes: int = 0


def faltantes(tablas: Mapping[str, Sequence[Mapping[str, str]]]) -> list[tuple[str, str | None]]:
    """Tablas que faltan y columnas obligatorias que no trae la primera fila."""
    salida: list[tuple[str, str | None]] = []
    for miembro, columnas in COLUMNAS_REQUERIDAS.items():
        filas = tablas.get(miembro)
        if filas is None:
            salida.append((miembro, None))
        elif filas:
            salida.extend((miembro, c) for c in columnas if c not in filas[0])
    return salida


def _lista(texto: str) -> list[str]:
    """Los elementos de una columna con `;`, sin vacíos ni repetidos y en su orden."""
    vistos: dict[str, None] = {}
    for parte in texto.split(";"):
        if parte.strip():
            vistos.setdefault(parte.strip(), None)
    return list(vistos)


def ids_de_evidencia(filas: Sequence[Mapping[str, str]]) -> set[str]:
    """Todos los ids de evidencia citados, para ubicarlos en las tablas de hechos de una sola vez."""
    return {i for f in filas for i in _lista(f.get("evidencia", ""))}


def _fecha(texto: str) -> date | None:
    if not _FECHA.fullmatch(texto):
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


class _Fila:
    """Los problemas de una fila, con su número y su registro original."""

    def __init__(self, numero: int, registro: Mapping[str, str]) -> None:
        self.numero = numero
        self.registro = registro
        self.problemas: list[Problema] = []

    def detener(self, regla: str, detalle: str, columna: str, valor: str | None = None) -> None:
        self.problemas.append(
            Problema(self.numero, regla, detalle, "detener", "registro", columna, valor, self.registro)
        )

    def avisar(self, regla: str, detalle: str, columna: str, valor: str | None = None) -> None:
        self.problemas.append(
            Problema(self.numero, regla, detalle, "avisar", "registro", columna, valor, self.registro)
        )

    @property
    def detenida(self) -> bool:
        return any(p.accion == "detener" for p in self.problemas)


def _evidencia(
    f: Mapping[str, str], ubicadas: Mapping[str, Sequence[Ubicada]], fila: _Fila
) -> list[tuple[str, int, str]]:
    salida: dict[tuple[str, int], str] = {}
    for token in _lista(f.get("evidencia", "")):
        donde = ubicadas.get(token, ())
        if not donde:
            fila.avisar(
                CLAVE_INEXISTENTE,
                f"La evidencia «{token}» no existe en las tablas del paquete",
                "evidencia",
                token,
            )
        elif len(donde) > 1:
            tablas = ", ".join(sorted(u.tipo for u in donde))
            fila.avisar(
                EVIDENCIA_AMBIGUA,
                f"La evidencia «{token}» está en varias tablas ({tablas})",
                "evidencia",
                token,
            )
        else:
            salida.setdefault((donde[0].tipo, donde[0].referencia_id), donde[0].clave)
    if not salida:
        fila.detener(
            SIN_EVIDENCIA, "Ningún id de evidencia se pudo ubicar: sin evidencia no hay hallazgo", "evidencia"
        )
    return [(tipo, ref, clave) for (tipo, ref), clave in salida.items()]


def _referencias(
    f: Mapping[str, str], columna: str, conocidas: Collection[str], fila: _Fila, *, nombrar: bool
) -> list[str]:
    """Las referencias de una columna que sí están en el catálogo; las demás se omiten con aviso."""
    validas: list[str] = []
    omitidas = 0
    for clave in _lista(f.get(columna, "")):
        if clave in conocidas:
            validas.append(clave)
        elif nombrar:
            fila.avisar(
                CLAVE_INEXISTENTE, f"«{clave}» no está en el catálogo de {columna}; se omite", columna, clave
            )
        else:
            omitidas += 1
    if omitidas:
        fila.avisar(
            CLAVE_INEXISTENTE,
            f"{omitidas} elemento(s) de {columna} no están en el catálogo; se omiten sin guardar su nombre",
            columna,
        )
    return validas


def _municipios(f: Mapping[str, str], entidades: Collection[str], fila: _Fila) -> list[str]:
    validos: list[str] = []
    for clave in _lista(f.get("municipios_clave", "")):
        if not _MUNICIPIO.fullmatch(clave) or not 1 <= int(clave[:2]) <= 32:
            fila.avisar(
                CLAVE_INEXISTENTE,
                f"La clave de municipio «{clave}» no es válida; se omite",
                "municipios_clave",
                clave,
            )
            continue
        if clave[:2] not in entidades:
            fila.avisar(
                CLAVE_INEXISTENTE,
                f"El municipio «{clave}» está fuera del universo del estado",
                "municipios_clave",
                clave,
            )
        validos.append(clave)
    return validos


def validar(
    filas: Sequence[Mapping[str, str]],
    *,
    actores: Collection[str],
    temas: Collection[str],
    ubicadas: Mapping[str, Sequence[Ubicada]],
    entidades: Collection[str],
    existentes: Collection[str] = (),
) -> ResultadoHallazgos:
    r = ResultadoHallazgos(filas_leidas=len(filas))
    vistos: set[str] = set()
    for numero, f in enumerate(filas, 2):
        fila = _Fila(numero, f)
        hallazgo_id = f.get("hallazgo_id", "").strip()
        if not _ID.fullmatch(hallazgo_id):
            fila.detener(
                VALOR_ILEGIBLE,
                "El hallazgo_id debe ser de la forma h-nnnn",
                "hallazgo_id",
                hallazgo_id or None,
            )
        elif hallazgo_id in vistos:
            fila.detener(DUPLICADO, f"hallazgo_id repetido: {hallazgo_id}", "hallazgo_id", hallazgo_id)
        elif hallazgo_id in existentes:
            vistos.add(hallazgo_id)
            r.ya_existentes += 1
            continue
        if hallazgo_id:
            vistos.add(hallazgo_id)

        oracion = f.get("oracion", "").strip()
        if not oracion:
            fila.detener(VALOR_ILEGIBLE, "El hallazgo no trae su oración", "oracion")
        tipo = f.get("tipo", "").strip()
        if tipo not in TIPOS_HALLAZGO:
            fila.detener(FUERA_DE_CATALOGO, f"tipo «{tipo}» fuera de catálogo", "tipo", tipo)
        confianza = f.get("confianza", "").strip()
        if confianza not in CONFIANZAS:
            fila.detener(
                FUERA_DE_CATALOGO, f"confianza «{confianza}» fuera de catálogo", "confianza", confianza
            )
        fecha = _fecha(f.get("fecha", "").strip())
        if fecha is None:
            fila.detener(VALOR_ILEGIBLE, "La fecha debe ser AAAA-MM-DD", "fecha", f.get("fecha"))
        caducidad = _fecha(f.get("caducidad", "").strip())
        if caducidad is None:
            fila.detener(
                VALOR_ILEGIBLE, "La caducidad debe ser una fecha AAAA-MM-DD", "caducidad", f.get("caducidad")
            )
        elif fecha is not None and caducidad < fecha:
            fila.detener(
                VALOR_IMPOSIBLE,
                "La caducidad es anterior a la fecha del hallazgo",
                "caducidad",
                f.get("caducidad"),
            )

        notas = f.get("notas", "").strip()
        estado = f.get("estado_revision", "").strip()
        if estado not in ESTADOS_DEL_PAQUETE:
            fila.detener(
                FUERA_DE_CATALOGO, f"estado_revision «{estado}» fuera de catálogo", "estado_revision", estado
            )
        elif estado != "borrador":
            fila.avisar(
                ESTADO_NO_IMPORTADO,
                f"El paquete lo trae como «{estado}»: entra como borrador para que lo revise una persona",
                "estado_revision",
                estado,
            )
            notas = f"{notas}\nEstado en el paquete: {estado}".strip()

        evidencia = _evidencia(f, ubicadas, fila)
        nombres_actores = _referencias(f, "actores", actores, fila, nombrar=False)
        nombres_temas = _referencias(f, "temas", temas, fila, nombrar=True)
        municipios = _municipios(f, entidades, fila)

        r.problemas.extend(fila.problemas)
        if fila.detenida:
            continue
        r.hallazgos.append(
            {
                "hallazgo_id": hallazgo_id,
                "fecha": fecha,
                "oracion": oracion,
                "tipo": tipo,
                "confianza": confianza,
                "caducidad": caducidad,
                "estado": "borrador",
                "notas": notas,
                "actores": nombres_actores,
                "temas": nombres_temas,
                "municipios": municipios,
                "evidencia": evidencia,
            }
        )
    r.filas_cargadas = len(r.hallazgos)
    return r
