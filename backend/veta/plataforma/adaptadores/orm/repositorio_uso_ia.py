"""Adaptador del registro de usos de IA sobre `operacion.uso_ia` (RT-12)."""

from veta.plataforma.adaptadores.orm.operacion import RegistroUsoIA
from veta.plataforma.puertos.uso_ia import UsoIA


class UsosIAOrm:
    def registrar(self, uso: UsoIA) -> int:
        fila = RegistroUsoIA.objects.create(
            proceso=uso.proceso,
            modelo=uso.modelo,
            entrada_ref=uso.entrada_ref,
            salida_ref=uso.salida_ref,
            creado_por=uso.usuario_id,
        )
        return int(fila.pk)

    def decidir(self, uso_id: int, decision: str, usuario_id: int | None) -> bool:
        return bool(
            RegistroUsoIA.objects.filter(pk=uso_id).update(
                decision_id=decision, revisado_por=usuario_id, actualizado_por=usuario_id
            )
        )
