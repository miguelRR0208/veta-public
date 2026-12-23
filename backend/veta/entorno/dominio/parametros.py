"""Parámetros de la recolección del discurso (E10), leídos de una semilla versionada.

Nada de esto vive fijo en el código: los valores salen de `catalogos/discurso/parametros.csv` (una fila por
parámetro). Los de la semilla son los del prototipo (`recoleccion/`), comparados en las pruebas con sus
constantes. Un parámetro que falta, sobra o no se puede leer detiene la carga: correr con un umbral mal
escrito cambiaría en silencio qué es una misma pieza o qué entra a un lote.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields


class ParametrosInvalidos(ValueError):
    pass


@dataclass(frozen=True)
class ParametrosRecoleccion:
    # Depuración (prototipo: p3_depurar)
    tejas_k: int
    umbral_misma_pieza: float
    umbral_derivada: float
    min_palabras_comparar: int
    min_repeticiones_plantilla: int
    menciones_protagonista: int
    menciones_con_inicio: int
    parrafos_inicio: int
    carpetas_columna: tuple[str, ...]
    # Texto (p2_textos)
    min_palabras_texto: int
    max_intentos: int
    # Lotes (l1_armar_lotes)
    palabras_lote: int
    # VETA lee cada nota una sola vez con todos los actores contendientes (9 nov 2026): entra si alguno tiene
    # uno de estos niveles de relevancia (el prototipo usaba protagonista o mencionado para el aspirante).
    niveles_lote: tuple[str, ...]
    # Video (v4_compactar)
    pausa_bloque_seg: float
    max_bloque_seg: float
    umbral_dudoso: float
    # Citas (x1_validar_integrar)
    umbral_cita: float
    # Recolección (p1_recolectar)
    dias_tramo: int
    # E11: grupos de municipios de las búsquedas de demanda; cada semana corre uno (rotación)
    grupos_rotacion_demanda: int
    # Cola nocturna de transcripción (E10, sesión 4; prototipo: v2_audio y v3_transcribir)
    ventana_inicio: str
    ventana_fin: str
    revisar_cola_min: int
    pausa_entre_videos_seg: int
    modelo_whisper: str
    modelos_whisper: tuple[str, ...]
    beam_size: int
    minutos_por_hora_audio: int
    # Archivos propios (E10, sesión 4)
    max_mb_audio: int
    max_mb_documento: int
    max_correos_documento: int
    max_telefonos_documento: int

    def __post_init__(self) -> None:
        if not 0 < self.umbral_derivada < self.umbral_misma_pieza <= 1:
            raise ParametrosInvalidos("Debe cumplirse 0 < umbral_derivada < umbral_misma_pieza <= 1")
        if not 0 < self.umbral_cita <= 1:
            raise ParametrosInvalidos("umbral_cita va de 0 a 1")
        for nombre in (
            "tejas_k",
            "min_repeticiones_plantilla",
            "menciones_protagonista",
            "menciones_con_inicio",
            "parrafos_inicio",
            "palabras_lote",
            "dias_tramo",
            "grupos_rotacion_demanda",
            "max_intentos",
            "revisar_cola_min",
            "beam_size",
            "minutos_por_hora_audio",
            "max_mb_audio",
            "max_mb_documento",
            "max_correos_documento",
            "max_telefonos_documento",
        ):
            if getattr(self, nombre) < 1:
                raise ParametrosInvalidos(f"{nombre} debe ser 1 o más")
        if self.pausa_entre_videos_seg < 0:
            raise ParametrosInvalidos("pausa_entre_videos_seg no puede ser negativa")
        for nombre in ("ventana_inicio", "ventana_fin"):
            if not _hora_valida(getattr(self, nombre)):
                raise ParametrosInvalidos(f"{nombre} debe tener la forma HH:MM")
        if self.ventana_inicio == self.ventana_fin:
            raise ParametrosInvalidos(
                "La ventana de transcripción no puede empezar y terminar a la misma hora"
            )
        if self.modelo_whisper not in self.modelos_whisper:
            raise ParametrosInvalidos("modelo_whisper debe estar en modelos_whisper")
        if not self.niveles_lote or set(self.niveles_lote) - {"protagonista", "mencionado"}:
            raise ParametrosInvalidos("niveles_lote admite protagonista, mencionado o los dos")
        if self.pausa_bloque_seg <= 0 or self.max_bloque_seg <= 0:
            raise ParametrosInvalidos("Los tiempos de los bloques de video deben ser positivos")


def _hora_valida(texto: str) -> bool:
    partes = texto.split(":")
    if len(partes) != 2 or not all(p.isdigit() and len(p) == 2 for p in partes):
        return False
    return int(partes[0]) < 24 and int(partes[1]) < 60


def leer_parametros(filas: Iterable[Mapping[str, str]]) -> ParametrosRecoleccion:
    """Convierte las filas (`parametro`, `valor`) en parámetros con su tipo. Listas separadas por `;`."""
    valores: dict[str, str] = {}
    for fila in filas:
        nombre = (fila.get("parametro") or "").strip()
        if not nombre:
            continue
        if nombre in valores:
            raise ParametrosInvalidos(f"Parámetro repetido: {nombre}")
        valores[nombre] = (fila.get("valor") or "").strip()

    tipos = {f.name: f.type for f in fields(ParametrosRecoleccion)}
    faltan = sorted(set(tipos) - set(valores))
    sobran = sorted(set(valores) - set(tipos))
    if faltan or sobran:
        raise ParametrosInvalidos(f"Parámetros que faltan: {faltan}; desconocidos: {sobran}")

    convertidos: dict[str, object] = {}
    for nombre, tipo in tipos.items():
        texto = valores[nombre]
        try:
            if tipo in (int, "int"):
                convertidos[nombre] = int(texto)
            elif tipo in (float, "float"):
                convertidos[nombre] = float(texto)
            elif tipo in (str, "str"):
                convertidos[nombre] = texto
            else:
                convertidos[nombre] = tuple(x.strip() for x in texto.split(";") if x.strip())
        except ValueError as error:
            raise ParametrosInvalidos(f"{nombre}: valor no válido ({texto!r})") from error
    return ParametrosRecoleccion(**convertidos)  # type: ignore[arg-type]
