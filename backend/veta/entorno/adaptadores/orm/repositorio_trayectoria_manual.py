"""Adaptador ORM de la trayectoria capturada a mano, sus pistas y la consistencia con el registro (E8,
sesión 5)."""

from collections.abc import Sequence

from django.apps import apps

from veta.entorno.aplicacion.trayectoria_manual import CONJUNTO, DichoLeido, RegistroLeido
from veta.entorno.dominio.trayectoria_manual import CatalogosTrayectoria, EntradaTrayectoria

from .discurso import Afirmacion, Trayectoria, TrayectoriaAfirmacion


def _dominio(modelo: str) -> frozenset[str]:
    return frozenset(apps.get_model("plataforma", modelo).objects.values_list("clave", flat=True))


def _registro(t: Trayectoria) -> RegistroLeido:
    return RegistroLeido(
        registro_id=t.registro_id,
        pk=t.pk,
        actor_id=t.actor_id,  # type: ignore[attr-defined]
        fecha=t.fecha,
        tipo=t.tipo_id,  # type: ignore[attr-defined]
        descripcion=t.descripcion,
        sentido_voto=t.sentido_voto_id,  # type: ignore[attr-defined]
        verificado=t.estado_verificacion_id == "verificado",  # type: ignore[attr-defined]
        de_veta=t.primera_version.conjunto.nombre == CONJUNTO,  # type: ignore[attr-defined]
    )


class RepositorioTrayectoriaManualOrm:
    def catalogos(self) -> CatalogosTrayectoria:
        return CatalogosTrayectoria(
            actores=frozenset(apps.get_model("plataforma", "Actor").objects.values_list("clave", flat=True)),
            tipos=_dominio("DomTipoTrayectoria"),
            autorias=_dominio("DomAutoria"),
            sentidos=_dominio("DomSentidoVoto"),
        )

    def afirmacion_existe(self, afirmacion_id: str) -> bool:
        return Afirmacion.objects.filter(afirmacion_id=afirmacion_id, vigente=True).exists()

    def ids_de(self, actor: str) -> list[str]:
        return list(
            Trayectoria.objects.filter(registro_id__startswith=f"m-{actor}-").values_list(
                "registro_id", flat=True
            )
        )

    def crear(
        self, registro_id: str, e: EntradaTrayectoria, estado: str, version_id: int, usuario_id: int | None
    ) -> None:
        actor = apps.get_model("plataforma", "Actor").objects.get(clave=e.actor)
        t = Trayectoria.objects.create(
            registro_id=registro_id,
            actor=actor,
            fecha=e.fecha,
            tipo_id=e.tipo,
            descripcion=e.descripcion.strip(),
            autoria_id=e.autoria,
            resultado=e.resultado.strip() or None,
            sentido_voto_id=e.sentido_voto,
            fuente_oficial_url=e.fuente_oficial_url.strip() or None,
            estado_verificacion_id=estado,
            notas=e.notas,
            version_id=version_id,
            primera_version_id=version_id,
            creado_por=usuario_id,
        )
        if e.pista_de:
            TrayectoriaAfirmacion.objects.create(
                trayectoria=t,
                afirmacion=Afirmacion.objects.get(afirmacion_id=e.pista_de),
                relacion_id="relacionada",
                creado_por=usuario_id,
            )

    def registro(self, registro_id: str) -> RegistroLeido | None:
        t = (
            Trayectoria.objects.select_related("primera_version__conjunto")
            .filter(registro_id=registro_id)
            .first()
        )
        return None if t is None else _registro(t)

    def fijar_fuente(self, registro_id: str, url: str, version_id: int, usuario_id: int | None) -> None:
        Trayectoria.objects.filter(registro_id=registro_id).update(
            fuente_oficial_url=url,
            estado_verificacion_id="verificado",
            version_id=version_id,
            actualizado_por=usuario_id,
        )

    def dichos(self, afirmacion_ids: Sequence[str]) -> list[DichoLeido]:
        filas = Afirmacion.objects.filter(afirmacion_id__in=afirmacion_ids, vigente=True).select_related(
            "actor", "documento"
        )
        orden = {k: i for i, k in enumerate(afirmacion_ids)}
        return sorted(
            (
                DichoLeido(
                    afirmacion_id=a.afirmacion_id,
                    pk=a.pk,
                    actor_id=a.actor_id,  # type: ignore[attr-defined]
                    actor=a.actor.nombre,  # type: ignore[attr-defined]
                    fecha=a.documento.fecha,  # type: ignore[attr-defined]
                    texto=a.texto,
                    verificado=a.estado_verificacion_id == "verificado",  # type: ignore[attr-defined]
                )
                for a in filas
            ),
            key=lambda d: orden[d.afirmacion_id],
        )

    def registros(self, registro_ids: Sequence[str]) -> list[RegistroLeido]:
        filas = Trayectoria.objects.filter(registro_id__in=registro_ids, vigente=True).select_related(
            "primera_version__conjunto"
        )
        return sorted((_registro(t) for t in filas), key=lambda r: (r.fecha, r.registro_id))

    def ligar_contradice(
        self, afirmacion_id: str, registro_ids: Sequence[str], usuario_id: int | None
    ) -> None:
        afirmacion = Afirmacion.objects.get(afirmacion_id=afirmacion_id)
        for t in Trayectoria.objects.filter(registro_id__in=registro_ids):
            TrayectoriaAfirmacion.objects.update_or_create(
                trayectoria=t,
                afirmacion=afirmacion,
                defaults={"relacion_id": "contradice", "actualizado_por": usuario_id},
                create_defaults={"relacion_id": "contradice", "creado_por": usuario_id},
            )
