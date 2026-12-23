"""Adaptador ORM de la captura de encuestas y de la bandeja de posibles encuestas (E8, sesión 4)."""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from django.apps import apps
from django.db.models import Q
from django.utils import timezone

from veta.entorno.aplicacion.captura_encuestas import CONJUNTO
from veta.entorno.dominio.captura_encuestas import (
    Casa,
    CatalogosEncuesta,
    EntradaFicha,
    EntradaResultado,
)
from veta.entorno.puertos.encuestas import (
    EncuestaRegistrada,
    Estudio,
    PosibleLeida,
    PosibleNueva,
    TextoPorRevisar,
)

from .discurso import DiscursoCambio, Documento, DocumentoTexto, Encuesta, EncuestaResultado, Fragmento
from .encuestas import CasaEncuestadora, PosibleEncuesta
from .verificacion import EscenarioEncuesta, MetricaSerie, PostulacionEncuesta


def _dominio(modelo: str) -> frozenset[str]:
    return frozenset(apps.get_model("plataforma", modelo).objects.values_list("clave", flat=True))


def _actores(claves: Sequence[str]) -> dict[str, int]:
    return dict(
        apps.get_model("plataforma", "Actor").objects.filter(clave__in=claves).values_list("clave", "pk")
    )


def _cambio(clave: str, version_id: int, antes: Mapping[str, Any], despues: Mapping[str, Any]) -> None:
    if antes != despues:
        DiscursoCambio.objects.create(
            tabla="encuesta",
            clave=clave,
            version_id=version_id,
            antes={k: str(v) if v is not None else None for k, v in antes.items()},
            despues={k: str(v) if v is not None else None for k, v in despues.items()},
        )


def _de_veta(e: Encuesta) -> bool:
    return e.primera_version.conjunto.nombre == CONJUNTO  # type: ignore[attr-defined]


def _postulaciones(
    encuesta: Encuesta, resultados: Sequence[EntradaResultado], usuario_id: int | None
) -> None:
    """Sesión 9: en lo capturado en VETA, el formulario manda: lo que ya no trae «postulado por» se borra."""
    deseadas = {(r.escenario, r.actor): r.postulado_por for r in resultados if r.postulado_por}
    ids = _actores([*{a for _, a in deseadas}, *set(deseadas.values())])
    for x in PostulacionEncuesta.objects.filter(encuesta=encuesta).select_related("actor", "postulado_por"):
        clave = (x.escenario, x.actor.clave)  # type: ignore[attr-defined]
        if deseadas.get(clave) != x.postulado_por.clave:  # type: ignore[attr-defined]
            x.delete()
        else:
            del deseadas[clave]
    for (escenario, actor), partido in deseadas.items():
        PostulacionEncuesta.objects.create(
            encuesta=encuesta,
            escenario=escenario,
            actor_id=ids[actor],
            postulado_por_id=ids[partido],
            creado_por=usuario_id,
        )


class RepositorioEncuestasOrm:
    def casas(self) -> list[Casa]:
        return [Casa(c.clave, c.nombre, tuple(c.alias)) for c in CasaEncuestadora.objects.all()]

    def catalogos(self) -> CatalogosEncuesta:
        return CatalogosEncuesta(
            casas={c.clave: c for c in self.casas()},
            escenarios=frozenset(EscenarioEncuesta.objects.values_list("clave", flat=True)),
            actores=frozenset(apps.get_model("plataforma", "Actor").objects.values_list("clave", flat=True)),
            grupos=dict(MetricaSerie.objects.values_list("metrica_id", "grupo_id")),
            metodos=_dominio("DomMetodoEncuesta"),
            registros=_dominio("DomRegistradaAnte"),
            coincidencias=_dominio("DomCoincidenciaMedio"),
            partidos=frozenset(
                apps.get_model("plataforma", "Actor")
                .objects.filter(tipo_id="partido_coalicion")
                .values_list("clave", flat=True)
            ),
        )

    def encuestas(self) -> list[EncuestaRegistrada]:
        salida = []
        for e in Encuesta.objects.select_related("documento", "primera_version__conjunto"):
            fecha = (
                e.levantamiento_fin or e.levantamiento_inicio or (e.documento.fecha if e.documento else None)
            )
            salida.append(
                EncuestaRegistrada(
                    e.encuesta_id, e.casa, fecha, "veta" if _de_veta(e) else "paquete", e.vigente
                )
            )
        return salida

    def fecha_documento(self, doc_id: str) -> date | None:
        return Documento.objects.filter(doc_id=doc_id).values_list("fecha", flat=True).first()

    def resultados_previos(self, clave: str) -> dict[tuple[str, str, str], str]:
        filas = EncuestaResultado.objects.filter(encuesta__encuesta_id=clave).values_list(
            "escenario", "actor__clave", "metrica_id", "resultado_id"
        )
        return {(a, b, c): d for a, b, c, d in filas}

    def guardar(
        self,
        clave: str,
        ficha: EntradaFicha,
        resultados: Sequence[EntradaResultado],
        ids: Sequence[str],
        escenarios_nuevos: Mapping[str, str],
        version_id: int,
        usuario_id: int | None,
    ) -> None:
        for k, nombre in escenarios_nuevos.items():
            EscenarioEncuesta.objects.create(clave=k, nombre=nombre.strip(), creado_por=usuario_id)
        datos = {
            "casa": CasaEncuestadora.objects.get(clave=ficha.casa).nombre,
            "cliente": ficha.cliente or None,
            "levantamiento_inicio": ficha.levantamiento_inicio,
            "levantamiento_fin": ficha.levantamiento_fin,
            "muestra": ficha.muestra,
            "metodo_id": ficha.metodo,
            "margen_error": ficha.margen_error,
            "registrada_ante_id": ficha.registrada_ante,
            "registro_evidencia": ficha.registro_evidencia.strip(),
            "metodologia_publica": ficha.metodologia_publica,
            "fuente_primaria_url": ficha.fuente_primaria_url.strip() or None,
            "documento_id": Documento.objects.get(doc_id=ficha.documento).pk if ficha.documento else None,
            "coincide_medio_id": ficha.coincide_medio,
            "notas": ficha.notas,
        }
        encuesta = Encuesta.objects.filter(encuesta_id=clave).first()
        if encuesta is None:
            encuesta = Encuesta.objects.create(
                encuesta_id=clave,
                version_id=version_id,
                primera_version_id=version_id,
                registro_origen="veta",
                creado_por=usuario_id,
                **datos,
            )
        else:
            antes = {k: getattr(encuesta, k) for k in datos}
            for k, v in datos.items():
                setattr(encuesta, k, v)
            encuesta.version_id = version_id
            encuesta.actualizado_por = usuario_id
            encuesta.save()
            _cambio(clave, version_id, antes, datos)
        actores = _actores([r.actor for r in resultados])
        vigentes = set(ids)
        for r, rid in zip(resultados, ids, strict=True):
            EncuestaResultado.objects.update_or_create(
                resultado_id=rid,
                defaults={
                    "encuesta": encuesta,
                    "escenario": r.escenario,
                    "actor_id": actores[r.actor],
                    "metrica_id": r.metrica,
                    "valor": r.valor,
                    "pagina": r.pagina,
                    "nota": r.nota,
                    "version_id": version_id,
                    "vigente": True,
                    "actualizado_por": usuario_id,
                },
                create_defaults={
                    "encuesta": encuesta,
                    "escenario": r.escenario,
                    "actor_id": actores[r.actor],
                    "metrica_id": r.metrica,
                    "valor": r.valor,
                    "pagina": r.pagina,
                    "nota": r.nota,
                    "version_id": version_id,
                    "primera_version_id": version_id,
                    "vigente": True,
                    "creado_por": usuario_id,
                },
            )
        EncuestaResultado.objects.filter(encuesta=encuesta, vigente=True).exclude(
            resultado_id__in=vigentes
        ).update(vigente=False, version_id=version_id, actualizado_por=usuario_id)
        _postulaciones(encuesta, resultados, usuario_id)

    def retirar(self, clave: str, version_id: int, usuario_id: int | None) -> None:
        Encuesta.objects.filter(encuesta_id=clave).update(
            vigente=False, version_id=version_id, actualizado_por=usuario_id
        )
        EncuestaResultado.objects.filter(encuesta__encuesta_id=clave).update(
            vigente=False, version_id=version_id, actualizado_por=usuario_id
        )

    def anotar(
        self,
        clave: str,
        *,
        coincide_medio: str | None,
        registrada_ante: str | None,
        registro_evidencia: str | None,
        usuario_id: int | None,
    ) -> None:
        cambios: dict[str, Any] = {"actualizado_por": usuario_id}
        if coincide_medio is not None:
            cambios["coincide_medio_id"] = coincide_medio
        if registrada_ante is not None:
            # Anotado en VETA: un paquete nuevo ya no lo cambia (como el estado calculado de las cifras).
            cambios |= {"registrada_ante_id": registrada_ante, "registro_origen": "veta"}
            cambios["registro_evidencia"] = (registro_evidencia or "").strip()
        Encuesta.objects.filter(encuesta_id=clave).update(**cambios)

    def adjuntar_estudio(self, clave: str, estudio: Estudio, usuario_id: int | None) -> None:
        Encuesta.objects.filter(encuesta_id=clave).update(
            estudio_nombre=estudio.nombre,
            estudio_ruta=estudio.ruta,
            estudio_sha256=estudio.sha256,
            estudio_paginas=estudio.paginas,
            actualizado_por=usuario_id,
        )

    def estudio(self, clave: str) -> Estudio | None:
        e = Encuesta.objects.filter(encuesta_id=clave).first()
        if e is None or not e.estudio_ruta or not e.estudio_sha256:
            return None
        return Estudio(e.estudio_nombre, e.estudio_ruta, e.estudio_sha256, e.estudio_paginas or 0)

    # ---- bandeja

    def por_revisar(self) -> list[TextoPorRevisar]:
        textos = (
            DocumentoTexto.objects.filter(es_representante=True, posible_encuesta__isnull=True)
            .select_related("documento", "documento_crudo")
            .order_by("pk")
        )
        ligadas = dict(
            Encuesta.objects.filter(documento__isnull=False).values_list("documento_id", "encuesta_id")
        )
        fragmentos: dict[int, list[str]] = {}
        for tid, texto in (
            Fragmento.objects.filter(documento_texto__in=textos)
            .order_by("documento_texto", "orden")
            .values_list("documento_texto_id", "texto")
        ):
            fragmentos.setdefault(tid, []).append(texto)
        salida = []
        for t in textos:
            doc, crudo = t.documento, t.documento_crudo
            doc_id = doc.doc_id if doc else crudo.doc_id  # type: ignore[union-attr]
            titulo = doc.titulo if doc else crudo.titulo  # type: ignore[union-attr]
            if doc:
                fecha: date | None = doc.fecha
            else:
                fecha = crudo.fecha_publicacion.date() if crudo and crudo.fecha_publicacion else None
            texto = "\n".join([titulo, *fragmentos.get(t.pk, [])])
            salida.append(TextoPorRevisar(t.pk, doc_id, fecha, texto, ligadas.get(doc.pk) if doc else None))
        return salida

    def guardar_posibles(self, nuevas: Sequence[PosibleNueva]) -> int:
        ids = dict(
            Encuesta.objects.filter(encuesta_id__in=[n.encuesta for n in nuevas if n.encuesta]).values_list(
                "encuesta_id", "pk"
            )
        )
        PosibleEncuesta.objects.bulk_create(
            [
                PosibleEncuesta(
                    documento_texto_id=n.texto_id,
                    terminos=list(n.deteccion.terminos),
                    casas=list(n.deteccion.casas),
                    porcentajes=n.deteccion.porcentajes,
                    estado="ya_registrada" if n.encuesta else "pendiente",
                    encuesta_id=ids.get(n.encuesta) if n.encuesta else None,
                    revisado_en=timezone.now() if n.encuesta else None,
                )
                for n in nuevas
            ],
            ignore_conflicts=True,
        )
        return len(nuevas)

    def _leidas(self, filtro: Q) -> list[PosibleLeida]:
        salida = []
        consulta = PosibleEncuesta.objects.filter(filtro).select_related(
            "documento_texto__documento__medio", "documento_texto__documento_crudo__medio", "encuesta"
        )
        for p in consulta:
            doc, crudo = p.documento_texto.documento, p.documento_texto.documento_crudo
            fecha: date | None
            if doc is not None:
                doc_id, titulo, fecha, medio, url = doc.doc_id, doc.titulo, doc.fecha, doc.medio, doc.url
            elif crudo is not None:
                fecha = crudo.fecha_publicacion.date() if crudo.fecha_publicacion else None
                doc_id, titulo, medio, url = crudo.doc_id, crudo.titulo, crudo.medio, crudo.url
            else:  # la tabla exige uno de los dos (documento_texto_con_origen)
                continue
            salida.append(
                PosibleLeida(
                    posible_id=p.pk,
                    doc_id=doc_id,
                    titulo=titulo,
                    fecha=fecha,
                    medio=medio.nombre if medio else None,
                    medio_propio=bool(medio and medio.es_propio),
                    url=url,
                    terminos=tuple(p.terminos),
                    casas=tuple(p.casas),
                    porcentajes=p.porcentajes,
                    estado=p.estado,
                    encuesta=p.encuesta.encuesta_id if p.encuesta else None,
                    motivo_descarte=p.motivo_descarte,
                    revisado_en=p.revisado_en,
                )
            )
        return sorted(salida, key=lambda x: (x.fecha or date.min, x.posible_id), reverse=True)

    def posibles(self, estado: str | None) -> list[PosibleLeida]:
        return self._leidas(Q(estado=estado) if estado else Q())

    def posible(self, posible_id: int) -> PosibleLeida | None:
        leidas = self._leidas(Q(pk=posible_id))
        return leidas[0] if leidas else None

    def resolver_posible(
        self, posible_id: int, estado: str, encuesta: str | None, motivo: str, usuario_id: int | None
    ) -> None:
        pk = Encuesta.objects.get(encuesta_id=encuesta).pk if encuesta else None
        PosibleEncuesta.objects.filter(pk=posible_id).update(
            estado=estado,
            encuesta_id=pk,
            motivo_descarte=motivo,
            revisado_por=usuario_id if estado != "pendiente" else None,
            revisado_en=timezone.now() if estado != "pendiente" else None,
            actualizado_por=usuario_id,
        )

    def posible_pendiente_de(self, doc_id: str) -> int | None:
        return (
            PosibleEncuesta.objects.filter(estado="pendiente")
            .filter(
                Q(documento_texto__documento__doc_id=doc_id)
                | Q(documento_texto__documento_crudo__doc_id=doc_id)
            )
            .values_list("pk", flat=True)
            .first()
        )
