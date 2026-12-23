"""Repositorio de la bandeja de videos, los archivos propios y la cola de transcripción (E10, sesión 4)."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from django.apps import apps
from django.db import transaction
from django.db.models import Max, Model
from django.utils import timezone

from veta.entorno.dominio.archivos import CatalogosFicha
from veta.entorno.dominio.fragmentos import normalizar
from veta.entorno.dominio.semillas import clave_de_medio
from veta.entorno.dominio.transcripcion import CatalogosVideo, EnCola, Metadatos
from veta.entorno.dominio.video import Segmento
from veta.entorno.puertos.transcripcion import ARCHIVO, VIDEO, ArchivoNuevo, DocumentoNuevo, PorTranscribir

from .discurso import Documento, Medio
from .recoleccion import ArchivoPropio, DocumentoCrudo, VideoCola


def _claves(modelo: str) -> dict[str, str]:
    m = apps.get_model("plataforma", modelo)
    return {f.clave: f.nombre for f in m.objects.filter(activo=True).order_by("orden", "clave")}


def _actor_id(clave: str) -> int | None:
    if not clave:
        return None
    actor = apps.get_model("plataforma", "Actor").objects.filter(clave=clave).only("pk").first()
    return None if actor is None else int(actor.pk)


def _segmentos(datos: Any) -> tuple[Segmento, ...]:
    return tuple(
        Segmento(float(s["inicio"]), float(s["fin"]), str(s["texto"]), float(s["avg_logprob"]))
        for s in datos or ()
    )


def _modelo(clase: str) -> type[Model]:
    return VideoCola if clase == VIDEO else ArchivoPropio


INACTIVIDAD = timedelta(minutes=30)  # sin avance en este lapso, la transcripción se da por detenida


class RepositorioTranscripcionOrm:
    def catalogos_video(self) -> CatalogosVideo:
        actores = apps.get_model("plataforma", "Actor").objects.filter(activo=True)
        return CatalogosVideo(
            tipos=_claves("DomTipoVideo"),
            prioridades=_claves("DomPrioridad"),
            actores=set(actores.values_list("clave", flat=True)),
            motivos_descarte=_claves("DomMotivoDescarteVideo"),
        )

    def catalogos_ficha(self) -> CatalogosFicha:
        actores = apps.get_model("plataforma", "Actor").objects.filter(activo=True)
        return CatalogosFicha(
            medios=set(Medio.objects.values_list("pk", flat=True)),
            tipos=_claves("DomTipoVideo"),
            actores=set(actores.values_list("clave", flat=True)),
            procedencias=_claves("DomProcedenciaArchivo"),
        )

    def documento_existe(self, doc_id: str) -> str | None:
        if VideoCola.objects.filter(video_id=doc_id).exists():
            return "bandeja"
        if DocumentoCrudo.objects.filter(doc_id=doc_id).exists():
            return "bronce"
        if Documento.objects.filter(doc_id=doc_id).exists():
            return "oro"
        return None

    def crear_video(
        self,
        video_id: str,
        url: str,
        tipo: str,
        prioridad: str,
        actor: str,
        modelo: str,
        usuario_id: int | None,
    ) -> int:
        fila = VideoCola.objects.create(
            video_id=video_id,
            url=url,
            tipo_id=tipo,
            prioridad_id=prioridad,
            actor_principal_id=_actor_id(actor),
            modelo=modelo,
            agregado_por=usuario_id,
        )
        return int(fila.pk)

    def guardar_metadatos(self, pk: int, m: Metadatos, medio_id: int | None) -> None:
        VideoCola.objects.filter(pk=pk).update(
            titulo=m.titulo,
            canal=m.canal,
            fecha_publicacion=m.fecha_publicacion,
            duracion_seg=m.duracion_seg,
            medio_id=medio_id,
            error="",
        )

    def guardar_subtitulos(self, pk: int, ruta: str | None) -> None:
        VideoCola.objects.filter(pk=pk).update(subtitulos_ruta=ruta, subtitulos_triaje=ruta is not None)

    def medio_de_canal(self, nombre: str) -> int | None:
        nombre = nombre.strip()
        if not nombre:
            return None
        clave = clave_de_medio(nombre)
        medio = Medio.objects.filter(clave=clave).first()
        if medio is None:
            buscado = normalizar(nombre)
            medio = next((m for m in Medio.objects.all() if normalizar(m.nombre) == buscado), None)
        if medio is None:
            medio = Medio.objects.create(clave=clave, nombre=nombre, por_clasificar=True)
        return int(medio.pk)

    def nombre_medio(self, medio_id: int) -> str:
        return str(Medio.objects.values_list("nombre", flat=True).get(pk=medio_id))

    def actualizar(self, clase: str, pk: int, **campos: object) -> None:
        traducidos = {
            (f"{k}_id" if k in ("estado", "prioridad", "tipo") else k): v for k, v in campos.items()
        }
        traducidos.setdefault("actualizado_en", timezone.now())  # C-60: la actividad reciente se lee de aquí
        _modelo(clase).objects.filter(pk=pk).update(**traducidos)  # type: ignore[attr-defined]

    def archivo_por_sha(self, sha256: str) -> str | None:
        return ArchivoPropio.objects.filter(sha256=sha256).values_list("doc_id", flat=True).first()

    def crear_archivo(self, a: ArchivoNuevo, usuario_id: int | None) -> int:
        actor_id = _actor_id(a.actor)
        if actor_id is None:  # pragma: no cover  la ficha ya lo exige
            raise ValueError("El actor principal no está en el catálogo")
        fila = ArchivoPropio.objects.create(
            doc_id=a.doc_id,
            clase=a.clase,
            formato=a.formato,
            sha256=a.sha256,
            medio_id=a.medio_id,
            fecha=a.fecha,
            tipo_id=a.tipo,
            actor_principal_id=actor_id,
            url=a.url,
            procedencia_id=a.procedencia,
            titulo=a.titulo,
            estado_id=a.estado,
            ruta_audio=a.ruta_audio,
            modelo=a.modelo,
            subido_por=usuario_id,
        )
        return int(fila.pk)

    def por_transcribir(self, clase: str, pk: int) -> PorTranscribir | None:
        if clase == VIDEO:
            v = VideoCola.objects.select_related("actor_principal").filter(pk=pk).first()
            if v is None:
                return None
            return PorTranscribir(
                clase=VIDEO,
                id=int(v.pk),
                doc_id=v.video_id,
                estado=str(v.estado_id),
                url=v.url,
                titulo=v.titulo or v.video_id,
                medio_id=v.medio_id,
                fecha_publicacion=v.fecha_publicacion,
                duracion_seg=v.duracion_seg,
                tipo=str(v.tipo_id),
                actor=v.actor_principal.clave if v.actor_principal else "",
                modelo=v.modelo,
                intentos=v.intentos,
                reanudar_desde_seg=float(v.reanudar_desde_seg or 0),
                segmentos=_segmentos(v.segmentos_parciales),
            )
        a = ArchivoPropio.objects.select_related("actor_principal").filter(pk=pk).first()
        if a is None:
            return None
        return PorTranscribir(
            clase=ARCHIVO,
            id=int(a.pk),
            doc_id=a.doc_id,
            estado=str(a.estado_id),
            url=a.url,
            titulo=a.titulo,
            medio_id=a.medio_id,
            fecha_publicacion=a.fecha,
            duracion_seg=a.duracion_seg,
            tipo=str(a.tipo_id),
            actor=a.actor_principal.clave,
            modelo=a.modelo,
            intentos=a.intentos,
            reanudar_desde_seg=float(a.reanudar_desde_seg or 0),
            segmentos=_segmentos(a.segmentos_parciales),
            ruta_audio=a.ruta_audio,
        )

    def en_cola(self) -> list[EnCola]:
        orden = {k: i for i, k in enumerate(_claves("DomPrioridad"))}
        videos = VideoCola.objects.filter(estado_id="pendiente").exclude(titulo="")
        archivos = ArchivoPropio.objects.filter(estado_id="pendiente", clase="audio")
        return [
            EnCola(
                VIDEO,
                int(v.pk),
                orden.get(str(v.prioridad_id), 99),
                v.creado_en,
                float(v.reanudar_desde_seg or 0),
            )
            for v in videos
        ] + [
            EnCola(
                ARCHIVO,
                int(a.pk),
                orden.get(str(a.prioridad_id), 99),
                a.creado_en,
                float(a.reanudar_desde_seg or 0),
            )
            for a in archivos
        ]

    def transcribiendo(self) -> bool:
        # Un registro que lleva más de `INACTIVIDAD` sin avanzar es un huérfano (el trabajador se detuvo): no
        # cuenta como transcripción en marcha (revisión del 10 dic; el barrido de huérfanos es DT-73).
        reciente = timezone.now() - INACTIVIDAD
        return (
            VideoCola.objects.filter(
                estado_id__in=("descargando", "transcribiendo"), actualizado_en__gte=reciente
            ).exists()
            or ArchivoPropio.objects.filter(estado_id="transcribiendo", actualizado_en__gte=reciente).exists()
        )

    def estado(self, clase: str, pk: int) -> str:
        return str(_modelo(clase).objects.values_list("estado_id", flat=True).get(pk=pk))  # type: ignore[attr-defined]

    def guardar_avance(self, clase: str, pk: int, segmentos: Sequence[Segmento], desde: float) -> None:
        datos = [
            {"inicio": s.inicio, "fin": s.fin, "texto": s.texto, "avg_logprob": s.avg_logprob}
            for s in segmentos
        ]
        _modelo(clase).objects.filter(pk=pk).update(  # type: ignore[attr-defined]
            segmentos_parciales=datos,
            reanudar_desde_seg=Decimal(str(round(desde, 2))) if desde else None,
            actualizado_en=timezone.now(),
        )

    def ultima_descarga(self) -> datetime | None:
        valor = VideoCola.objects.aggregate(m=Max("audio_bajado_en"))["m"]
        return valor if isinstance(valor, datetime) else None

    @transaction.atomic
    def registrar_documento(self, d: DocumentoNuevo, clase: str, pk: int) -> None:
        crudo = DocumentoCrudo.objects.create(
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
        _modelo(clase).objects.filter(pk=pk).update(documento_crudo=crudo)  # type: ignore[attr-defined]
