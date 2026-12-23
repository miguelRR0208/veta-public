"""Repositorio de la revisión humana (implementa `RepositorioRevision`, E5, sesión 2).

Escribe en el contexto de seguridad de la campaña activa (RLS forzada, RT-05). La corrección toma el mismo
candado que el motor (la numeración `p-nnnnn` no se repite) y respeta el orden que piden la base y el
índice único de las claves de regla vigentes: primero caduca el original, después crea la corrección en
borrador con su evidencia y al final la pasa a revisado (el disparador de la base exige evidencia).
"""

from datetime import date, datetime

from django.db import connection, transaction
from django.db.models import Count

from veta.hallazgos.dominio.hallazgo import REEMPLAZADO, REVISADO, Correccion, EnRevision, Reemplazo

from .hallazgo import Hallazgo, HallazgoActor, HallazgoEvidencia, HallazgoMunicipio, HallazgoTema
from .repositorio_motor import CANDADO, ultimo_numero

PREFIJO_PERSONA = "p-"


def en_revision(h: Hallazgo, evidencias: int) -> EnRevision:
    return EnRevision(
        id=h.pk,
        hallazgo_id=h.hallazgo_id,
        estado=str(h.estado_id),
        caducado=h.caducado_en is not None,
        evidencias=evidencias,
        oracion=h.oracion,
        tipo=h.tipo_id,
        confianza=h.confianza_id,
        comparable=h.comparable,
        marcas=tuple(h.marcas or ()),
        valores=dict(h.valores or {}),
        caducidad=h.caducidad,
        clave_regla=h.clave_regla,
        huella_regla=h.huella_regla,
        reemplaza_id=h.reemplaza_id,
    )


class RepositorioRevisionOrm:
    def leer(self, campana_id: int, hallazgo_id: str) -> EnRevision | None:
        h = (
            Hallazgo.objects.filter(campana_id=campana_id, hallazgo_id=hallazgo_id)
            .annotate(n_evidencia=Count("evidencia"))
            .first()
        )
        return None if h is None else en_revision(h, h.n_evidencia)

    def cambiar_estado(
        self, campana_id: int, id_: int, estado: str, usuario_id: int | None, ahora: datetime
    ) -> None:
        cambios: dict[str, object] = {
            "estado_id": estado,
            "revisado_por": usuario_id,
            "revisado_en": ahora,
            "actualizado_por": usuario_id,
        }
        if estado == REVISADO:
            # Revisarlo otra vez es la decisión que pedía la marca de atención (8 dic 2026).
            cambios |= {"atencion": None, "atencion_en": None, "atencion_detalle": {}}
        Hallazgo.objects.filter(campana_id=campana_id, pk=id_).update(**cambios)

    @transaction.atomic
    def guardar_correccion(
        self,
        campana_id: int,
        original: EnRevision,
        correccion: Correccion,
        *,
        hoy: date,
        usuario_id: int | None,
        ahora: datetime,
    ) -> str:
        with connection.cursor() as c:
            c.execute("SELECT pg_advisory_xact_lock(%s, %s)", [CANDADO, campana_id])
        viejo = Hallazgo.objects.get(campana_id=campana_id, pk=original.id)
        Hallazgo.objects.filter(pk=viejo.pk).update(
            caducado_en=ahora, motivo_caducidad=REEMPLAZADO, actualizado_por=usuario_id
        )
        nuevo = Hallazgo.objects.create(
            campana_id=campana_id,
            hallazgo_id=f"{PREFIJO_PERSONA}{ultimo_numero(campana_id, PREFIJO_PERSONA) + 1:05d}",
            fecha=hoy,
            oracion=correccion.oracion,
            tipo_id=correccion.tipo,
            confianza_id=correccion.confianza,
            caducidad=viejo.caducidad,
            evento_caducidad=viejo.evento_caducidad,
            base_calculo=viejo.base_calculo,
            comparable=viejo.comparable,
            estado_id="borrador",
            reemplaza_id=viejo.pk,
            origen_id="persona",
            regla=viejo.regla,
            clave_regla=viejo.clave_regla,
            huella_regla=correccion.huella_regla,
            valores=viejo.valores,
            datos=viejo.datos,
            marcas=viejo.marcas,
            version_id=viejo.version_id,
            creado_por=usuario_id,
            actualizado_por=usuario_id,
        )
        HallazgoEvidencia.objects.bulk_create(
            HallazgoEvidencia(
                campana_id=campana_id,
                hallazgo=nuevo,
                tipo_evidencia_id=e.tipo_evidencia_id,
                referencia_id=e.referencia_id,
                clave=e.clave,
                creado_por=usuario_id,
            )
            for e in HallazgoEvidencia.objects.filter(hallazgo=viejo)
        )
        HallazgoActor.objects.bulk_create(
            HallazgoActor(campana_id=campana_id, hallazgo=nuevo, actor_id=a)
            for a in HallazgoActor.objects.filter(hallazgo=viejo).values_list("actor_id", flat=True)
        )
        HallazgoTema.objects.bulk_create(
            HallazgoTema(campana_id=campana_id, hallazgo=nuevo, tema_id=t)
            for t in HallazgoTema.objects.filter(hallazgo=viejo).values_list("tema_id", flat=True)
        )
        HallazgoMunicipio.objects.bulk_create(
            HallazgoMunicipio(campana_id=campana_id, hallazgo=nuevo, cvegeo=m)
            for m in HallazgoMunicipio.objects.filter(hallazgo=viejo).values_list("cvegeo", flat=True)
        )
        self.cambiar_estado(campana_id, nuevo.pk, REVISADO, usuario_id, ahora)
        return nuevo.hallazgo_id

    @transaction.atomic
    def guardar_reemplazo(
        self,
        campana_id: int,
        viejo: EnRevision,
        nuevo: EnRevision,
        reemplazo: Reemplazo,
        *,
        usuario_id: int | None,
        ahora: datetime,
    ) -> None:
        Hallazgo.objects.filter(campana_id=campana_id, pk=viejo.id).update(
            caducado_en=ahora, motivo_caducidad=REEMPLAZADO, actualizado_por=usuario_id
        )
        cambios: dict[str, object] = {"reemplaza_id": viejo.id, "actualizado_por": usuario_id}
        if reemplazo.clave_regla is not None:
            cambios |= {"clave_regla": reemplazo.clave_regla, "huella_regla": reemplazo.huella_regla}
        Hallazgo.objects.filter(campana_id=campana_id, pk=nuevo.id).update(**cambios)
