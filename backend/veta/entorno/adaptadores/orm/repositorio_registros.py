"""Repositorio ORM de los registros legislativos (IC-11, E10 sesión 5)."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any

from django.apps import apps
from django.db import transaction

from veta.entorno.puertos.registros import ConteoTrayectoria, PiezaLegislativa
from veta.entorno.puertos.transcripcion import DocumentoNuevo

from .discurso import DiscursoCambio, Documento, Trayectoria
from .recoleccion import DocumentoCrudo

CAMPOS = (
    "fecha",
    "tipo_id",
    "descripcion",
    "autoria_id",
    "resultado",
    "sentido_voto_id",
    "fuente_oficial_url",
    "notas",
)


def _conjunto(version_id: int) -> int:
    return int(
        apps.get_model("ingesta", "Version").objects.values_list("conjunto_id", flat=True).get(pk=version_id)
    )


def _json(valor: Any) -> Any:
    return valor.isoformat() if isinstance(valor, date) else valor


def _valores(f: Mapping[str, object], actores: Mapping[str, int]) -> dict[str, Any]:
    return {
        "actor_id": actores[str(f["actor"])],
        "fecha": date.fromisoformat(str(f["fecha"])),
        "tipo_id": f["tipo"],
        "descripcion": f["descripcion"],
        "autoria_id": f["autoria"],
        "resultado": f["resultado"],
        "sentido_voto_id": f["sentido_voto"],
        "fuente_oficial_url": f["fuente_oficial_url"],
        "notas": f["notas"],
    }


class RepositorioRegistrosOrm:
    @transaction.atomic
    def guardar_trayectoria(
        self, filas: Sequence[Mapping[str, object]], version_id: int
    ) -> ConteoTrayectoria:
        conjunto = _conjunto(version_id)
        claves = {str(f["actor"]) for f in filas}
        actores = dict(
            apps.get_model("plataforma", "Actor").objects.filter(clave__in=claves).values_list("clave", "pk")
        )
        faltan = claves - set(actores)
        if faltan:
            raise ValueError(f"Actores fuera del catálogo: {', '.join(sorted(faltan))}")
        existentes = {
            t.registro_id: t
            for t in Trayectoria.objects.filter(
                registro_id__in=[f["registro_id"] for f in filas]
            ).select_related("primera_version")
        }
        c = ConteoTrayectoria()
        crear, actualizar, cambios = [], [], []
        for f in filas:
            valores = _valores(f, actores)
            t = existentes.get(str(f["registro_id"]))
            if t is None:
                crear.append(
                    Trayectoria(
                        registro_id=str(f["registro_id"]),
                        **valores,
                        version_id=version_id,
                        primera_version_id=version_id,
                        vigente=True,
                    )
                )
                c.ids_nuevos.append(str(f["registro_id"]))
                continue
            if t.primera_version.conjunto_id != conjunto:  # type: ignore[attr-defined]
                c.del_paquete += 1
                continue
            # La autoría que leyó la Gaceta no se pierde al volver a inventariar (el SITL no la trae).
            if valores["autoria_id"] is None and t.autoria_id is not None:  # type: ignore[attr-defined]
                valores["autoria_id"] = t.autoria_id  # type: ignore[attr-defined]
                valores["notas"] = t.notas
            antes = {k: getattr(t, k) for k in CAMPOS if getattr(t, k) != valores[k]}
            if not antes and t.vigente:
                c.sin_cambio += 1
                continue
            despues = {k: valores[k] for k in antes}
            for k, v in despues.items():
                setattr(t, k, v)
            t.version_id = version_id  # type: ignore[attr-defined]
            t.vigente = True
            actualizar.append(t)
            cambios.append(
                DiscursoCambio(
                    tabla="trayectoria",
                    clave=t.registro_id,
                    version_id=version_id,
                    antes={k: _json(v) for k, v in antes.items()},
                    despues={k: _json(v) for k, v in despues.items()},
                )
            )
            c.actualizadas += 1
        Trayectoria.objects.bulk_create(crear, batch_size=500)
        if actualizar:
            Trayectoria.objects.bulk_update(actualizar, [*CAMPOS, "version_id", "vigente"], batch_size=500)
        DiscursoCambio.objects.bulk_create(cambios)
        c.nuevas = len(crear)
        return c

    def pieza(self, registro_id: str) -> PiezaLegislativa | None:
        t = (
            Trayectoria.objects.select_related("actor", "primera_version")
            .filter(registro_id=registro_id)
            .first()
        )
        if t is None:
            return None
        de_veta = (
            apps.get_model("ingesta", "Conjunto")
            .objects.filter(pk=t.primera_version.conjunto_id, nombre="Registros legislativos")  # type: ignore[attr-defined]
            .exists()
        )
        return PiezaLegislativa(
            t.registro_id,
            t.actor.clave,  # type: ignore[attr-defined]
            t.tipo_id,  # type: ignore[attr-defined]
            t.descripcion,
            t.fecha.isoformat(),
            t.autoria_id,  # type: ignore[attr-defined]
            t.fuente_oficial_url or "",  # E8: una pista sin fuente no es una pieza legislativa
            de_veta,
        )

    def documento_existe(self, doc_id: str) -> bool:
        return (
            DocumentoCrudo.objects.filter(doc_id=doc_id).exists()
            or Documento.objects.filter(doc_id=doc_id).exists()
        )

    @transaction.atomic
    def fijar_autoria(self, registro_id: str, autoria: str, version_id: int) -> bool:
        pieza = self.pieza(registro_id)
        if pieza is None or not pieza.de_veta or pieza.autoria == autoria or pieza.autoria == "adhesion":
            return False
        t = Trayectoria.objects.get(registro_id=registro_id)
        notas = "; ".join(p for p in t.notas.split("; ") if p != "autoría por verificar en la Gaceta")
        DiscursoCambio.objects.create(
            tabla="trayectoria",
            clave=registro_id,
            version_id=version_id,
            antes={"autoria_id": t.autoria_id, "notas": t.notas},  # type: ignore[attr-defined]
            despues={"autoria_id": autoria, "notas": notas},
        )
        Trayectoria.objects.filter(pk=t.pk).update(autoria_id=autoria, notas=notas, version_id=version_id)
        return True

    def registrar_documento(self, d: DocumentoNuevo) -> None:
        DocumentoCrudo.objects.create(
            doc_id=d.doc_id,
            mecanismo_id=d.mecanismo,
            url=d.url,
            url_canonica=d.url,
            medio_id=d.medio_id,
            titulo=d.titulo,
            fecha_publicacion=d.fecha_publicacion,
            estado_texto_id="ok",
            origen_texto_id=d.origen_texto,
            texto_ruta=d.original.ruta,
            sha256=d.original.sha256,
            fecha_obtencion=datetime.now().astimezone(),
            version_id=d.version_id,
        )
