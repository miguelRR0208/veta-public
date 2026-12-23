"""Lo que leen las propuestas de números: actores, fragmentos de la nota y encuestas para medir (E8, sesión
6)."""

from django.apps import apps

from veta.entorno.adaptadores.orm.discurso import (
    DocumentoTexto,
    Encuesta,
    EncuestaResultado,
    Fragmento,
)
from veta.entorno.dominio.propuestas_encuesta import ActorConocido, FragmentoTexto, ResultadoConocido
from veta.entorno.puertos.propuestas import EncuestaParaMedir


def _fragmentos_de(documento_ids: list[int]) -> dict[int, list[FragmentoTexto]]:
    textos = dict(
        DocumentoTexto.objects.filter(documento_id__in=documento_ids, es_representante=True).values_list(
            "pk", "documento_id"
        )
    )
    salida: dict[int, list[FragmentoTexto]] = {d: [] for d in documento_ids}
    for tid, localizador, texto in (
        Fragmento.objects.filter(documento_texto_id__in=textos)
        .order_by("documento_texto", "orden")
        .values_list("documento_texto_id", "localizador", "texto")
    ):
        salida[textos[tid]].append(FragmentoTexto(localizador, texto))
    return salida


class FuentesPropuestasOrm:
    def actores(self) -> list[ActorConocido]:
        actor = apps.get_model("plataforma", "Actor")
        return [
            ActorConocido(clave, nombre, tipo, tuple(patrones or ()))
            for clave, nombre, tipo, patrones in actor.objects.filter(activo=True).values_list(
                "clave", "nombre", "tipo_id", "patrones_busqueda"
            )
        ]

    def fragmentos(self, doc_id: str) -> list[FragmentoTexto] | None:
        documento = apps.get_model("entorno", "Documento").objects.filter(doc_id=doc_id).first()
        if documento is None:
            return None
        return _fragmentos_de([documento.pk])[documento.pk]

    def para_medir(self) -> list[EncuestaParaMedir]:
        encuestas = list(
            Encuesta.objects.filter(vigente=True, documento__isnull=False).order_by("encuesta_id")
        )
        fragmentos = _fragmentos_de([int(e.documento_id) for e in encuestas if e.documento_id])
        resultados: dict[int, list[ResultadoConocido]] = {}
        for encuesta, actor, metrica, valor in EncuestaResultado.objects.filter(
            encuesta__in=encuestas, vigente=True
        ).values_list("encuesta_id", "actor__clave", "metrica_id", "valor"):
            resultados.setdefault(encuesta, []).append(ResultadoConocido(actor, metrica, valor))
        return [
            EncuestaParaMedir(
                e.encuesta_id,
                fragmentos.get(int(e.documento_id or 0), []),
                resultados.get(e.pk, []),
                e.estudio_ruta or None,
            )
            for e in encuestas
        ]
