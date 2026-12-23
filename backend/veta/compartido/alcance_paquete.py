"""Alcance de un paquete de discurso (núcleo compartido puro): qué puede retirar al importarse.

Un paquete ya no es una fotografía completa (decisión del 4 dic 2026): puede traer unas cuantas
publicaciones o notas sin retirar lo demás. Lo usan `entorno` (discurso, demanda y percepción) y `gira`
(eventos):
- **Lo que depende de un documento** (afirmaciones y sus cifras, señales de demanda, percepción, eventos) se
  retira solo si su documento viene en el paquete y la fila ya no viene, o si el documento se retira.
- **Los documentos, las encuestas, las propuestas y la trayectoria** solo se retiran si el manifiesto los
  nombra en `retirar`. Los resultados de una encuesta se retiran si su encuesta viene en el paquete y el
  resultado ya no viene, o si la encuesta se retira.
- Lo que trae el paquete siempre se crea, se corrige o se reactiva, como antes.

Forma en el manifiesto (opcional):

    "retirar": {"documentos": ["r-apo-005"], "encuestas": [], "propuestas": [], "trayectoria": []}

Un id que se pide retirar y que a la vez viene en el paquete no se retira (gana lo que trae el paquete) y
queda como aviso de la carga.
"""

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

TABLAS_RETIRABLES = ("documentos", "encuestas", "propuestas", "trayectoria")


class AlcanceInvalido(ValueError):
    """El manifiesto trae `retirar` con una forma que no se entiende: el archivo se detiene entero."""


@dataclass(frozen=True)
class AlcancePaquete:
    documentos: frozenset[str] = frozenset()  # doc_id que trae el paquete
    retirar: Mapping[str, frozenset[str]] = field(default_factory=dict)  # tabla → ids a retirar
    ignorados: tuple[tuple[str, str], ...] = ()  # (tabla, id) pedidos y que el paquete trae

    def retirados(self, tabla: str) -> frozenset[str]:
        return self.retirar.get(tabla, frozenset())

    def documentos_en_alcance(self) -> frozenset[str]:
        """Los documentos cuyas filas dependientes puede retirar el paquete: los que trae y los que retira."""
        return self.documentos | self.retirados("documentos")


def leer_alcance(manifiesto: str | None, presentes: Mapping[str, Collection[str]]) -> AlcancePaquete:
    """El alcance a partir del texto del manifiesto y de los ids que trae cada tabla (`presentes`, con al
    menos `documentos`). Lanza `AlcanceInvalido` si `retirar` no tiene la forma esperada."""
    datos: object = {}
    if manifiesto:
        try:
            datos = json.loads(manifiesto)
        except ValueError as error:
            raise AlcanceInvalido("El manifiesto no es un JSON válido") from error
    crudo = datos.get("retirar", {}) if isinstance(datos, dict) else {}
    if not isinstance(crudo, dict):
        raise AlcanceInvalido("«retirar» debe ser un objeto con listas de ids por tabla")
    desconocidas = sorted(set(crudo) - set(TABLAS_RETIRABLES))
    if desconocidas:
        raise AlcanceInvalido(
            f"«retirar» no admite {', '.join(desconocidas)} (admite {', '.join(TABLAS_RETIRABLES)})"
        )
    retirar: dict[str, frozenset[str]] = {}
    ignorados: list[tuple[str, str]] = []
    for tabla, ids in crudo.items():
        if not isinstance(ids, list) or not all(isinstance(i, str) and i.strip() for i in ids):
            raise AlcanceInvalido(f"«retirar.{tabla}» debe ser una lista de ids de texto")
        vienen = set(presentes.get(tabla, ()))
        pedidos = {i.strip() for i in ids}
        ignorados += [(tabla, i) for i in sorted(pedidos & vienen)]
        if pedidos - vienen:
            retirar[tabla] = frozenset(pedidos - vienen)
    return AlcancePaquete(frozenset(presentes.get("documentos", ())), retirar, tuple(ignorados))
