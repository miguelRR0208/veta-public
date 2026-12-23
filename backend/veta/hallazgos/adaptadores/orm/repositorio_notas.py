"""Repositorio de las notas privadas (implementa `RepositorioNotas`, E5, sesión 2).

La liga es polimórfica: un territorio por su `cvegeo`, un actor por su clave o un hallazgo de la campaña por
su id de negocio. Se resuelve por SQL, sin importar a otros módulos (frontera de ADR-012). Todo corre en el
contexto de seguridad de la campaña activa (RLS forzada, RT-05).
"""

from collections import defaultdict
from collections.abc import Iterable

from django.db import connection

from .hallazgo import Hallazgo, Nota

_POR_CLAVE = {
    "territorio": "SELECT id FROM oro.territorio WHERE cvegeo = %s",
    "actor": "SELECT id FROM oro.actor WHERE clave = %s",
}
_POR_ID = {
    "territorio": "SELECT id, cvegeo FROM oro.territorio WHERE id = ANY(%s)",
    "actor": "SELECT id, clave FROM oro.actor WHERE id = ANY(%s)",
}


class RepositorioNotasOrm:
    def resolver(self, campana_id: int, ligada_tipo: str, ligada_clave: str) -> int | None:
        if ligada_tipo == "hallazgo":
            return (
                Hallazgo.objects.filter(campana_id=campana_id, hallazgo_id=ligada_clave)
                .values_list("id", flat=True)
                .first()
            )
        with connection.cursor() as c:
            c.execute(_POR_CLAVE[ligada_tipo], [ligada_clave])
            fila = c.fetchone()
        return None if fila is None else int(fila[0])

    def crear(
        self,
        campana_id: int,
        texto: str,
        ligada_tipo: str | None,
        ligada_id: int | None,
        usuario_id: int | None,
    ) -> int:
        nota = Nota.objects.create(
            campana_id=campana_id,
            texto=texto,
            ligada_tipo=ligada_tipo,
            ligada_id=ligada_id,
            creado_por=usuario_id,
            actualizado_por=usuario_id,
        )
        return int(nota.pk)

    def editar(self, campana_id: int, nota_id: int, texto: str, usuario_id: int | None) -> bool:
        nota = Nota.objects.filter(campana_id=campana_id, pk=nota_id).first()
        if nota is None:
            return False
        nota.texto, nota.actualizado_por = texto, usuario_id
        nota.save(update_fields=["texto", "actualizado_por", "actualizado_en"])
        return True

    def borrar(self, campana_id: int, nota_id: int) -> bool:
        borradas, _ = Nota.objects.filter(campana_id=campana_id, pk=nota_id).delete()
        return borradas > 0


def claves_de_ligas(notas: Iterable[Nota]) -> dict[tuple[str, int], str]:
    """La clave legible de lo que liga cada nota (cvegeo, clave del actor o id del hallazgo)."""
    por_tipo: dict[str, set[int]] = defaultdict(set)
    for n in notas:
        if n.ligada_tipo and n.ligada_id is not None:
            por_tipo[n.ligada_tipo].add(n.ligada_id)
    claves: dict[tuple[str, int], str] = {}
    for tipo, ids in por_tipo.items():
        if tipo == "hallazgo":
            filas = list(Hallazgo.objects.filter(pk__in=ids).values_list("id", "hallazgo_id"))
        else:
            with connection.cursor() as c:
                c.execute(_POR_ID[tipo], [list(ids)])
                filas = list(c.fetchall())
        claves |= {(tipo, int(i)): str(clave) for i, clave in filas}
    return claves
