"""Adaptador ORM de la extracción de un lote por archivo (C-61, ADR-052).

Lee de otros módulos lo mínimo y solo para el ZIP de apoyo: actores (plataforma), ámbitos e indicadores
(territorial) y los municipios de `oro.territorio`. Se leen con `apps.get_model` y SQL de solo lectura, como
ya
hacía `exportar_lote` con los actores (deuda anotada: DT-66).
"""

from collections import defaultdict
from collections.abc import Collection, Mapping

from django.apps import apps
from django.db import connection
from django.utils import timezone

from veta.entorno.dominio.extraccion_lote import tapar
from veta.entorno.puertos.extraccion import DocumentoExportable, LoteExportable

from .discurso import Afirmacion, Blanco, Fragmento, Medio, TemaDiscurso
from .recoleccion import DemandaCiudadana, LoteCaptura, LoteDocumento, Percepcion

TITULAR = "titular"


def _si_no(valor: bool) -> str:
    return "si" if valor else "no"


def _linea(texto: str) -> str:
    return " ".join(texto.split())


class ExtraccionLoteOrm:
    def lote(self, lote_id: str) -> LoteExportable | None:
        lote = LoteCaptura.objects.filter(lote_id=lote_id).first()
        if lote is None:
            return None
        miembros = (
            LoteDocumento.objects.filter(lote=lote)
            .select_related(
                "documento_texto__documento__medio", "documento_texto__documento__actor_principal"
            )
            .order_by("orden")
        )
        documentos: list[DocumentoExportable] = []
        for ld in miembros:
            dt = ld.documento_texto
            doc = dt.documento
            if doc is None:  # un texto de lote siempre tiene su nota; por si acaso, no se exporta
                continue
            tramos: dict[str, list[tuple[int, int]]] = defaultdict(list)
            for m in dt.por_revisar_anonimizacion or []:
                tramos[str(m.get("localizador", ""))].append((int(m.get("inicio", 0)), int(m.get("fin", 0))))
            textos = {
                f.localizador: _linea(tapar(f.texto, tramos.get(f.localizador, [])))
                for f in Fragmento.objects.filter(documento_texto=dt).order_by("orden")
            }
            titular = textos.pop(TITULAR, None) or _linea(tapar(doc.titulo, tramos.get(TITULAR, [])))
            documentos.append(
                DocumentoExportable(
                    doc_id=doc.doc_id,
                    tipo=str(doc.tipo_id),
                    medio=doc.medio.nombre,
                    medio_propio=bool(doc.medio.es_propio),
                    formato=str(doc.formato_id),
                    fecha=doc.fecha,
                    titulo=titular,
                    url=doc.url or "",
                    actor_principal=doc.actor_principal.clave if doc.actor_principal else "",
                    solo_titular=bool(ld.solo_titular),
                    fragmentos=((TITULAR, titular), *textos.items()),
                )
            )
        return LoteExportable(lote.lote_id, str(lote.estado_id), str(lote.tipo_id), tuple(documentos))

    def bloquear(self, lote_id: str) -> None:
        list(LoteCaptura.objects.select_for_update().filter(lote_id=lote_id).values_list("pk", flat=True))

    def catalogos(self) -> Mapping[str, list[dict[str, str]]]:
        actor = apps.get_model("plataforma", "Actor")
        ambito = apps.get_model("territorial", "Ambito")
        num_ambito = {a.nombre: str(a.orden) for a in ambito.objects.all()}
        actores, opciones = [], []
        for a in actor.objects.order_by("clave"):
            if a.tipo_id == "contendiente":
                actores.append(
                    {
                        "actor": a.clave,
                        "nombre": a.nombre,
                        "rol": "activo" if a.activo else "inactivo",
                        "partido": "",
                        "patrones": "|".join(a.patrones_busqueda or []),
                        "tipo": a.tipo_id,
                    }
                )
            else:
                opciones.append({"clave": a.clave, "nombre": a.nombre, "tipo": a.tipo_id})
        temas = list(TemaDiscurso.objects.filter(vigente=True).order_by("clave"))
        return {
            "catalogos/actores.csv": actores,
            "catalogos/opciones_encuesta.csv": opciones,
            "catalogos/temas.csv": [{"tema": t.clave, "descripcion": t.descripcion} for t in temas],
            "catalogos/temas_ambitos.csv": [
                {"tema": t.clave, "ambito_num": num_ambito.get(t.ambito or "", ""), "ambito": t.ambito or ""}
                for t in temas
                if t.ambito
            ],
            "catalogos/blancos.csv": [
                {"blanco": b.clave, "tipo": str(b.tipo_id), "descripcion": b.descripcion}
                for b in Blanco.objects.filter(vigente=True).order_by("clave")
            ],
            "catalogos/medios.csv": [
                {
                    "medio": m.nombre,
                    "dominio": m.dominio or "",
                    "medio_propio": _si_no(bool(m.es_propio)),
                    "metodo": str(m.metodo_id or ""),
                    "notas": "",
                }
                for m in Medio.objects.filter(vigente=True).order_by("nombre")
            ],
        }

    def referencias(self) -> Mapping[str, list[dict[str, str]]]:
        with connection.cursor() as c:
            c.execute("SELECT cvegeo, nombre FROM oro.territorio WHERE nivel = 'municipio' ORDER BY cvegeo")
            municipios = [{"municipio": r[0], "nombre": r[1]} for r in c.fetchall()]
        usos: dict[tuple[str, str, str], int] = defaultdict(int)
        for tabla, modelo in (("demanda", DemandaCiudadana), ("percepcion", Percepcion)):
            for tema, asunto in (
                modelo.objects.filter(vigente=True).exclude(asunto="").values_list("tema__clave", "asunto")
            ):
                usos[(tabla, str(tema), str(asunto))] += 1
        indicador = apps.get_model("territorial", "Indicador")
        return {
            "referencia/municipios.csv": municipios,
            "referencia/asuntos.csv": [
                {"tabla": t, "tema": tema, "asunto": asunto, "usos": str(n)}
                for (t, tema, asunto), n in sorted(usos.items(), key=lambda x: (x[0][0], -x[1], x[0][2]))
            ],
            "referencia/indicadores.csv": [
                {"indicador": i.clave, "nombre": i.nombre, "unidad": str(getattr(i, "unidad_id", "") or "")}
                for i in indicador.objects.order_by("clave")
            ],
        }

    def ids_en_otros_documentos(self, ids: Mapping[str, set[str]], documentos: Collection[str]) -> set[str]:
        fuera: set[str] = set()
        docs = list(documentos)
        consultas = (
            (Afirmacion, "afirmacion_id", ids.get("tablas/afirmaciones.csv", set())),
            (DemandaCiudadana, "clave_paquete", ids.get("tablas/demanda.csv", set())),
            (Percepcion, "clave_paquete", ids.get("tablas/percepcion.csv", set())),
        )
        for modelo, campo, valores in consultas:
            if valores:
                fuera |= set(
                    modelo.objects.filter(**{f"{campo}__in": list(valores)})
                    .exclude(documento__doc_id__in=docs)
                    .values_list(campo, flat=True)
                )
        return fuera

    def ligar_al_lote(self, lote_id: str, prefijo: str) -> set[str]:
        lote = LoteCaptura.objects.get(lote_id=lote_id)
        ahora = timezone.now()
        Afirmacion.objects.filter(afirmacion_id__startswith=prefijo).update(
            lote_captura=lote, actualizado_en=ahora
        )
        DemandaCiudadana.objects.filter(clave_paquete__startswith=prefijo).update(
            lote=lote, actualizado_en=ahora
        )
        Percepcion.objects.filter(clave_paquete__startswith=prefijo).update(lote=lote, actualizado_en=ahora)
        con_filas: set[str] = set()
        for modelo in (Afirmacion, DemandaCiudadana, Percepcion):
            campo = "lote_captura" if modelo is Afirmacion else "lote"
            con_filas |= set(
                modelo.objects.filter(**{campo: lote}, vigente=True).values_list(
                    "documento__doc_id", flat=True
                )
            )
        return con_filas

    def marcar(self, lote_id: str, estados: Mapping[str, str]) -> None:
        ahora = timezone.now()
        for doc_id, estado in estados.items():
            LoteDocumento.objects.filter(
                lote__lote_id=lote_id, documento_texto__documento__doc_id=doc_id
            ).update(estado_id=estado, actualizado_en=ahora)
