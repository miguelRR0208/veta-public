"""Lectura del volumen de notas (C-38): las piezas de prensa de `bronce.documento_crudo` con las búsquedas
que las encontraron (`bronce.documento_crudo_busqueda`).

Todo es público y compartido (RF-G-03): estas tablas no tienen `campana_id` ni seguridad por fila. De cada
nota sale solo su id, su fecha de publicación, su medio y qué búsquedas la trajeron; ni el texto ni el
original (ADR-033). Solo cuentan los mecanismos de prensa: un video o un archivo propio no es una nota.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from django.apps import apps
from django.db.models import Max
from django.utils import timezone

from veta.entorno.dominio.volumen import Nota

from .discurso import TemaDiscurso
from .recoleccion import DocumentoCrudo, DocumentoCrudoBusqueda

MECANISMOS_PRENSA = ("google_news", "wordpress")


@dataclass(frozen=True)
class LecturaVolumen:
    notas: list[Nota]
    corte: datetime | None  # cuándo encontró VETA la nota más reciente
    actores: dict[str, str]  # clave → nombre
    temas: dict[str, str]  # clave → descripción


def _fecha(valor: Any) -> date:
    return timezone.localdate(valor) if timezone.is_aware(valor) else valor.date()


def leer() -> LecturaVolumen:
    base = DocumentoCrudo.objects.filter(mecanismo_id__in=MECANISMOS_PRENSA, fecha_publicacion__isnull=False)
    actores: dict[int, set[str]] = defaultdict(set)
    pares: dict[int, set[tuple[str, str]]] = defaultdict(set)
    ligas = DocumentoCrudoBusqueda.objects.filter(
        documento_crudo__mecanismo_id__in=MECANISMOS_PRENSA
    ).values_list("documento_crudo_id", "busqueda__actor__clave", "busqueda__tema__clave", "busqueda__cvegeo")
    for doc, actor, tema, cvegeo in ligas:
        if actor:
            actores[doc].add(actor)
        if tema and cvegeo:
            pares[doc].add((tema, cvegeo))
    notas = [
        Nota(
            doc_id=doc_id,
            fecha=_fecha(fecha),
            medio=medio or "Sin medio",
            medio_propio=bool(propio),
            actores=frozenset(actores.get(pk, ())),
            temas_municipios=frozenset(pares.get(pk, ())),
        )
        for pk, doc_id, fecha, medio, propio in base.values_list(
            "pk", "doc_id", "fecha_publicacion", "medio__nombre", "medio__es_propio"
        )
    ]
    Actor = apps.get_model("plataforma", "Actor")
    return LecturaVolumen(
        notas=notas,
        corte=base.aggregate(corte=Max("creado_en"))["corte"],
        actores=dict(Actor.objects.values_list("clave", "nombre")),
        temas=dict(TemaDiscurso.objects.values_list("clave", "descripcion")),
    )
