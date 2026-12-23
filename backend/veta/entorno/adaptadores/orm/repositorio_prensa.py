"""Repositorio de la corrida de prensa (E10, sesión 3): bronce (piezas, cola manual) y plata (texto)."""

from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from veta.entorno.aplicacion.recolectar import contencion_decimal
from veta.entorno.dominio.prensa import PiezaEncontrada
from veta.entorno.dominio.semillas import clave_de_medio
from veta.entorno.dominio.texto import url_canonica
from veta.entorno.puertos.recoleccion import (
    BusquedaActiva,
    CrudoParaDepurar,
    MedioConocido,
    NotaEnCola,
    PiezaPorLeer,
    TextoPlata,
)
from veta.ingesta.aplicacion.red import ArchivoGuardado

from .discurso import DocumentoTexto, Fragmento, Medio
from .recoleccion import (
    BusquedaDiscurso,
    DocumentoCrudo,
    DocumentoCrudoBusqueda,
    LecturaManual,
    LoteCaptura,
    LoteDocumento,
)
from .repositorio_captura import RepositorioCapturaOrm

MECANISMOS_PRENSA = ("google_news", "wordpress", "lectura_manual")
A_LA_COLA = ("bloqueado", "sin_url", "texto_corto")
# WordPress publica la fecha sin zona: es la hora local del medio.
ZONA_MEDIOS = ZoneInfo("America/Mexico_City")


def _con_zona(fecha: datetime | None) -> datetime | None:
    if fecha is None or timezone.is_aware(fecha):
        return fecha
    return timezone.make_aware(fecha, ZONA_MEDIOS)


def _a_la_cola(max_intentos: int) -> Q:
    return Q(estado_texto_id__in=A_LA_COLA) | Q(estado_texto_id="error", intentos__gte=max_intentos)


def _medio(m: Medio) -> MedioConocido:
    return MedioConocido(m.pk, m.clave, m.nombre, m.dominio, m.es_propio, m.lectura_automatica)


def _original(crudo: DocumentoCrudo, original: ArchivoGuardado | None, origen: str = "automatico") -> None:
    if original is not None:
        crudo.sha256, crudo.texto_ruta = original.sha256, original.ruta
        crudo.origen_texto_id = origen
        crudo.fecha_obtencion = timezone.now()


class RepositorioPrensaOrm:
    def busquedas_activas(self) -> list[BusquedaActiva]:
        return [
            BusquedaActiva(b.pk, b.mecanismo_id, b.consulta, b.sitio, b.tipo_id, b.cvegeo)
            for b in BusquedaDiscurso.objects.filter(
                activa=True, mecanismo_id__in=MECANISMOS_PRENSA
            ).order_by("pk")
        ]

    def medios(self) -> list[MedioConocido]:
        return [_medio(m) for m in Medio.objects.order_by("pk")]

    def medio_por_clasificar(self, nombre: str) -> MedioConocido:
        clave = clave_de_medio(nombre)
        medio = Medio.objects.filter(clave=clave).first()
        if medio is None:
            medio = Medio.objects.create(clave=clave, nombre=nombre, por_clasificar=True)
        return _medio(medio)

    def registrar_pieza(
        self,
        pieza: PiezaEncontrada,
        *,
        doc_id: str,
        busqueda_id: int,
        medio_id: int | None,
        version_id: int,
        original: ArchivoGuardado | None,
    ) -> bool:
        crudo = DocumentoCrudo.objects.filter(doc_id=doc_id).first()
        nueva = crudo is None
        if crudo is None:
            crudo = DocumentoCrudo(
                doc_id=doc_id,
                mecanismo_id=pieza.mecanismo,
                url=pieza.url,
                url_canonica=url_canonica(pieza.url) if pieza.url else "",
                enlace_agregador=pieza.enlace_agregador,
                medio_id=medio_id,
                titulo=pieza.titulo,
                fecha_publicacion=_con_zona(pieza.fecha_publicacion),
                version_id=version_id,
            )
            _original(crudo, original)
            crudo.save()
        elif original is not None and crudo.mecanismo_id != "wordpress":
            # Como el prototipo: si WordPress trae el cuerpo de una nota que llegó por Google News,
            # se usa ese.
            crudo.mecanismo_id = "wordpress"
            crudo.url = crudo.url or pieza.url
            crudo.url_canonica = crudo.url_canonica or url_canonica(pieza.url)
            crudo.estado_texto_id = "pendiente"
            _original(crudo, original)
            crudo.save()
        DocumentoCrudoBusqueda.objects.get_or_create(documento_crudo=crudo, busqueda_id=busqueda_id)
        return nueva

    def por_leer(self, estados: Sequence[str], max_intentos: int) -> list[PiezaPorLeer]:
        return [
            PiezaPorLeer(
                c.pk,
                c.doc_id,
                c.mecanismo_id,
                c.url,
                c.enlace_agregador,
                c.estado_texto_id or "pendiente",
                c.intentos,
                c.texto_ruta,
            )
            for c in DocumentoCrudo.objects.filter(
                estado_texto_id__in=estados,
                intentos__lt=max_intentos,
                mecanismo_id__in=("google_news", "wordpress"),
            ).order_by("pk")
        ]

    def guardar_lectura(
        self,
        crudo_id: int,
        *,
        estado: str,
        nota: str,
        intentos: int,
        url: str | None = None,
        medio_id: int | None = None,
        robots: bool | None = None,
        original: ArchivoGuardado | None = None,
    ) -> None:
        crudo = DocumentoCrudo.objects.get(pk=crudo_id)
        crudo.estado_texto_id, crudo.nota_estado, crudo.intentos = estado, nota, intentos
        if url:
            crudo.url, crudo.url_canonica = url, url_canonica(url)
        if medio_id is not None:
            crudo.medio_id = medio_id
        if robots is not None:
            crudo.robots_permitido = robots
        _original(crudo, original)
        crudo.save()

    def encolar_lectura_manual(self, max_intentos: int) -> int:
        pendientes = DocumentoCrudo.objects.filter(
            mecanismo_id__in=("google_news", "wordpress"), lectura_manual__isnull=True
        ).filter(_a_la_cola(max_intentos))
        nuevas = [LecturaManual(documento_crudo=c) for c in pendientes]
        LecturaManual.objects.bulk_create(nuevas)
        return len(nuevas)

    def para_depurar(self) -> list[CrudoParaDepurar]:
        congelados = set(
            LoteDocumento.objects.filter(solo_titular=False).values_list(
                "documento_texto__documento_crudo_id", flat=True
            )
        ) - {None}
        salida = []
        for c in DocumentoCrudo.objects.filter(mecanismo_id__in=MECANISMOS_PRENSA).select_related("medio"):
            congelado = c.pk in congelados
            fragmentos: tuple[str, ...] = ()
            palabras = 0
            if congelado:
                texto = DocumentoTexto.objects.get(documento_crudo=c)
                fragmentos = tuple(texto.fragmentos.order_by("orden").values_list("texto", flat=True))
                palabras = texto.palabras
            salida.append(
                CrudoParaDepurar(
                    doc_id=c.doc_id,
                    mecanismo=c.mecanismo_id,
                    titulo=c.titulo,
                    url=c.url,
                    medio=c.medio.nombre if c.medio else "",
                    medio_propio=bool(c.medio and c.medio.es_propio),
                    fecha_publicacion=c.fecha_publicacion.isoformat() if c.fecha_publicacion else "",
                    estado_texto=c.estado_texto_id or "pendiente",
                    origen_texto=c.origen_texto_id,
                    texto_ruta=c.texto_ruta,
                    congelado=congelado,
                    fragmentos_congelados=fragmentos,
                    palabras_congeladas=palabras,
                )
            )
        return salida

    def guardar_plata(self, textos: Sequence[TextoPlata]) -> None:
        crudos = DocumentoCrudo.objects.in_bulk([t.doc_id for t in textos], field_name="doc_id")
        with transaction.atomic():
            guardados: dict[str, DocumentoTexto] = {}
            for t in textos:
                crudo = crudos[t.doc_id]
                fila, _ = DocumentoTexto.objects.update_or_create(
                    documento_crudo=crudo,
                    defaults={
                        "version_id": crudo.version_id,
                        "palabras": t.palabras,
                        "tipo_pieza_id": t.tipo_pieza,
                        "relevancia": t.relevancia,
                        "grupo_boletin": t.grupo_boletin,
                        "es_representante": t.es_representante,
                        "copias": t.copias,
                        "medios_copia": list(t.medios_copia),
                        "derivada_de": None,
                        "contencion_derivada": contencion_decimal(t.contencion_derivada),
                        "lineas_plantilla": t.lineas_plantilla,
                        "personas_anonimizadas": t.personas_anonimizadas,
                        "por_revisar_anonimizacion": list(t.por_revisar),
                    },
                )
                fila.fragmentos.all().delete()
                Fragmento.objects.bulk_create(
                    Fragmento(
                        documento_texto=fila,
                        localizador=f.localizador,
                        orden=f.orden,
                        texto=f.texto,
                        dudoso=f.dudoso,
                    )
                    for f in t.fragmentos
                )
                guardados[t.doc_id] = fila
            for t in textos:
                if t.derivada_de:
                    origen = (
                        guardados.get(t.derivada_de)
                        or DocumentoTexto.objects.filter(documento_crudo__doc_id=t.derivada_de).first()
                    )
                    if origen is not None:
                        DocumentoTexto.objects.filter(pk=guardados[t.doc_id].pk).update(derivada_de=origen)


LOTES_ABIERTOS = ("pendiente", "en_captura")


class RepositorioLecturaManualOrm:
    def _en_lote(self, lectura: LecturaManual) -> LoteDocumento | None:
        return (
            LoteDocumento.objects.filter(
                documento_texto__documento_crudo=lectura.documento_crudo, solo_titular=False
            )
            .select_related("lote")
            .first()
        )

    def nota(self, lectura_id: int) -> NotaEnCola | None:
        lectura = LecturaManual.objects.select_related("documento_crudo").filter(pk=lectura_id).first()
        if lectura is None:
            return None
        doc_id = lectura.documento_crudo.doc_id
        fila = self._en_lote(lectura)
        abierto = fila is not None and fila.lote.estado_id in LOTES_ABIERTOS
        capturas = RepositorioCapturaOrm().vigentes_en_documento(fila.lote.lote_id, doc_id) if fila else 0
        return NotaEnCola(
            lectura.pk,
            doc_id,
            lectura.estado_id or "pendiente",
            fila.lote.lote_id if fila and abierto else None,
            fila is not None and not abierto,
            capturas,
        )

    @transaction.atomic
    def pegar(self, lectura_id: int, original: ArchivoGuardado, usuario_id: int | None) -> None:
        lectura = LecturaManual.objects.select_for_update().get(pk=lectura_id)
        crudo = lectura.documento_crudo
        crudo.estado_texto_id, crudo.nota_estado = "manual", "pegado a mano"
        _original(crudo, original, "manual")
        crudo.save()
        lectura.estado_id, lectura.atendida_por, lectura.atendida_en = "pegada", usuario_id, timezone.now()
        lectura.save()

    def cerrar(
        self, lectura_id: int, estado: str, motivo_tipo: str, motivo: str, usuario_id: int | None
    ) -> None:
        LecturaManual.objects.filter(pk=lectura_id).update(
            estado_id=estado,
            motivo_tipo_id=motivo_tipo,
            motivo=motivo,
            atendida_por=usuario_id,
            atendida_en=timezone.now(),
        )

    @transaction.atomic
    def sacar_de_lote(self, lectura_id: int) -> None:
        fila = self._en_lote(LecturaManual.objects.get(pk=lectura_id))
        if fila is None:
            return
        lote = LoteCaptura.objects.select_for_update().get(pk=fila.lote_id)
        fila.delete()
        restantes = LoteDocumento.objects.filter(lote=lote)
        if not restantes.filter(solo_titular=False).exists():
            restantes.delete()
            lote.delete()
        else:
            lote.palabras = sum(restantes.values_list("palabras", flat=True))
            lote.save(update_fields=["palabras"])
