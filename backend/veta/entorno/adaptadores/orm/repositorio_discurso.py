"""Repositorio ORM del discurso: sincroniza las tablas de oro y el texto de plata con una versión del paquete.

Por cada tabla, con la clave de negocio estable (`doc_id`, `afirmacion_id`…):
- lo nuevo se crea con la versión que lo trajo (`version` y `primera_version`);
- lo que ya existe y cambió se actualiza, y el valor anterior queda en `oro.discurso_cambio` con la
  versión nueva (el linaje de las dos versiones);
- se retira (`vigente = false`, nunca se borra un hecho) solo lo que el alcance del paquete permite
  (`compartido.alcance_paquete`, 4 dic 2026): lo que depende de un documento, si su documento viene en el
  paquete y la fila ya no (o si el documento se retira); los documentos, encuestas, propuestas y trayectoria,
  solo si el manifiesto los nombra en `retirar`; los resultados, si su encuesta viene o se retira. Antes se
  retiraba todo lo que no viniera, y un paquete con unas cuantas publicaciones retiraba lo demás;
- lo que no cambió no se toca: repetir la misma versión no cambia nada;
- lo que dio de alta VETA (la recolección de E10, la semilla o el panel) no lo cambia ni lo retira el
  paquete: solo se sincroniza lo que vino de un paquete del mismo conjunto. Si una clave del paquete ya existe
  en VETA, se cuenta como protegida y se deja como está (decisión del 9 nov 2026: VETA recibe paquetes cada
  semana y también genera su propia información).
"""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.apps import apps
from django.db import models

from veta.compartido.alcance_paquete import AlcancePaquete
from veta.entorno.dominio.discurso import ResultadoDiscurso
from veta.entorno.dominio.fragmentos import Fragmento as FragmentoDominio
from veta.entorno.dominio.fragmentos import palabras
from veta.entorno.puertos.discurso import Contadores, TextoOrigen

from .discurso import (
    Afirmacion,
    AfirmacionActorMencionado,
    AfirmacionBlanco,
    AfirmacionMunicipio,
    Blanco,
    CifraCitada,
    DiscursoCambio,
    Documento,
    DocumentoTexto,
    Encuesta,
    EncuestaResultado,
    Fragmento,
    Medio,
    Propuesta,
    PropuestaAfirmacion,
    PropuestaMunicipio,
    TemaDiscurso,
    Trayectoria,
    TrayectoriaAfirmacion,
)
from .recoleccion import DemandaCiudadana, LoteCaptura, Percepcion

_SISTEMA = {
    "id",
    "creado_en",
    "creado_por",
    "actualizado_en",
    "actualizado_por",
    "version_id",
    "primera_version_id",
    "vigente",
}


def _json(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


@dataclass
class _Sincronizacion:
    ids: dict[str, int]
    contadores: Contadores


# Decide si una fila existente (por su clave y su objeto) está al alcance del paquete para retirarla.
EnAlcance = Callable[[str, Any], bool]


def _en_lista(ids: Collection[str]) -> EnAlcance:
    return lambda clave, _objeto: clave in ids


def _por_padre(campo: str, padres: Collection[int]) -> EnAlcance:
    return lambda _clave, objeto: getattr(objeto, campo) in padres


class RepositorioDiscursoOrm:
    def guardar(
        self,
        resultado: ResultadoDiscurso,
        version_id: int,
        actores: Mapping[str, int],
        textos: Mapping[str, TextoOrigen],
        alcance: AlcancePaquete,
    ) -> Mapping[str, Contadores]:
        self.version_id = version_id
        self._conjunto_id = (
            apps.get_model("ingesta", "Version")
            .objects.values_list("conjunto_id", flat=True)
            .get(pk=version_id)
        )
        self._ids_protegidos: dict[type[models.Model], set[int]] = {}
        resumen: dict[str, Contadores] = {}

        def tabla(nombre: str, s: _Sincronizacion) -> dict[str, int]:
            resumen[nombre] = s.contadores
            return s.ids

        temas = tabla("temas", self._sincronizar(TemaDiscurso, "clave", resultado.temas))
        blancos = tabla(
            "blancos",
            self._sincronizar(
                Blanco,
                "clave",
                [
                    {
                        "clave": b["clave"],
                        "tipo_id": b["tipo"],
                        "descripcion": b["descripcion"],
                        "actor_id": actores.get(b["actor"]) if b["actor"] else None,
                    }
                    for b in resultado.blancos
                ],
            ),
        )
        medios = tabla(
            "medios",
            self._sincronizar(
                Medio,
                "clave",
                [
                    {
                        "clave": m["clave"],
                        "nombre": m["nombre"],
                        "dominio": m["dominio"],
                        "metodo_id": m["metodo"],
                        "lectura_automatica": m["lectura_automatica"],
                        "es_propio": m["es_propio"],
                        "propio_de_id": actores.get(m["propio_de"]) if m["propio_de"] else None,
                    }
                    for m in resultado.medios
                ],
            ),
        )
        documentos = tabla(
            "documentos",
            self._sincronizar(
                Documento,
                "doc_id",
                [
                    {
                        "doc_id": d["doc_id"],
                        "tipo_id": d["tipo"],
                        "medio_id": medios[d["medio"]],
                        "formato_id": d["formato"],
                        "fecha": d["fecha"],
                        "titulo": d["titulo"],
                        "url": d["url"],
                        "actor_principal_id": actores.get(d["actor_principal"])
                        if d["actor_principal"]
                        else None,
                        "notas": d["notas"],
                    }
                    for d in resultado.documentos
                ],
                presentes=resultado.ids_en_paquete.get("documentos"),
                en_alcance=_en_lista(alcance.retirados("documentos")),
            ),
        )
        # Los documentos cuyas filas dependientes puede retirar el paquete: los que trae y los que retira.
        docs_alcance = {documentos[d] for d in alcance.documentos_en_alcance() if d in documentos}
        docs_retirados = {documentos[d] for d in alcance.retirados("documentos") if d in documentos}
        fragmentos, a_borrar = self._textos(resultado, documentos, textos)
        afirmaciones = tabla(
            "afirmaciones",
            self._sincronizar(
                Afirmacion,
                "afirmacion_id",
                [
                    {
                        "afirmacion_id": a["afirmacion_id"],
                        "lote_id": a["lote_id"],
                        "documento_id": documentos[a["doc_id"]],
                        "fragmento_id": fragmentos.get((a["doc_id"], a["localizador"])),
                        "localizador": a["localizador"],
                        "actor_id": actores[a["actor"]],
                        "forma_id": a["forma"],
                        "hablante_confianza_id": a["hablante_confianza"],
                        "texto": a["texto"],
                        "tema_id": temas[a["tema"]],
                        "subtema": a["subtema"],
                        "tipo_id": a["tipo"],
                        "concrecion_id": a["concrecion"],
                        "datos_citados": a["datos_citados"],
                        "estado_verificacion_id": a["estado_verificacion"],
                        "notas": a["notas"],
                        "origen_registro_id": a["origen_registro"],
                    }
                    for a in resultado.afirmaciones
                ],
                presentes=resultado.ids_en_paquete.get("afirmaciones"),
                en_alcance=_por_padre("documento_id", docs_alcance),
            ),
        )
        afirmaciones_alcance = set(
            Afirmacion.objects.filter(documento_id__in=docs_alcance).values_list("pk", flat=True)
        )
        self._puente(
            AfirmacionMunicipio,
            "afirmacion_id",
            "cvegeo",
            {afirmaciones[a["afirmacion_id"]]: set(a["municipios"]) for a in resultado.afirmaciones},
        )
        self._puente(
            AfirmacionActorMencionado,
            "afirmacion_id",
            "actor_id",
            {
                afirmaciones[a["afirmacion_id"]]: {actores[c] for c in a["mencionados"]}
                for a in resultado.afirmaciones
            },
        )
        self._puente(
            AfirmacionBlanco,
            "afirmacion_id",
            "blanco_id",
            {
                afirmaciones[a["afirmacion_id"]]: {blancos[b] for b in a["blancos"]}
                for a in resultado.afirmaciones
            },
        )
        self._borrar_fragmentos_sin_uso(a_borrar)

        propuestas = tabla(
            "propuestas",
            self._sincronizar(
                Propuesta,
                "propuesta_id",
                [
                    {
                        "propuesta_id": p["propuesta_id"],
                        "actor_id": actores[p["actor"]],
                        "tema_id": temas[p["tema"]],
                        "descripcion_corta": p["descripcion_corta"],
                        "concrecion_id": p["concrecion"],
                        "notas": p["notas"],
                    }
                    for p in resultado.propuestas
                ],
                presentes=resultado.ids_en_paquete.get("propuestas"),
                en_alcance=_en_lista(alcance.retirados("propuestas")),
            ),
        )
        self._puente(
            PropuestaAfirmacion,
            "propuesta_id",
            "afirmacion_id",
            {
                propuestas[p["propuesta_id"]]: {afirmaciones[i] for i in p["afirmaciones"]}
                for p in resultado.propuestas
            },
        )
        self._puente(
            PropuestaMunicipio,
            "propuesta_id",
            "cvegeo",
            {propuestas[p["propuesta_id"]]: set(p["municipios"]) for p in resultado.propuestas},
        )
        # E8: si VETA o una persona fijaron el estado de una cifra, el paquete no cambia el estado, el valor
        # oficial ni la fuente comparable (los demás campos sí se actualizan).
        cotejadas = set(
            CifraCitada.objects.exclude(estado_origen="paquete").values_list("cifra_id", flat=True)
        )
        tabla(
            "cifras",
            self._sincronizar(
                CifraCitada,
                "cifra_id",
                [
                    {
                        "cifra_id": c["cifra_id"],
                        "afirmacion_id": afirmaciones[c["afirmacion_id"]],
                        "indicador_texto": c["indicador_texto"],
                        "valor": c["valor"],
                        "valor_maximo": c["valor_maximo"],
                        "unidad": c["unidad"],
                        "periodo_referido": c["periodo_referido"],
                        "fuente_que_cita": c["fuente_que_cita"],
                        "fuente_oficial_comparable": c["fuente_oficial_comparable"],
                        "valor_oficial": c["valor_oficial"],
                        "estado_id": c["estado"],
                        "notas": c["notas"],
                        "localizador": c["localizador"],
                        "ubicacion": c["ubicacion"],
                    }
                    if c["cifra_id"] not in cotejadas
                    else {
                        "cifra_id": c["cifra_id"],
                        "afirmacion_id": afirmaciones[c["afirmacion_id"]],
                        "indicador_texto": c["indicador_texto"],
                        "valor": c["valor"],
                        "valor_maximo": c["valor_maximo"],
                        "unidad": c["unidad"],
                        "periodo_referido": c["periodo_referido"],
                        "fuente_que_cita": c["fuente_que_cita"],
                        "notas": c["notas"],
                        "localizador": c["localizador"],
                        "ubicacion": c["ubicacion"],
                    }
                    for c in resultado.cifras
                ],
                presentes=resultado.ids_en_paquete.get("cifras_citadas"),
                en_alcance=_por_padre("afirmacion_id", afirmaciones_alcance),
            ),
        )
        # E8, sesión 4: el registro ante la autoridad anotado en VETA (con su evidencia) no lo cambia el
        # paquete.
        anotadas = set(Encuesta.objects.filter(registro_origen="veta").values_list("encuesta_id", flat=True))
        encuestas = tabla(
            "encuestas",
            self._sincronizar(
                Encuesta,
                "encuesta_id",
                [
                    {
                        "encuesta_id": e["encuesta_id"],
                        "casa": e["casa"],
                        "cliente": e["cliente"],
                        "levantamiento_inicio": e["levantamiento_inicio"],
                        "levantamiento_fin": e["levantamiento_fin"],
                        "muestra": e["muestra"],
                        "metodo_id": e["metodo"],
                        "margen_error": e["margen_error"],
                        **(
                            {}
                            if e["encuesta_id"] in anotadas
                            else {"registrada_ante_id": e["registrada_ante"]}
                        ),
                        "metodologia_publica": e["metodologia_publica"],
                        "fuente_primaria_url": e["fuente_primaria_url"],
                        "documento_id": documentos.get(e["documento"]) if e["documento"] else None,
                        "notas": e["notas"],
                    }
                    for e in resultado.encuestas
                ],
                presentes=resultado.ids_en_paquete.get("encuestas"),
                en_alcance=_en_lista(alcance.retirados("encuestas")),
            ),
        )
        encuestas_alcance = {
            encuestas[e]
            for e in {*resultado.ids_en_paquete.get("encuestas", ()), *alcance.retirados("encuestas")}
            if e in encuestas
        }
        tabla(
            "resultados",
            self._sincronizar(
                EncuestaResultado,
                "resultado_id",
                [
                    {
                        "resultado_id": x["resultado_id"],
                        "encuesta_id": encuestas[x["encuesta_id"]],
                        "escenario": x["escenario"],
                        "actor_id": actores[x["actor"]],
                        "metrica_id": x["metrica"],
                        "valor": x["valor"],
                        "nota": x["nota"],
                    }
                    for x in resultado.resultados
                ],
                presentes=resultado.ids_en_paquete.get("encuestas_resultados"),
                en_alcance=_por_padre("encuesta_id", encuestas_alcance),
            ),
        )
        trayectoria = tabla(
            "trayectoria",
            self._sincronizar(
                Trayectoria,
                "registro_id",
                [
                    {
                        "registro_id": t["registro_id"],
                        "actor_id": actores[t["actor"]],
                        "fecha": t["fecha"],
                        "tipo_id": t["tipo"],
                        "descripcion": t["descripcion"],
                        "autoria_id": t["autoria"],
                        "resultado": t["resultado"],
                        "sentido_voto_id": t["sentido_voto"],
                        "fuente_oficial_url": t["fuente_oficial_url"],
                        "notas": t["notas"],
                        "fecha_precision": t.get("fecha_precision", "dia"),
                        "tema_fuente": t.get("tema_fuente", ""),
                    }
                    for t in resultado.trayectoria
                ],
                presentes=resultado.ids_en_paquete.get("trayectoria"),
                en_alcance=_en_lista(alcance.retirados("trayectoria")),
            ),
        )
        self._puente(
            TrayectoriaAfirmacion,
            "trayectoria_id",
            "afirmacion_id",
            {
                trayectoria[t["registro_id"]]: {afirmaciones[i] for i in t["afirmaciones"]}
                for t in resultado.trayectoria
            },
        )
        # Demanda (1.2) y percepción (1.3) son tablas opcionales: si el paquete la trae, se sincroniza en los
        # documentos de su alcance; si no la trae, solo se retira lo de los documentos que el paquete retira.
        for nombre, sincronizar in (("demanda", self._demanda), ("percepcion", self._percepcion)):
            if nombre in resultado.ids_en_paquete:
                resumen[nombre] = sincronizar(resultado, documentos, temas, fragmentos, docs_alcance)
            elif docs_retirados:
                resumen[nombre] = sincronizar(resultado, documentos, temas, fragmentos, docs_retirados)
        return resumen

    # ---- demanda (contrato 1.2)

    def _demanda(
        self,
        resultado: ResultadoDiscurso,
        documentos: Mapping[str, int],
        temas: Mapping[str, int],
        fragmentos: Mapping[tuple[str, str], int],
        docs_alcance: Collection[int],
    ) -> Contadores:
        """Sincroniza las señales del paquete por `clave_paquete` (su `senal_id`); retira solo en los
        documentos de `docs_alcance`."""
        fechas = self._fechas(documentos)
        lotes = dict(LoteCaptura.objects.values_list("lote_id", "pk"))
        filas = {
            s["senal_id"]: {
                "documento_id": documentos[s["doc_id"]],
                "fragmento_id": fragmentos.get((s["doc_id"], s["localizador"])),
                "tipo_id": s["tipo"],
                "tema_id": temas[s["tema"]],
                "cvegeo": s["municipio"],
                "formulada_por_id": s["formulada_por"],
                "fecha": fechas[documentos[s["doc_id"]]],
                "lote_id": lotes.get(s["lote_id"]) if s["lote_id"] else None,
                "asunto": s["asunto"],
                "cita": s["cita"],
                "cita_coincide": s["cita_coincide"],
                "notas": s["notas"],
                "vigente": True,
            }
            for s in resultado.demanda
        }
        return self._por_clave_paquete(
            DemandaCiudadana,
            filas,
            resultado.ids_en_paquete.get("demanda", set()),
            _por_padre("documento_id", docs_alcance),
        )

    def _percepcion(
        self,
        resultado: ResultadoDiscurso,
        documentos: Mapping[str, int],
        temas: Mapping[str, int],
        fragmentos: Mapping[tuple[str, str], int],
        docs_alcance: Collection[int],
    ) -> Contadores:
        """Sincroniza la percepción del paquete por `clave_paquete` (su `percepcion_id`); retira solo en los
        documentos de `docs_alcance`."""
        fechas = self._fechas(documentos)
        lotes = dict(LoteCaptura.objects.values_list("lote_id", "pk"))
        filas = {
            p["percepcion_id"]: {
                "documento_id": documentos[p["doc_id"]],
                "fragmento_id": fragmentos.get((p["doc_id"], p["localizador"])),
                "cvegeo": p["municipio"],
                "sobre": p["sobre"],
                "tono": p["tono"],
                "quien": p["quien"],
                "tema_id": temas[p["tema"]],
                "asunto": p["asunto"],
                "cita": p["cita"],
                "cita_coincide": p["cita_coincide"],
                "notas": p["notas"],
                "fecha": fechas[documentos[p["doc_id"]]],
                "lote_id": lotes.get(p["lote_id"]) if p["lote_id"] else None,
                "vigente": True,
            }
            for p in resultado.percepcion
        }
        return self._por_clave_paquete(
            Percepcion,
            filas,
            resultado.ids_en_paquete.get("percepcion", set()),
            _por_padre("documento_id", docs_alcance),
        )

    @staticmethod
    def _fechas(documentos: Mapping[str, int]) -> dict[int, date]:
        return dict(Documento.objects.filter(pk__in=set(documentos.values())).values_list("pk", "fecha"))

    def _por_clave_paquete(
        self,
        modelo: type[models.Model],
        filas: Mapping[str, Mapping[str, Any]],
        presentes: Iterable[str],
        en_alcance: EnAlcance,
    ) -> Contadores:
        """Sincroniza por `clave_paquete` (el id estable del paquete). Solo toca lo que trajo un paquete: lo
        capturado a mano (sin clave) nunca cambia. Lo que ya no viene y está al alcance del paquete queda no
        vigente; nunca se borra. Cada cambio deja su rastro en `oro.discurso_cambio`. Lo nuevo entra como
        `importado`."""
        gestor = modelo.objects  # type: ignore[attr-defined]
        existentes: dict[str, Any] = {
            str(o.clave_paquete): o for o in gestor.filter(clave_paquete__isnull=False)
        }
        campos = list(next(iter(filas.values()), {})) or ["vigente"]
        crear: list[models.Model] = []
        actualizar: list[Any] = []
        cambios: list[DiscursoCambio] = []
        sin_cambio = 0
        for clave, valores in filas.items():
            actual = existentes.get(clave)
            if actual is None:
                crear.append(modelo(clave_paquete=clave, origen_registro_id="importado", **valores))
                continue
            antes = {c: getattr(actual, c) for c in campos if getattr(actual, c) != valores[c]}
            if not antes:
                sin_cambio += 1
                continue
            cambios.append(self._cambio(modelo, clave, antes, {c: valores[c] for c in antes}))
            for c in antes:
                setattr(actual, c, valores[c])
            actualizar.append(actual)
        conservar = set(presentes)
        retiradas = 0
        for clave, objeto in existentes.items():
            if clave not in conservar and objeto.vigente and en_alcance(clave, objeto):
                cambios.append(self._cambio(modelo, clave, {"vigente": True}, {"vigente": False}))
                objeto.vigente = False
                actualizar.append(objeto)
                retiradas += 1
        gestor.bulk_create(crear)
        if actualizar:
            gestor.bulk_update(actualizar, sorted({*campos, "vigente"}), batch_size=500)
        DiscursoCambio.objects.bulk_create(cambios)
        return Contadores(len(crear), len(actualizar) - retiradas, sin_cambio, retiradas, 0)

    # ---- sincronización genérica de una tabla

    def _sincronizar(
        self,
        modelo: type[models.Model],
        clave: str,
        filas: Sequence[Mapping[str, Any]],
        *,
        presentes: Iterable[str] | None = None,
        en_alcance: EnAlcance | None = None,
    ) -> _Sincronizacion:
        """Sin `presentes` no se retira nada (catálogos). Con `presentes`, se retira lo que no viene y está al
        alcance del paquete (`en_alcance`)."""
        v = self.version_id
        existentes = {getattr(o, clave): o for o in modelo.objects.all()}  # type: ignore[attr-defined]
        protegidos = self._protegidos(modelo, clave)
        self._ids_protegidos[modelo] = {existentes[k].pk for k in protegidos if k in existentes}
        protegidas = 0
        campos = [
            f.attname
            for f in modelo._meta.concrete_fields
            if f.attname not in _SISTEMA and f.attname != clave
        ]
        crear: list[models.Model] = []
        actualizar: list[models.Model] = []
        cambios: list[DiscursoCambio] = []
        sin_cambio = 0
        for fila in filas:
            objeto = existentes.get(fila[clave])
            if objeto is None:
                crear.append(modelo(**fila, version_id=v, primera_version_id=v, vigente=True))
                continue
            if fila[clave] in protegidos:
                protegidas += 1
                continue
            antes = {c: getattr(objeto, c) for c in campos if c in fila and getattr(objeto, c) != fila[c]}
            reactivar = not objeto.vigente  # type: ignore[attr-defined]
            if not antes and not reactivar:
                sin_cambio += 1
                continue
            despues = {c: fila[c] for c in antes}
            if reactivar:
                antes["vigente"], despues["vigente"] = False, True
            cambios.append(self._cambio(modelo, fila[clave], antes, despues))
            for c, nuevo in despues.items():
                setattr(objeto, c, nuevo)
            objeto.version_id = v  # type: ignore[attr-defined]
            objeto.vigente = True  # type: ignore[attr-defined]
            actualizar.append(objeto)

        retiradas = 0
        if presentes is not None:
            if en_alcance is None:
                raise ValueError("Para retirar hace falta el alcance del paquete")
            conservar = set(presentes)
            for k, objeto in existentes.items():
                if (
                    k not in conservar
                    and k not in protegidos
                    and objeto.vigente  # type: ignore[attr-defined]
                    and en_alcance(k, objeto)
                ):
                    cambios.append(self._cambio(modelo, k, {"vigente": True}, {"vigente": False}))
                    objeto.vigente = False  # type: ignore[attr-defined]
                    objeto.version_id = v  # type: ignore[attr-defined]
                    actualizar.append(objeto)
                    retiradas += 1

        modelo.objects.bulk_create(crear)  # type: ignore[attr-defined]
        if actualizar:
            modelo.objects.bulk_update(  # type: ignore[attr-defined]
                actualizar, [c for c in {*campos, "version_id", "vigente"}], batch_size=500
            )
        DiscursoCambio.objects.bulk_create(cambios)
        ids = {getattr(o, clave): o.pk for o in (*existentes.values(), *crear)}
        return _Sincronizacion(
            ids, Contadores(len(crear), len(actualizar) - retiradas, sin_cambio, retiradas, protegidas)
        )

    def _protegidos(self, modelo: type[models.Model], clave: str) -> set[str]:
        """Claves que no vinieron de un paquete de este conjunto: sin versión (alta en VETA) o con la primera
        versión de otro conjunto (la recolección de VETA)."""
        fuera = models.Q(primera_version__isnull=True) | ~models.Q(
            primera_version__conjunto_id=self._conjunto_id
        )
        return set(modelo.objects.filter(fuera).values_list(clave, flat=True))  # type: ignore[attr-defined]

    def _cambio(
        self, modelo: type[models.Model], clave: str, antes: Mapping[str, Any], despues: Mapping[str, Any]
    ) -> DiscursoCambio:
        return DiscursoCambio(
            tabla=modelo._meta.db_table.split('"."')[-1],
            clave=clave,
            version_id=self.version_id,
            antes={k: _json(x) for k, x in antes.items()},
            despues={k: _json(x) for k, x in despues.items()},
        )

    # ---- tablas puente: el conjunto deseado por padre

    def _puente(
        self, modelo: type[models.Model], padre: str, hijo: str, deseado: Mapping[int, set[Any]]
    ) -> None:
        protegidos = self._ids_protegidos.get(_PADRES.get(padre, models.Model), set())
        deseado = {p: h for p, h in deseado.items() if p not in protegidos}
        if not deseado:
            return
        actuales: dict[int, set[Any]] = defaultdict(set)
        filtro = modelo.objects.filter(**{f"{padre}__in": list(deseado)})  # type: ignore[attr-defined]
        for p, h in filtro.values_list(padre, hijo):
            actuales[p].add(h)
        nuevos = [
            modelo(**{padre: p, hijo: h})
            for p, hijos in deseado.items()
            for h in hijos - actuales.get(p, set())
        ]
        modelo.objects.bulk_create(nuevos)  # type: ignore[attr-defined]
        for p, hijos in deseado.items():
            sobran = actuales.get(p, set()) - hijos
            if sobran:
                modelo.objects.filter(**{padre: p, f"{hijo}__in": list(sobran)}).delete()  # type: ignore[attr-defined]

    # ---- texto numerado (plata)

    def _textos(
        self,
        resultado: ResultadoDiscurso,
        documentos: Mapping[str, int],
        textos: Mapping[str, TextoOrigen],
    ) -> tuple[dict[tuple[str, str], int], list[int]]:
        """Sincroniza `plata.documento_texto` y `plata.fragmento`. Devuelve el id de cada fragmento por
        (doc_id, localizador) y los fragmentos que ya no vienen (se borran si ninguna afirmación los usa)."""
        v = self.version_id
        por_documento = {
            dt.documento_id: dt
            for dt in DocumentoTexto.objects.filter(documento_id__in=list(documentos.values()))
        }
        existentes: dict[int, dict[str, Fragmento]] = defaultdict(dict)
        for f in Fragmento.objects.filter(documento_texto__in=list(por_documento.values())):
            existentes[f.documento_texto_id][f.localizador] = f

        mapa: dict[tuple[str, str], int] = {}
        a_crear: list[tuple[str, Fragmento]] = []
        a_actualizar: list[Fragmento] = []
        a_borrar: list[int] = []
        de_veta = self._ids_protegidos.get(Documento, set())
        for doc_id, documento_id in documentos.items():
            if documento_id in de_veta:
                # Contrato 1.2: la nota es de la recolección de VETA. Su texto no se toca, pero lo que el
                # paquete extrajo de ella se liga a sus párrafos (misma numeración que el lote exportado).
                dt_veta = por_documento.get(documento_id)
                if dt_veta is not None and doc_id in resultado.fragmentos:
                    for loc, f in existentes.get(dt_veta.pk, {}).items():
                        mapa[(doc_id, loc)] = f.pk
                continue
            if doc_id not in resultado.fragmentos:
                continue
            nuevos = resultado.fragmentos[doc_id]
            origen = textos.get(doc_id)
            dt = por_documento.get(documento_id)
            datos = {
                "version_id": v,
                "miembro": origen.miembro if origen else None,
                "sha256": origen.sha256 if origen else None,
                "palabras": palabras(nuevos),
            }
            if dt is None:
                dt = DocumentoTexto.objects.create(documento_id=documento_id, **datos)
            else:
                if any(getattr(dt, c) != x for c, x in datos.items()):
                    for c, x in datos.items():
                        setattr(dt, c, x)
                    dt.save()
            previos = existentes.get(dt.pk, {})
            for fr in nuevos:
                actual = previos.get(fr.localizador)
                if actual is None:
                    a_crear.append((doc_id, _fragmento(dt.pk, fr)))
                elif (actual.orden, actual.texto, actual.dudoso) != (fr.orden, fr.texto, fr.dudoso):
                    actual.orden, actual.texto, actual.dudoso = fr.orden, fr.texto, fr.dudoso
                    a_actualizar.append(actual)
                    mapa[(doc_id, fr.localizador)] = actual.pk
                else:
                    mapa[(doc_id, fr.localizador)] = actual.pk
            vigentes = {fr.localizador for fr in nuevos}
            a_borrar.extend(f.pk for loc, f in previos.items() if loc not in vigentes)
        Fragmento.objects.bulk_create([f for _, f in a_crear])
        if a_actualizar:
            Fragmento.objects.bulk_update(a_actualizar, ["orden", "texto", "dudoso"], batch_size=500)
        for doc_id, f in a_crear:
            mapa[(doc_id, f.localizador)] = f.pk
        return mapa, a_borrar

    def _borrar_fragmentos_sin_uso(self, candidatos: Sequence[int]) -> None:
        if not candidatos:
            return
        usados = (
            set(
                Afirmacion.objects.filter(fragmento_id__in=list(candidatos)).values_list(
                    "fragmento_id", flat=True
                )
            )
            | set(
                DemandaCiudadana.objects.filter(fragmento_id__in=list(candidatos)).values_list(
                    "fragmento_id", flat=True
                )
            )
            | set(
                Percepcion.objects.filter(fragmento_id__in=list(candidatos)).values_list(
                    "fragmento_id", flat=True
                )
            )
        )
        Fragmento.objects.filter(pk__in=[c for c in candidatos if c not in usados]).delete()


# Modelo del padre de cada tabla puente: un padre protegido (de VETA) no cambia sus puentes.
_PADRES: dict[str, type[models.Model]] = {
    "afirmacion_id": Afirmacion,
    "propuesta_id": Propuesta,
    "trayectoria_id": Trayectoria,
}


def _fragmento(documento_texto_id: int, f: FragmentoDominio) -> Fragmento:
    return Fragmento(
        documento_texto_id=documento_texto_id,
        localizador=f.localizador,
        orden=f.orden,
        texto=f.texto,
        dudoso=f.dudoso,
    )
