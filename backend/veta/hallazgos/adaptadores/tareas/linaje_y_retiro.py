"""Linaje y retiro de fuentes en hallazgos (E6, sesión 3; RT-02, RT-16).

Un hallazgo es un cálculo: depende de las versiones de bronce de su evidencia. Por ahora se sigue la evidencia
`indicador_valor` (la vía por la que una fuente removible, como Ookla, llega a un hallazgo); la del discurso y
la electoral vienen de fuentes que no se retiran. El linaje se escribe al crear el hallazgo y se llena hacia
atrás con `ingesta.linaje_solicitado`. Al retirar una fuente, los hallazgos que dependían de ella se borran
(con su evidencia) en cada campaña, en su contexto de seguridad.
"""

from collections.abc import Iterable, Sequence

from django.db import transaction

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import linaje
from veta.plataforma.aplicacion import destinos, seguridad
from veta.territorial.aplicacion.versiones import versiones_de_valores

from ..orm.hallazgo import Hallazgo, HallazgoEvidencia

DESTINO_HALLAZGO = "campana.hallazgo"
EVIDENCIA_VALOR = "indicador_valor"


def registrar_linaje_hallazgos(hallazgo_ids: Iterable[int]) -> None:
    pares = list(
        HallazgoEvidencia.objects.filter(
            hallazgo_id__in=list(hallazgo_ids), tipo_evidencia_id=EVIDENCIA_VALOR
        ).values_list("hallazgo_id", "referencia_id")
    )
    if not pares:
        return
    version_de = versiones_de_valores([r for _, r in pares])
    por_hallazgo: dict[int, set[int]] = {}
    for hallazgo, referencia in pares:
        if referencia in version_de:
            por_hallazgo.setdefault(hallazgo, set()).add(version_de[referencia])
    for hallazgo, versiones in por_hallazgo.items():
        linaje.registrar_linaje(DESTINO_HALLAZGO, hallazgo, versiones)


def llenar_linaje(evento: EventoDominio) -> None:
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            registrar_linaje_hallazgos(Hallazgo.objects.values_list("pk", flat=True))


def contar_por_version(version_ids: Sequence[int]) -> dict[str, int]:
    ids = linaje.destinos_de_versiones(version_ids, DESTINO_HALLAZGO).get(DESTINO_HALLAZGO, [])
    return {DESTINO_HALLAZGO: len(ids)}


def al_retirar_fuente(evento: EventoDominio) -> None:
    version_ids = [int(v) for v in evento.carga["version_ids"]]
    ids = linaje.destinos_de_versiones(version_ids, DESTINO_HALLAZGO).get(DESTINO_HALLAZGO, [])
    if not ids:
        return
    for campana_id, usuario in destinos.campanas_activas_con_miembro().items():
        with seguridad.con_contexto(usuario, [campana_id]), transaction.atomic():
            # Primero se suelta el rastro de reemplazo que apunte a ellos; luego se borran con su evidencia.
            Hallazgo.objects.filter(reemplaza_id__in=ids).exclude(pk__in=ids).update(reemplaza_id=None)
            Hallazgo.objects.filter(pk__in=ids).delete()
    linaje.quitar_linaje(DESTINO_HALLAZGO, ids)
