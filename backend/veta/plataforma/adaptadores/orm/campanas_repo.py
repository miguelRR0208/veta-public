"""Adaptador ORM del puerto RepositorioCampanas."""

from django.db import IntegrityError, transaction

from veta.plataforma.dominio.campana import Campana, CampanaNoExclusiva, Membresia, ResumenCampana

from .campana import Campana as CampanaOrm
from .campana import Miembro, reservar_id_campana

RESTRICCION_EXCLUSIVIDAD = "campana_exclusividad_activa"


class RepositorioCampanasOrm:
    def reservar_id(self) -> int:
        return reservar_id_campana()

    def insertar(self, campana: Campana) -> None:
        e = campana.eleccion
        try:
            with transaction.atomic():
                CampanaOrm.objects.create(
                    id=campana.id,
                    nombre=campana.nombre,
                    cargo_id=e.cargo,
                    cve_ent=e.cve_ent,
                    demarcacion_clave=e.demarcacion,
                    anio_eleccion=e.anio,
                    etapa_id=campana.etapa,
                    estado_id=campana.estado,
                    candidato_actor_id=campana.candidato_actor_id,
                    partido_actor_id=campana.partido_actor_id,
                    inicio_contrato=campana.inicio_contrato,
                    fin_contrato=campana.fin_contrato,
                    plazo_retencion_dias=campana.plazo_retencion_dias,
                )
        except IntegrityError as error:
            if RESTRICCION_EXCLUSIVIDAD in str(error):
                raise CampanaNoExclusiva(e) from error
            raise

    def agregar_miembro(self, campana_id: int, usuario_id: int, rol: str) -> None:
        Miembro.objects.create(campana_id=campana_id, usuario_id=usuario_id, rol_id=rol)

    def membresia(self, usuario_id: int, campana_id: int) -> Membresia | None:
        fila = (
            Miembro.objects.filter(usuario_id=usuario_id, campana_id=campana_id)
            .select_related("campana")
            .first()
        )
        if fila is None:
            return None
        return Membresia(
            campana_id=fila.campana_id,
            usuario_id=fila.usuario_id,
            rol=fila.rol_id,
            activo=fila.activo,
            estado=fila.campana.estado_id,
        )


class LectorCampanasOrm:
    def campanas_de(self, usuario_id: int) -> list[ResumenCampana]:
        filas = (
            CampanaOrm.objects.filter(miembros__usuario_id=usuario_id, miembros__activo=True)
            .exclude(estado_id="borrada")
            .select_related("candidato_actor")
            .distinct()
        )
        return [
            ResumenCampana(
                id=f.id,
                nombre=f.nombre,
                cargo=f.cargo_id,
                cve_ent=f.cve_ent,
                anio=f.anio_eleccion,
                etapa=f.etapa_id,
                estado=f.estado_id,
                candidato=f.candidato_actor.clave if f.candidato_actor is not None else None,
            )
            for f in filas
        ]
