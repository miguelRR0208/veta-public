"""Repositorio ORM de los eventos: sincroniza `oro.evento` con una versión del paquete.

Lo nuevo se crea; lo corregido se actualiza dejando el valor anterior en `oro.evento_cambio`; lo que ya
no viene (y no fue detenido) queda `vigente = false` solo si su documento está al alcance del paquete (lo trae
o lo retira; `compartido.alcance_paquete`, 4 dic 2026); lo que no cambió no se toca. Repetir la misma versión
no cambia nada. Solo se sincroniza lo de `origen_registro = importado`: las visitas registradas en VETA
(`persona`, E11) no las toca ni las retira un paquete.
"""

from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from typing import Any

from veta.compartido.alcance_paquete import AlcancePaquete
from veta.gira.dominio.eventos import ResultadoEventos
from veta.gira.dominio.visitas import ORIGEN_PAQUETE
from veta.gira.puertos.eventos import Contadores

from .eventos import Evento, EventoActor, EventoCambio

_CAMPOS = ("actor_id", "fecha", "fecha_es_publicacion", "cvegeo", "localidad", "tipo_id", "doc_id", "notas")


def _json(valor: Any) -> Any:
    return valor.isoformat() if isinstance(valor, date) else valor


class RepositorioEventosOrm:
    def guardar(
        self,
        resultado: ResultadoEventos,
        version_id: int,
        actores: Mapping[str, int],
        alcance: AlcancePaquete,
    ) -> Contadores:
        # Solo lo que trajo un paquete (E11): las visitas registradas en VETA no se tocan ni se retiran, y un
        # id del paquete que coincida con uno de ellas se ignora en vez de pisarlo.
        existentes = {e.evento_id: e for e in Evento.objects.filter(origen_registro_id=ORIGEN_PAQUETE)}
        de_veta = set(
            Evento.objects.exclude(origen_registro_id=ORIGEN_PAQUETE).values_list("evento_id", flat=True)
        )
        resultado = replace(
            resultado, eventos=[e for e in resultado.eventos if e["evento_id"] not in de_veta]
        )
        crear: list[Evento] = []
        actualizar: list[Evento] = []
        cambios: list[EventoCambio] = []
        sin_cambio = retiradas = 0
        deseados: dict[str, dict[str, Any]] = {}
        for e in resultado.eventos:
            fila = {
                "actor_id": actores[e["actor"]],
                "fecha": e["fecha"],
                "fecha_es_publicacion": e["fecha_es_publicacion"],
                "cvegeo": e["cvegeo"],
                "localidad": e["localidad"],
                "tipo_id": e["tipo"],
                "doc_id": e["doc_id"],
                "notas": e["notas"],
            }
            deseados[e["evento_id"]] = fila
            actual = existentes.get(e["evento_id"])
            if actual is None:
                crear.append(
                    Evento(
                        evento_id=e["evento_id"], version_id=version_id, primera_version_id=version_id, **fila
                    )
                )
                continue
            antes = {c: getattr(actual, c) for c in _CAMPOS if getattr(actual, c) != fila[c]}
            reactivar = not actual.vigente
            if not antes and not reactivar:
                sin_cambio += 1
                continue
            despues = {c: fila[c] for c in antes}
            if reactivar:
                antes["vigente"], despues["vigente"] = False, True
            cambios.append(
                EventoCambio(
                    clave=e["evento_id"],
                    version_id=version_id,
                    antes={k: _json(v) for k, v in antes.items()},
                    despues={k: _json(v) for k, v in despues.items()},
                )
            )
            for c, nuevo in despues.items():
                setattr(actual, c, nuevo)
            actual.version_id = version_id
            actual.vigente = True
            actualizar.append(actual)

        docs_alcance = alcance.documentos_en_alcance()
        for clave, actual in existentes.items():
            if clave not in resultado.ids_en_paquete and actual.vigente and actual.doc_id in docs_alcance:
                cambios.append(
                    EventoCambio(
                        clave=clave,
                        version_id=version_id,
                        antes={"vigente": True},
                        despues={"vigente": False},
                    )
                )
                actual.vigente = False
                actual.version_id = version_id
                actualizar.append(actual)
                retiradas += 1

        Evento.objects.bulk_create(crear)
        if actualizar:
            Evento.objects.bulk_update(actualizar, [*_CAMPOS, "version_id", "vigente"], batch_size=500)
        EventoCambio.objects.bulk_create(cambios)

        ids = {e.evento_id: e.pk for e in (*existentes.values(), *crear)}
        self._con_quien({ids[e["evento_id"]]: {actores[c] for c in e["con"]} for e in resultado.eventos})
        return Contadores(len(crear), len(actualizar) - retiradas, sin_cambio, retiradas)

    def _con_quien(self, deseado: Mapping[int, set[int]]) -> None:
        if not deseado:
            return
        actuales: dict[int, set[int]] = {}
        for evento_id, actor_id in EventoActor.objects.filter(evento_id__in=list(deseado)).values_list(
            "evento_id", "actor_id"
        ):
            actuales.setdefault(evento_id, set()).add(actor_id)
        EventoActor.objects.bulk_create(
            [
                EventoActor(evento_id=e, actor_id=a)
                for e, actores in deseado.items()
                for a in actores - actuales.get(e, set())
            ]
        )
        for e, actores in deseado.items():
            sobran = actuales.get(e, set()) - actores
            if sobran:
                EventoActor.objects.filter(evento_id=e, actor_id__in=list(sobran)).delete()
