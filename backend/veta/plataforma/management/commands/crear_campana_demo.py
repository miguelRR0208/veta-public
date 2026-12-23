"""Crea la campaña de demostración (idempotente) por el caso de uso crear_campana.

Uso: docker compose exec web python manage.py crear_campana_demo --operador <usuario> \\
         --candidato <clave> --partido <clave> [--rivales a b ...] [--referentes c ...]

Los actores se indican por su clave del catálogo (nada va fijo en el código): se dan de alta en el panel
o llegan con el paquete del discurso. Correrlo otra vez no duplica nada: completa lo que falte (por ejemplo,
el candidato y el partido de la campaña que se creó antes de E2, o rivales nuevos).
"""

from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from veta.plataforma.adaptadores.orm.actores_repo import RepositorioActoresOrm
from veta.plataforma.adaptadores.orm.campana import Campana as CampanaOrm
from veta.plataforma.adaptadores.orm.campanas_repo import LectorCampanasOrm, RepositorioCampanasOrm
from veta.plataforma.adaptadores.orm.operacion_repos import BitacoraRepo
from veta.plataforma.adaptadores.orm.seguridad import contexto_seguridad, fijar_contexto
from veta.plataforma.aplicacion.actores import asignar_papel
from veta.plataforma.aplicacion.campanas import crear_campana
from veta.plataforma.dominio.actor import PapelInvalido
from veta.plataforma.dominio.campana import CampanaInvalida, CampanaNoExclusiva, Eleccion

NOMBRE = "Demostración · Gubernatura Zacatecas 2027"
ELECCION = Eleccion(cargo="gubernatura", cve_ent="32", anio=2027)


class Command(BaseCommand):
    help = "Crea la campaña de demostración (gubernatura de Zacatecas 2027) o completa la que ya existe."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--operador", required=True, help="Usuario del operador que será miembro")
        parser.add_argument(
            "--candidato", required=True, help="Clave del actor contendiente que es el candidato"
        )
        parser.add_argument("--partido", required=True, help="Clave del partido o coalición de la campaña")
        parser.add_argument("--rivales", nargs="*", default=[], help="Claves de los contendientes rivales")
        parser.add_argument("--referentes", nargs="*", default=[], help="Claves de los referentes")
        parser.add_argument(
            "--recibe-hallazgos",
            action="store_true",
            help="Activa que los hallazgos de cada paquete que subas entren solos a la campaña",
        )

    def _id_de(self, clave: str, tipo: str) -> int:
        guardado = RepositorioActoresOrm().por_clave(clave)
        if guardado is None:
            raise CommandError(
                f"El actor {clave} no existe en el catálogo: créalo en el panel o importa el paquete"
            )
        if guardado.actor.tipo != tipo:
            raise CommandError(f"El actor {clave} es {guardado.actor.tipo}, no {tipo}")
        return guardado.id

    def handle(self, *args: Any, **opciones: Any) -> None:
        usuario = get_user_model().objects.filter(username=opciones["operador"]).first()
        if usuario is None:
            raise CommandError(f"El operador {opciones['operador']} no existe; créalo con crear_operador")
        candidato = self._id_de(opciones["candidato"], "contendiente")
        partido = self._id_de(opciones["partido"], "partido_coalicion")
        con_papel = [(self._id_de(c, "contendiente"), "rival") for c in opciones["rivales"]]
        con_papel += [(self._id_de(c, "referente"), "referente") for c in opciones["referentes"]]
        repo_actores = RepositorioActoresOrm()
        cambios: list[str] = []

        with contexto_seguridad(usuario.pk, []):
            existente = next(
                (c for c in LectorCampanasOrm().campanas_de(usuario.pk) if c.nombre == NOMBRE), None
            )

        if existente is None:
            try:
                campana_id = crear_campana(
                    {
                        "nombre": NOMBRE,
                        "eleccion": ELECCION,
                        "etapa": "campana",
                        "candidato_actor_id": candidato,
                        "partido_actor_id": partido,
                    },
                    operador_id=usuario.pk,
                    repo=RepositorioCampanasOrm(),
                    actores=repo_actores,
                    bitacora=BitacoraRepo(),
                    fijar_contexto=fijar_contexto,
                    transaccion=transaction.atomic,
                )
            except (CampanaNoExclusiva, CampanaInvalida) as error:
                raise CommandError(str(error)) from error
            self.stdout.write(self.style.SUCCESS(f"Campaña «{NOMBRE}» creada (id {campana_id})."))
            cambios.append("creada")
        else:
            campana_id = existente.id

        with contexto_seguridad(usuario.pk, [campana_id]):
            campana = CampanaOrm.objects.get(pk=campana_id)
            if campana.candidato_actor_id is None and campana.partido_actor_id is None:
                # Campaña anterior a E2: se completa con el candidato y el partido indicados.
                CampanaOrm.objects.filter(pk=campana_id).update(
                    candidato_actor_id=candidato, partido_actor_id=partido
                )
                self._asignar(usuario.pk, campana_id, candidato, "candidato")
                cambios.append("candidato y partido")
            if opciones["recibe_hallazgos"] and not campana.recibe_hallazgos_del_paquete:
                CampanaOrm.objects.filter(pk=campana_id).update(recibe_hallazgos_del_paquete=True)
                cambios.append("recepción de hallazgos")
            for actor_id, rol in con_papel:
                papel = repo_actores.papel_de(campana_id, actor_id)
                if papel is None or not papel.activo:
                    self._asignar(usuario.pk, campana_id, actor_id, rol)
                    cambios.append(f"{rol} {actor_id}")

        if existente is not None:
            if cambios:
                self.stdout.write(
                    self.style.SUCCESS(f"La campaña «{NOMBRE}» ya existe; se agregó: {', '.join(cambios)}.")
                )
            else:
                self.stdout.write(f"La campaña «{NOMBRE}» ya existe: no se cambia nada.")

    def _asignar(self, usuario_id: int, campana_id: int, actor_id: int, rol: str) -> None:
        try:
            asignar_papel(
                campana_id,
                actor_id,
                rol,
                usuario_id=usuario_id,
                repo=RepositorioActoresOrm(),
                bitacora=BitacoraRepo(),
                transaccion=transaction.atomic,
            )
        except PapelInvalido as error:
            raise CommandError(str(error)) from error
