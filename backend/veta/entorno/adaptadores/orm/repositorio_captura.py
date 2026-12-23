"""Repositorio ORM de la captura por fragmento y lector de la demanda ciudadana (E10, sesión 2).

Todo es público (sin `campana_id`). Cada método que escribe es atómico; el caso de uso lo envuelve con su
evento en una transacción mayor (la API). Los catálogos de plataforma se leen con `apps.get_model`, como el
importador de E2 (un módulo no importa los adaptadores de otro).
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from typing import Any

from django.apps import apps
from django.db import connection, transaction
from django.db.models import Count, Q
from django.utils import timezone

from veta.entorno.dominio.captura import (
    TEMA_POR_CLASIFICAR,
    AfirmacionEvaluada,
    EntradaAfirmacion,
    EntradaPercepcion,
    EntradaSenal,
    Marca,
    PercepcionEvaluada,
    limpiar_asunto,
)
from veta.entorno.dominio.lotes import (
    TIPO_DE_DOCUMENTO,
    DocumentoParaLote,
    formato_de_documento,
    formato_de_ficha,
    tipo_de_lote,
)
from veta.entorno.puertos.captura import (
    AfirmacionCapturada,
    CandidatoLote,
    DocumentoEnLote,
    FragmentoCaptura,
    LoteDetalle,
    LoteResumen,
    Opcion,
    OpcionesCaptura,
    PercepcionCapturada,
    SenalCapturada,
    SenalesMunicipio,
    SenalReciente,
    TemaDemanda,
)

from .conversacion import AfirmacionSector, Sector
from .discurso import (
    Afirmacion,
    AfirmacionActorMencionado,
    AfirmacionBlanco,
    AfirmacionMunicipio,
    Blanco,
    CifraCitada,
    Documento,
    DocumentoTexto,
    Fragmento,
    TemaDiscurso,
)
from .recoleccion import (
    ArchivoPropio,
    DemandaCiudadana,
    DocumentoCrudo,
    DocumentoCrudoBusqueda,
    LoteCaptura,
    LoteDocumento,
    Percepcion,
    ValorPropuesto,
    VideoCola,
)


def _dominio(modelo: str) -> tuple[Opcion, ...]:
    m = apps.get_model("plataforma", modelo)
    return tuple(
        Opcion(c, n)
        for c, n in m.objects.filter(activo=True).order_by("orden").values_list("clave", "nombre")
    )


_ROTULO_TONO = {"favorable": "Favorable", "desfavorable": "Desfavorable", "mixto": "Mixto"}
_ROTULO_QUIEN = {
    "ciudadania": "Ciudadanía",
    "organizacion": "Organización",
    "politico": "Político",
    "columnista": "Columnista",
    "medio": "Medio",
    "partido_propio": "Partido propio",
}


def _asuntos_usados() -> tuple[Opcion, ...]:
    """Asuntos distintos de demanda y percepción vigentes, con su tema, para sugerirlos y reutilizarlos."""
    vistos: dict[tuple[str, str], None] = {}
    for modelo in (DemandaCiudadana, Percepcion):
        filas = (
            modelo.objects.filter(vigente=True)
            .exclude(asunto="")
            .values_list("asunto", "tema__clave")
            .distinct()
        )
        for asunto, tema in filas:
            vistos.setdefault((asunto, tema), None)
    return tuple(Opcion(a, a, t) for a, t in sorted(vistos))


def _actor_id(clave: str) -> int:
    return int(apps.get_model("plataforma", "Actor").objects.values_list("pk", flat=True).get(clave=clave))


def _marcas(texto: DocumentoTexto) -> tuple[Marca, ...]:
    return tuple(
        Marca(str(m["localizador"]), int(m["inicio"]), int(m["fin"]))
        for m in texto.por_revisar_anonimizacion or []
    )


def _crudo(texto: DocumentoTexto) -> Any:
    if texto.documento_crudo is None:
        raise LookupError("El texto no tiene original de VETA")
    return texto.documento_crudo


def _oro(texto: DocumentoTexto) -> Documento:
    if texto.documento is None:
        raise LookupError("El texto todavía no sube a oro (no está en un lote)")
    return texto.documento


def _fecha(valor: Any) -> date:
    return timezone.localdate(valor) if timezone.is_aware(valor) else valor.date()


def _ficha_de(crudo: DocumentoCrudo) -> tuple[str, int | None] | None:
    """(formato, actor principal) de un video de la bandeja o de un archivo propio (E10, sesión 4)."""
    video = VideoCola.objects.filter(documento_crudo=crudo).first()
    if video is not None:
        texto = f"{video.canal} {video.titulo}"
        return formato_de_ficha(str(video.tipo_id), texto, es_audio=True), video.actor_principal_id
    archivo = ArchivoPropio.objects.filter(documento_crudo=crudo).first()
    if archivo is not None:
        es_audio = archivo.clase == "audio"
        return formato_de_ficha(
            str(archivo.tipo_id), archivo.titulo, es_audio=es_audio
        ), archivo.actor_principal_id
    return None


class RepositorioCapturaOrm:
    # ------------------------------------------------------------------------------------------ catálogos

    def opciones(self) -> OpcionesCaptura:
        temas = tuple(
            Opcion(t.clave, t.descripcion, t.ambito)
            for t in TemaDiscurso.objects.filter(vigente=True)
            .exclude(clave=TEMA_POR_CLASIFICAR)
            .order_by("descripcion")
        )
        blancos = tuple(
            Opcion(b.clave, b.descripcion or b.clave, b.tipo_id)
            for b in Blanco.objects.filter(vigente=True).order_by("tipo", "clave")
        )
        return OpcionesCaptura(
            temas=temas,
            blancos=blancos,
            formas=_dominio("DomFormaAfirmacion"),
            tipos=_dominio("DomTipoAfirmacion"),
            concreciones=_dominio("DomConcrecion"),
            confianzas=_dominio("DomConfianzaHablante"),
            tipos_senal=_dominio("DomTipoSenal"),
            formulada_por=_dominio("DomFormulaSenal"),
            sectores=tuple(
                Opcion(x.clave, x.nombre, None)
                for x in Sector.objects.filter(vigente=True).order_by("nombre")
            ),
            asuntos=_asuntos_usados(),
            tonos_percepcion=tuple(Opcion(c, n) for c, n in _ROTULO_TONO.items()),
            quien_percepcion=tuple(Opcion(c, n) for c, n in _ROTULO_QUIEN.items()),
        )

    # ------------------------------------------------------------------------------------------ lotes

    def candidatos(self) -> list[CandidatoLote]:
        salida = []
        de_demanda = set(
            DocumentoCrudoBusqueda.objects.filter(busqueda__tipo_id="municipio_tema").values_list(
                "documento_crudo_id", flat=True
            )
        )
        for t in DocumentoTexto.objects.filter(documento_crudo__isnull=False).select_related(
            "documento_crudo"
        ):
            crudo = _crudo(t)
            niveles = {
                actor: str(v.get("nivel")) for actor, v in (t.relevancia or {}).items() if isinstance(v, dict)
            }
            salida.append(
                CandidatoLote(
                    t.pk,
                    tipo_de_lote(crudo.mecanismo_id),
                    DocumentoParaLote(
                        crudo.doc_id,
                        niveles,
                        t.es_representante,
                        t.palabras > 0,
                        t.palabras,
                        por_demanda=crudo.pk in de_demanda,
                    ),
                )
            )
        return salida

    def _importados(self) -> set[str]:
        """Lo que ya leyó el prototipo: documentos de oro que llegaron en un paquete (sin original)."""
        return set(Documento.objects.filter(documento_crudo__isnull=True).values_list("doc_id", flat=True))

    def _en_lote(self, solo_con_texto: bool) -> set[str]:
        filas = LoteDocumento.objects.all()
        if solo_con_texto:
            filas = filas.filter(solo_titular=False)
        return set(filas.values_list("documento_texto__documento_crudo__doc_id", flat=True)) - {None}

    def ya_leidos_con_texto(self) -> set[str]:
        return self._en_lote(True) | self._importados()

    def ya_en_lote(self) -> set[str]:
        return self._en_lote(False) | self._importados()

    def ids_de_lotes(self) -> list[str]:
        return list(LoteCaptura.objects.values_list("lote_id", flat=True))

    def _subir_a_oro(self, texto: DocumentoTexto, tipo: str) -> str | None:
        """Crea `oro.documento` con la versión de su texto. Devuelve un aviso si no se puede."""
        crudo = _crudo(texto)
        if texto.documento_id is not None:
            return None
        if crudo.medio_id is None:
            return f"{crudo.doc_id}: sin medio en el catálogo (clasifícalo para que entre a un lote)"
        if Documento.objects.filter(doc_id=crudo.doc_id).exists():
            return f"{crudo.doc_id}: ya existe en oro (llegó en un paquete del prototipo)"
        formato = formato_de_documento(tipo, texto.tipo_pieza_id)
        actor_id = None
        ficha = _ficha_de(crudo)
        if ficha is not None:
            formato, actor_id = ficha
        dudosa = crudo.fecha_publicacion is None
        fecha = _fecha(crudo.fecha_obtencion or timezone.now()) if dudosa else _fecha(crudo.fecha_publicacion)
        texto.documento = Documento.objects.create(
            doc_id=crudo.doc_id,
            tipo_id=TIPO_DE_DOCUMENTO[tipo],
            medio_id=crudo.medio_id,
            formato_id=formato,
            actor_principal_id=actor_id,
            fecha=fecha,
            fecha_dudosa=dudosa,
            titulo=crudo.titulo,
            url=crudo.url,
            documento_crudo=crudo,
            version_id=texto.version_id,
            primera_version_id=texto.version_id,
            vigente=True,
        )
        texto.save(update_fields=["documento", "actualizado_en"])
        return None

    @transaction.atomic
    def crear_lote(
        self,
        lote_id: str,
        tipo: str,
        piezas: Sequence[tuple[int, int]],
        titulares: Sequence[int],
        usuario_id: int | None,
    ) -> tuple[bool, list[str]]:
        textos = DocumentoTexto.objects.select_related("documento_crudo").in_bulk(
            [p for p, _ in piezas] + list(titulares)
        )
        avisos: list[str] = []
        entran: list[tuple[int, int, bool]] = []
        for pk, palabras, titular in [(p, n, False) for p, n in piezas] + [(p, 0, True) for p in titulares]:
            aviso = self._subir_a_oro(textos[pk], tipo)
            if aviso:
                avisos.append(aviso)
            else:
                entran.append((pk, palabras, titular))
        if not any(not titular for _, _, titular in entran):
            return False, avisos
        lote = LoteCaptura.objects.create(
            lote_id=lote_id,
            tipo_id=tipo,
            palabras=sum(p for _, p, _ in entran),
            creado_por=usuario_id,
        )
        LoteDocumento.objects.bulk_create(
            LoteDocumento(
                lote=lote,
                documento_texto_id=pk,
                orden=i,
                palabras=palabras,
                solo_titular=titular,
                creado_por=usuario_id,
            )
            for i, (pk, palabras, titular) in enumerate(entran, 1)
        )
        return True, avisos

    def _resumenes(self, filtro: Q) -> list[LoteResumen]:
        lotes = LoteCaptura.objects.filter(filtro).annotate(
            n_docs=Count("documentos", distinct=True),
            n_pendientes=Count(
                "documentos",
                filter=Q(documentos__estado="pendiente", documentos__solo_titular=False),
                distinct=True,
            ),
        )
        afirmaciones: dict[int, int] = dict(
            Afirmacion.objects.filter(vigente=True, lote_captura__in=lotes)
            .values("lote_captura")
            .annotate(n=Count("id"))
            .values_list("lote_captura", "n")
        )
        senales: dict[int, int] = {
            int(k): int(n)
            for k, n in DemandaCiudadana.objects.filter(vigente=True, lote__in=lotes)
            .values("lote")
            .annotate(n=Count("id"))
            .values_list("lote", "n")
        }
        return [
            LoteResumen(
                lote_id=x.lote_id,
                tipo=x.tipo_id,
                estado=str(x.estado_id),
                palabras=x.palabras,
                documentos=x.n_docs,
                pendientes=x.n_pendientes,
                afirmaciones=afirmaciones.get(int(x.pk), 0),
                senales=senales.get(int(x.pk), 0),
                creado_en=timezone.localdate(x.creado_en),
            )
            for x in lotes.order_by("-creado_en", "-lote_id")
        ]

    def lotes(self) -> list[LoteResumen]:
        return self._resumenes(Q())

    def _documento_en_lote(self, ld: LoteDocumento) -> DocumentoEnLote:
        texto = ld.documento_texto
        doc = _oro(texto)
        afirmaciones = (
            Afirmacion.objects.filter(documento=doc, lote_captura=ld.lote, vigente=True)
            .select_related("actor", "tema")
            .prefetch_related(
                "municipios",
                "blancos__blanco",
                "mencionados__actor",
                "valores_propuestos",
                "sectores__sector",
            )
            .order_by("afirmacion_id")
        )
        senales = (
            DemandaCiudadana.objects.filter(documento=doc, lote=ld.lote, vigente=True)
            .select_related("tema", "fragmento")
            .order_by("id")
        )
        percepciones = (
            Percepcion.objects.filter(documento=doc, lote=ld.lote, vigente=True)
            .select_related("tema", "fragmento")
            .order_by("id")
        )
        return DocumentoEnLote(
            doc_id=doc.doc_id,
            orden=ld.orden,
            estado=str(ld.estado_id),
            solo_titular=ld.solo_titular,
            tipo=doc.tipo_id,
            titulo=doc.titulo,
            fecha=doc.fecha,
            fecha_dudosa=doc.fecha_dudosa,
            url=doc.url,
            medio=doc.medio.nombre,
            medio_propio=doc.medio.es_propio,
            palabras=ld.palabras,
            fragmentos=tuple(
                FragmentoCaptura(f.localizador, f.texto, f.dudoso) for f in texto.fragmentos.order_by("orden")
            ),
            marcas=_marcas(texto),
            afirmaciones=tuple(
                AfirmacionCapturada(
                    afirmacion_id=a.afirmacion_id,
                    actor=a.actor.clave,
                    localizador=a.localizador,
                    forma=a.forma_id,
                    texto=a.texto,
                    tema=a.tema.clave,
                    tipo=a.tipo_id,
                    concrecion=a.concrecion_id,
                    estado_verificacion=a.estado_verificacion_id,
                    coincidencia=a.coincidencia_cita,
                    municipios=tuple(m.cvegeo for m in a.municipios.all()),
                    blancos=tuple(b.blanco.clave for b in a.blancos.all()),
                    mencionados=tuple(m.actor.clave for m in a.mencionados.all()),
                    propuestos=tuple((v.campo, v.valor) for v in a.valores_propuestos.all()),
                    cifras=CifraCitada.objects.filter(afirmacion=a, vigente=True).count(),
                    # `sectores` es el related_name de AfirmacionSector (conversacion.py); el plugin de
                    # mypy no ve esa relación inversa declarada en otro archivo.
                    sectores=tuple(x.sector.clave for x in a.sectores.all()),  # type: ignore[attr-defined]
                )
                for a in afirmaciones
            ),
            senales=tuple(
                SenalCapturada(
                    s.pk,
                    s.tipo_id,
                    s.tema.clave,
                    s.cvegeo,
                    str(s.formulada_por_id),
                    s.fragmento.localizador if s.fragmento else None,
                    s.asunto,
                )
                for s in senales
            ),
            percepciones=tuple(
                PercepcionCapturada(
                    percepcion_id=p.pk,
                    localizador=p.fragmento.localizador if p.fragmento else None,
                    cvegeo=p.cvegeo,
                    sobre=p.sobre,
                    tono=p.tono,
                    quien=p.quien,
                    tema=p.tema.clave,
                    asunto=p.asunto,
                    cita=p.cita,
                    cita_coincide=p.cita_coincide,
                )
                for p in percepciones
            ),
        )

    def _lote_documentos(self) -> Any:
        return LoteDocumento.objects.select_related("lote", "documento_texto__documento__medio")

    def lote(self, lote_id: str) -> LoteDetalle | None:
        resumen = self._resumenes(Q(lote_id=lote_id))
        if not resumen:
            return None
        filas = self._lote_documentos().filter(lote__lote_id=lote_id).order_by("orden")
        return LoteDetalle(resumen[0], tuple(self._documento_en_lote(ld) for ld in filas))

    def _ld(self, lote_id: str, doc_id: str) -> LoteDocumento | None:
        return (  # type: ignore[no-any-return]
            self._lote_documentos()
            .filter(lote__lote_id=lote_id, documento_texto__documento__doc_id=doc_id)
            .first()
        )

    def _requerido(self, lote_id: str, doc_id: str) -> LoteDocumento:
        ld = self._ld(lote_id, doc_id)
        if ld is None:
            raise LookupError(f"El documento «{doc_id}» no está en el lote «{lote_id}»")
        return ld

    def documento(self, lote_id: str, doc_id: str) -> DocumentoEnLote | None:
        ld = self._ld(lote_id, doc_id)
        return None if ld is None else self._documento_en_lote(ld)

    def estado_de_lote(self, lote_id: str) -> str | None:
        return LoteCaptura.objects.filter(lote_id=lote_id).values_list("estado", flat=True).first()

    def cambiar_estado_lote(self, lote_id: str, estado: str) -> None:
        LoteCaptura.objects.filter(lote_id=lote_id).update(estado_id=estado, actualizado_en=timezone.now())

    def _capturado(self, lote_id: str, doc_id: str) -> None:
        self.marcar_documento(lote_id, doc_id, "capturado")
        LoteCaptura.objects.filter(lote_id=lote_id, estado="pendiente").update(
            estado_id="en_captura", actualizado_en=timezone.now()
        )

    # ------------------------------------------------------------------------------------------ afirmaciones

    def ids_de_afirmaciones(self, lote_id: str) -> list[str]:
        return list(
            Afirmacion.objects.filter(afirmacion_id__startswith=f"{lote_id}-").values_list(
                "afirmacion_id", flat=True
            )
        )

    @transaction.atomic
    def guardar_afirmacion(
        self,
        lote_id: str,
        doc_id: str,
        afirmacion_id: str,
        entrada: EntradaAfirmacion,
        evaluada: AfirmacionEvaluada,
        usuario_id: int | None,
    ) -> None:
        ld = self._requerido(lote_id, doc_id)
        doc = _oro(ld.documento_texto)
        if evaluada.tema == TEMA_POR_CLASIFICAR:
            tema, _ = TemaDiscurso.objects.get_or_create(
                clave=TEMA_POR_CLASIFICAR,
                defaults={"descripcion": "Por clasificar", "version": None, "primera_version": None},
            )
        else:
            tema = TemaDiscurso.objects.get(clave=evaluada.tema)
        a = Afirmacion.objects.create(
            afirmacion_id=afirmacion_id,
            lote_id=lote_id,
            lote_captura=ld.lote,
            documento=doc,
            fragmento=Fragmento.objects.filter(
                documento_texto=ld.documento_texto, localizador=entrada.localizador
            ).first(),
            localizador=entrada.localizador,
            actor_id=_actor_id(entrada.actor),
            forma_id=entrada.forma,
            hablante_confianza_id=evaluada.hablante_confianza,
            texto=entrada.texto.strip(),
            tema=tema,
            subtema=entrada.subtema.strip(),
            tipo_id=entrada.tipo,
            concrecion_id=entrada.concrecion,
            datos_citados=entrada.datos_citados.strip(),
            estado_verificacion_id=evaluada.estado_verificacion,
            notas=entrada.notas.strip(),
            origen_registro_id="persona",
            capturado_por=usuario_id,
            coincidencia_cita=evaluada.coincidencia,
            version_id=doc.version_id,
            primera_version_id=doc.version_id,
            vigente=True,
            creado_por=usuario_id,
        )
        AfirmacionMunicipio.objects.bulk_create(
            AfirmacionMunicipio(afirmacion=a, cvegeo=m) for m in evaluada.municipios
        )
        AfirmacionActorMencionado.objects.bulk_create(
            AfirmacionActorMencionado(afirmacion=a, actor_id=_actor_id(c)) for c in evaluada.mencionados
        )
        AfirmacionBlanco.objects.bulk_create(
            AfirmacionBlanco(afirmacion=a, blanco=Blanco.objects.get(clave=b)) for b in evaluada.blancos
        )
        AfirmacionSector.objects.bulk_create(
            AfirmacionSector(afirmacion=a, sector=Sector.objects.get(clave=x), creado_por=usuario_id)
            for x in evaluada.sectores
        )
        ValorPropuesto.objects.bulk_create(
            ValorPropuesto(afirmacion=a, campo=c, valor=v, propuesto_por=usuario_id, creado_por=usuario_id)
            for c, v in evaluada.propuestos
        )
        CifraCitada.objects.bulk_create(
            CifraCitada(
                cifra_id=f"{afirmacion_id}-c{i}",
                afirmacion=a,
                indicador_texto=c.indicador.strip(),
                valor=c.valor,
                valor_maximo=c.valor_maximo,
                unidad=c.unidad.strip(),
                periodo_referido=c.periodo.strip() or None,
                estado_id="por_verificar",
                version_id=doc.version_id,
                primera_version_id=doc.version_id,
                creado_por=usuario_id,
            )
            for i, c in enumerate(entrada.cifras, 1)
        )
        self._capturado(lote_id, doc_id)

    def afirmacion_de_lote(self, afirmacion_id: str) -> tuple[str, str, bool] | None:
        fila = (
            Afirmacion.objects.filter(afirmacion_id=afirmacion_id, lote_captura__isnull=False)
            .values_list("lote_captura__lote_id", "documento__doc_id", "vigente")
            .first()
        )
        return None if fila is None else (str(fila[0]), str(fila[1]), bool(fila[2]))

    @transaction.atomic
    def retirar_afirmacion(self, afirmacion_id: str) -> None:
        CifraCitada.objects.filter(afirmacion__afirmacion_id=afirmacion_id).update(
            vigente=False, actualizado_en=timezone.now()
        )
        Afirmacion.objects.filter(afirmacion_id=afirmacion_id).update(
            vigente=False, actualizado_en=timezone.now()
        )

    # ------------------------------------------------------------------------------------------ señales

    @transaction.atomic
    def guardar_senales(
        self,
        lote_id: str,
        doc_id: str,
        entrada: EntradaSenal,
        municipios: Sequence[str],
        usuario_id: int | None,
    ) -> list[int]:
        ld = self._requerido(lote_id, doc_id)
        doc = _oro(ld.documento_texto)
        fragmento = (
            None
            if entrada.localizador is None
            else Fragmento.objects.get(documento_texto=ld.documento_texto, localizador=entrada.localizador)
        )
        tema = TemaDiscurso.objects.get(clave=entrada.tema)
        creadas = [
            DemandaCiudadana.objects.create(
                documento=doc,
                fragmento=fragmento,
                tipo_id=entrada.tipo,
                tema=tema,
                cvegeo=cvegeo,
                formulada_por_id=entrada.formulada_por,
                asunto=limpiar_asunto(entrada.asunto),
                fecha=doc.fecha,
                lote=ld.lote,
                origen_registro_id="persona",
                capturado_por=usuario_id,
                creado_por=usuario_id,
            )
            for cvegeo in municipios
        ]
        self._capturado(lote_id, doc_id)
        return [s.pk for s in creadas]

    def senal_de_lote(self, senal_id: int) -> tuple[str, str, bool] | None:
        fila = (
            DemandaCiudadana.objects.filter(pk=senal_id, lote__isnull=False)
            .values_list("lote__lote_id", "documento__doc_id", "vigente")
            .first()
        )
        return None if fila is None else (str(fila[0]), str(fila[1]), bool(fila[2]))

    def retirar_senal(self, senal_id: int) -> None:
        DemandaCiudadana.objects.filter(pk=senal_id).update(vigente=False, actualizado_en=timezone.now())

    # ------------------------------------------------------------------------------------------ percepciones

    @transaction.atomic
    def guardar_percepcion(
        self,
        lote_id: str,
        doc_id: str,
        entrada: EntradaPercepcion,
        evaluada: PercepcionEvaluada,
        usuario_id: int | None,
    ) -> int:
        ld = self._requerido(lote_id, doc_id)
        doc = _oro(ld.documento_texto)
        p = Percepcion.objects.create(
            documento=doc,
            fragmento=Fragmento.objects.get(
                documento_texto=ld.documento_texto, localizador=entrada.localizador
            ),
            cvegeo=evaluada.municipio,
            sobre=entrada.sobre,
            tono=entrada.tono,
            quien=entrada.quien,
            tema=TemaDiscurso.objects.get(clave=entrada.tema),
            asunto=evaluada.asunto,
            cita=evaluada.cita,
            cita_coincide=evaluada.cita_coincide,
            fecha=doc.fecha,
            lote=ld.lote,
            origen_registro_id="persona",
            creado_por=usuario_id,
        )
        self._capturado(lote_id, doc_id)
        return int(p.pk)

    def percepcion_de_lote(self, percepcion_id: int) -> tuple[str, str, bool] | None:
        fila = (
            Percepcion.objects.filter(pk=percepcion_id, lote__isnull=False)
            .values_list("lote__lote_id", "documento__doc_id", "vigente")
            .first()
        )
        return None if fila is None else (str(fila[0]), str(fila[1]), bool(fila[2]))

    def retirar_percepcion(self, percepcion_id: int) -> None:
        Percepcion.objects.filter(pk=percepcion_id).update(vigente=False, actualizado_en=timezone.now())

    # ------------------------------------------------------------------------------------------ documentos

    def marcar_documento(self, lote_id: str, doc_id: str, estado: str) -> None:
        LoteDocumento.objects.filter(lote__lote_id=lote_id, documento_texto__documento__doc_id=doc_id).update(
            estado_id=estado, actualizado_en=timezone.now()
        )

    def vigentes_en_documento(self, lote_id: str, doc_id: str) -> int:
        filtro = {"documento__doc_id": doc_id, "vigente": True}
        return (
            Afirmacion.objects.filter(lote_captura__lote_id=lote_id, **filtro).count()
            + DemandaCiudadana.objects.filter(lote__lote_id=lote_id, **filtro).count()
            + Percepcion.objects.filter(lote__lote_id=lote_id, **filtro).count()
        )

    @transaction.atomic
    def guardar_fragmento(
        self,
        lote_id: str,
        doc_id: str,
        localizador: str,
        texto: str,
        marcas: Sequence[Marca],
        reemplazos: int,
    ) -> None:
        ld = self._requerido(lote_id, doc_id)
        dt = ld.documento_texto
        Fragmento.objects.filter(documento_texto=dt, localizador=localizador).update(
            texto=texto, actualizado_en=timezone.now()
        )
        dt.por_revisar_anonimizacion = [asdict(m) for m in marcas]
        dt.personas_anonimizadas += reemplazos
        dt.save(update_fields=["por_revisar_anonimizacion", "personas_anonimizadas", "actualizado_en"])


# ---------------------------------------------------------------------------------------------- demanda

_DEMANDA = """
SELECT tema_clave, tema_descripcion, tema_ambito, tipo, documento_id, fecha, medio_propio, senales
FROM lectura.demanda_municipio
WHERE cvegeo = %s AND (%s::date IS NULL OR fecha >= %s::date)
"""


class LectorDemandaOrm:
    """Lee `lectura.demanda_municipio` (conteos) y las señales más recientes de oro."""

    def demanda_municipio(self, cvegeo: str, desde: date | None, limite: int) -> SenalesMunicipio:
        with connection.cursor() as cursor:
            cursor.execute(_DEMANDA, [cvegeo, desde, desde])
            filas = cursor.fetchall()
        docs: set[int] = set()
        propios: set[int] = set()
        por_tema: dict[str, dict[str, Any]] = {}
        por_mes: dict[str, tuple[set[int], set[int]]] = defaultdict(lambda: (set(), set()))
        senales = 0
        fechas: list[date] = []
        for tema, descripcion, ambito, tipo, doc, fecha, propio, n in filas:
            senales += n
            docs.add(doc)
            fechas.append(fecha)
            t = por_tema.setdefault(
                tema,
                {
                    "descripcion": descripcion,
                    "ambito": ambito,
                    "docs": set(),
                    "propios": set(),
                    "tipos": defaultdict(set),
                },
            )
            t["docs"].add(doc)
            t["tipos"][tipo].add(doc)
            mes = por_mes[fecha.strftime("%Y-%m")]
            mes[0].add(doc)
            if propio:
                propios.add(doc)
                t["propios"].add(doc)
                mes[1].add(doc)
        orden_tipos = [o.clave for o in _dominio("DomTipoSenal")]
        temas = sorted(
            (
                TemaDemanda(
                    clave=clave,
                    descripcion=t["descripcion"],
                    ambito=t["ambito"],
                    documentos=len(t["docs"]),
                    en_medio_propio=len(t["propios"]),
                    por_tipo=tuple(
                        (tipo, len(t["tipos"][tipo])) for tipo in orden_tipos if tipo in t["tipos"]
                    ),
                )
                for clave, t in por_tema.items()
            ),
            key=lambda x: (-x.documentos, x.descripcion),
        )
        recientes_qs = (
            DemandaCiudadana.objects.filter(cvegeo=cvegeo, vigente=True, documento__vigente=True)
            .select_related("tema", "documento__medio", "fragmento")
            .order_by("-fecha", "-id")
        )
        if desde is not None:
            recientes_qs = recientes_qs.filter(fecha__gte=desde)
        recientes = tuple(
            SenalReciente(
                senal_id=s.pk,
                tipo=s.tipo_id,
                tema=s.tema.clave,
                tema_descripcion=s.tema.descripcion,
                formulada_por=str(s.formulada_por_id),
                fecha=s.fecha,
                doc_id=s.documento.doc_id,
                titulo=s.documento.titulo,
                medio=s.documento.medio.nombre,
                medio_propio=s.documento.medio.es_propio,
                localizador=s.fragmento.localizador if s.fragmento else None,
            )
            for s in recientes_qs[:limite]
        )
        return SenalesMunicipio(
            cvegeo=cvegeo,
            desde=desde,
            senales=senales,
            documentos=len(docs),
            en_medio_propio=len(propios),
            primera_fecha=min(fechas, default=None),
            ultima_fecha=max(fechas, default=None),
            temas=tuple(temas),
            meses=tuple((m, len(d), len(p)) for m, (d, p) in sorted(por_mes.items())),
            recientes=recientes,
        )
