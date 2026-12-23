"""Repositorio de hallazgos con el ORM (implementa `RepositorioHallazgos`).

Corre dentro del contexto de seguridad de la campaña: la seguridad por fila está forzada en todas las tablas.
Solo crea; lo que la campaña ya tiene no se toca (puede estar revisado o corregido por una persona).
"""

from collections.abc import Mapping

from veta.hallazgos.dominio.importacion import ResultadoHallazgos

from .hallazgo import Hallazgo, HallazgoActor, HallazgoEvidencia, HallazgoMunicipio, HallazgoTema


class RepositorioHallazgosOrm:
    def existentes_de(self, campana_id: int) -> set[str]:
        return set(Hallazgo.objects.filter(campana_id=campana_id).values_list("hallazgo_id", flat=True))

    def guardar(
        self,
        campana_id: int,
        resultado: ResultadoHallazgos,
        version_id: int,
        actores: Mapping[str, int],
        temas: Mapping[str, int],
    ) -> None:
        creados = Hallazgo.objects.bulk_create(
            [
                Hallazgo(
                    campana_id=campana_id,
                    hallazgo_id=h["hallazgo_id"],
                    fecha=h["fecha"],
                    oracion=h["oracion"],
                    tipo_id=h["tipo"],
                    confianza_id=h["confianza"],
                    caducidad=h["caducidad"],
                    estado_id="borrador",
                    origen_id="importado",
                    notas=h["notas"],
                    version_id=version_id,
                )
                for h in resultado.hallazgos
            ]
        )
        por_id = {h.hallazgo_id: h for h in creados}
        HallazgoActor.objects.bulk_create(
            HallazgoActor(campana_id=campana_id, hallazgo=por_id[h["hallazgo_id"]], actor_id=actores[a])
            for h in resultado.hallazgos
            for a in h["actores"]
        )
        HallazgoTema.objects.bulk_create(
            HallazgoTema(campana_id=campana_id, hallazgo=por_id[h["hallazgo_id"]], tema_id=temas[t])
            for h in resultado.hallazgos
            for t in h["temas"]
        )
        HallazgoMunicipio.objects.bulk_create(
            HallazgoMunicipio(campana_id=campana_id, hallazgo=por_id[h["hallazgo_id"]], cvegeo=m)
            for h in resultado.hallazgos
            for m in h["municipios"]
        )
        HallazgoEvidencia.objects.bulk_create(
            HallazgoEvidencia(
                campana_id=campana_id,
                hallazgo=por_id[h["hallazgo_id"]],
                tipo_evidencia_id=tipo,
                referencia_id=referencia,
                clave=clave,
            )
            for h in resultado.hallazgos
            for tipo, referencia, clave in h["evidencia"]
        )
