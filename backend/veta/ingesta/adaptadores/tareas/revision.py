"""Tareas de Django-Q2 del planificador de fuentes (E6, ADR-006).

- `planificar_revisiones` (cada 15 minutos, la programa `programar_tareas`): encola una tarea
  `revisar_conjunto_tarea` por cada conjunto que vence. Si el equipo estuvo apagado, en la primera vuelta
  salen todos los vencidos; las tareas encoladas viven en la base y sobreviven a un reinicio.
- `revisar_conjunto_tarea`: revisa un conjunto. La red corre fuera de la transacción.

Los revisores de M-01, M-02 y M-04 los registra `IngestaConfig.ready()`; lo que bajan entra a bronce por el
registrador (ficha, filtro RT-13 y huella). M-03 y M-05 llegan en la sesión 3.
"""

from django.db import transaction
from django.utils import timezone
from django_q.tasks import async_task

from veta.ingesta.aplicacion.revisar_conjuntos import nombre_tarea, planificar, revisar_conjunto
from veta.ingesta.puertos.revision import RegistradorVersiones

from ..orm.repositorio_revision import RepositorioRevisionOrm
from ..red.registrador import RegistradorBronce
from ..secretos import SecretosEntorno

FUNCION_REVISAR = "veta.ingesta.adaptadores.tareas.revision.revisar_conjunto_tarea"
registrador: RegistradorVersiones | None = RegistradorBronce()


def planificar_revisiones() -> int:
    with transaction.atomic():
        ids = planificar(timezone.now(), repo=RepositorioRevisionOrm())
    for conjunto_id in ids:
        async_task(FUNCION_REVISAR, conjunto_id, task_name=nombre_tarea(conjunto_id))
    return len(ids)


def revisar_conjunto_tarea(conjunto_id: int) -> str:
    return revisar_conjunto(
        conjunto_id,
        timezone.now(),
        repo=RepositorioRevisionOrm(),
        secretos=SecretosEntorno(),
        registrador=registrador,
        transaccion=transaction.atomic,
    )
