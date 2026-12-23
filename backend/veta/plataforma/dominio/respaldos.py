"""Respaldos y prueba de restauración (RT-09, ADR-032): reglas sin Django.

- Qué se conserva: por clase y tipo, los más recientes (7 diarios de la base; 4 semanales de la base y 4 del
  volumen `bronce`; 2 manuales de cada tipo). Lo demás se borra del disco y su registro queda. La carpeta
  privada (datos reales de actores, cierre de E8) va con cada respaldo de la base y se conserva igual.
- Cuándo hay aviso: `respaldo_atrasado` si el último respaldo de la base tiene más de 36 horas;
  `respaldo_sin_prueba` si la última prueba correcta tiene más de 8 días (o nunca hubo una y el primer
  respaldo ya tiene ese tiempo).
- Cómo se juzga una restauración: los mismos conteos por tabla que se tomaron al respaldar, en la misma
  instantánea de la base (o el mismo número de archivos y bytes del volumen `bronce`).
- Cuándo no se repite: si el equipo estuvo apagado, el planificador corre las tareas vencidas al encender
  (`catch_up`); una clase no se repite dentro de su ventana mínima.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

TIPO_BASE = "base"
TIPO_BRONCE = "bronce"
TIPO_PRIVADO = "privado"
TIPOS = (TIPO_BASE, TIPO_BRONCE, TIPO_PRIVADO)
CLASES = ("diario", "semanal", "manual")
CONSERVAR: Mapping[tuple[str, str], int] = {
    ("diario", TIPO_BASE): 7,
    ("semanal", TIPO_BASE): 4,
    ("semanal", TIPO_BRONCE): 4,
    ("manual", TIPO_BASE): 2,
    ("manual", TIPO_BRONCE): 2,
    ("diario", TIPO_PRIVADO): 7,
    ("semanal", TIPO_PRIVADO): 4,
    ("manual", TIPO_PRIVADO): 2,
}
HORAS_ATRASO = 36
DIAS_PRUEBA = 8
# Ventana mínima entre dos respaldos automáticos de la misma clase (y entre dos pruebas).
VENTANA: Mapping[str, timedelta] = {
    "diario": timedelta(hours=12),
    "semanal": timedelta(days=3),
    "prueba": timedelta(days=3),
}


@dataclass(frozen=True)
class RespaldoGuardado:
    id: int
    momento: datetime
    tipo: str
    clase: str
    ruta: str
    sha256: str
    bytes: int
    conteos: Mapping[str, int] = field(default_factory=dict)
    restauracion_probada_en: datetime | None = None
    restauracion_correcta: bool | None = None
    eliminado_en: datetime | None = None


def nombre_archivo(tipo: str, clase: str, momento: datetime) -> str:
    """Nombre del archivo cifrado; la hora va en UTC para que el orden alfabético sea el del tiempo."""
    if tipo not in TIPOS or clase not in CLASES:
        raise ValueError(f"Respaldo desconocido: {tipo} {clase}")
    extension = "dump" if tipo == TIPO_BASE else "tar"
    return f"veta-{tipo}-{clase}-{momento.astimezone(UTC):%Y%m%dT%H%M%SZ}.{extension}.age"


def por_eliminar(respaldos: Iterable[RespaldoGuardado]) -> list[int]:
    """Ids de los respaldos en disco que sobran: de cada clase y tipo se conservan los más recientes."""
    grupos: dict[tuple[str, str], list[RespaldoGuardado]] = {}
    for r in respaldos:
        if r.eliminado_en is None:
            grupos.setdefault((r.clase, r.tipo), []).append(r)
    sobran: list[int] = []
    for llave, lista in grupos.items():
        lista.sort(key=lambda r: (r.momento, r.id), reverse=True)
        sobran += [r.id for r in lista[CONSERVAR.get(llave, 0) :]]
    return sorted(sobran)


def atrasado(ultimo: datetime | None, ahora: datetime) -> bool:
    return ultimo is None or ahora - ultimo > timedelta(hours=HORAS_ATRASO)


def prueba_vencida(ultima_prueba: datetime | None, primer_respaldo: datetime | None, ahora: datetime) -> bool:
    if primer_respaldo is None:
        return False  # sin respaldos no hay qué probar: ya avisa `respaldo_atrasado`
    desde = ultima_prueba or primer_respaldo
    return ahora - desde > timedelta(days=DIAS_PRUEBA)


def dentro_de_ventana(clase: str, ultimo: datetime | None, ahora: datetime) -> bool:
    """`True` si ya hubo uno dentro de la ventana de esa clase (los manuales nunca esperan)."""
    ventana = VENTANA.get(clase)
    return ventana is not None and ultimo is not None and ahora - ultimo < ventana


def por_esquema(conteos: Mapping[str, int]) -> dict[str, int]:
    """Suma los conteos `esquema.tabla` por esquema (lo que se muestra en el panel)."""
    salida: dict[str, int] = {}
    for tabla, n in conteos.items():
        esquema = tabla.split(".", 1)[0]
        salida[esquema] = salida.get(esquema, 0) + n
    return dict(sorted(salida.items()))


def diferencias(esperados: Mapping[str, int], obtenidos: Mapping[str, int]) -> list[str]:
    """Lo que no coincide entre lo respaldado y lo restaurado, en texto (vacío = correcta)."""
    salida: list[str] = []
    for llave in sorted(set(esperados) | set(obtenidos)):
        antes, despues = esperados.get(llave), obtenidos.get(llave)
        if antes == despues:
            continue
        if antes is None:
            salida.append(f"{llave}: aparece al restaurar ({despues})")
        elif despues is None:
            salida.append(f"{llave}: falta al restaurar (tenía {antes})")
        else:
            salida.append(f"{llave}: {antes} al respaldar, {despues} al restaurar")
    return salida


def ultimo_de(respaldos: Sequence[RespaldoGuardado], tipo: str) -> RespaldoGuardado | None:
    """El respaldo más reciente de un tipo que sigue en disco."""
    vivos = [r for r in respaldos if r.tipo == tipo and r.eliminado_en is None]
    return max(vivos, key=lambda r: (r.momento, r.id), default=None)
