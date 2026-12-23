"""Marcas de revisión con el ORM (implementa `RepositorioMarcas`). La tabla tiene seguridad por fila forzada:
cada consulta ve solo las marcas de la campaña del contexto (RT-05)."""

import re

from django.apps import apps
from django.db import IntegrityError, transaction
from django.utils import timezone

from veta.entorno.dominio.marcas import EntradaMarca
from veta.entorno.puertos.marcas import MarcaLeida, MarcaRepetida

from .conversacion import AnuncioPolitico, MarcaRevision
from .discurso import Afirmacion, Documento

_GRUPO = re.compile(r"b-[\w-]{1,40}")  # los grupos de boletín se calculan en el momento: solo su forma


class RepositorioMarcasOrm:
    def catalogos(self) -> tuple[set[str], set[str]]:
        tipos = apps.get_model("plataforma", "DomTipoMarcaRevision").objects.filter(activo=True)
        motivos = apps.get_model("plataforma", "DomMotivoMarcaRevision").objects.filter(activo=True)
        return set(tipos.values_list("clave", flat=True)), set(motivos.values_list("clave", flat=True))

    def existe(self, objeto_tipo: str, clave: str) -> bool:
        if objeto_tipo == "afirmacion":
            return Afirmacion.objects.filter(afirmacion_id=clave, vigente=True).exists()
        if objeto_tipo == "documento":
            return Documento.objects.filter(doc_id=clave, vigente=True).exists()
        if objeto_tipo == "anuncio":
            return AnuncioPolitico.objects.filter(anuncio_id=clave, vigente=True).exists()
        return objeto_tipo == "grupo_boletin" and bool(_GRUPO.fullmatch(clave))

    def marcar(self, campana_id: int, e: EntradaMarca, usuario_id: int | None) -> int:
        try:
            with transaction.atomic():
                marca = MarcaRevision.objects.create(
                    campana_id=campana_id,
                    tipo_id=e.tipo,
                    motivo_id=e.motivo,
                    objeto_tipo=e.objeto_tipo,
                    objeto_clave=e.objeto_clave,
                    nota=e.nota,
                    marcado_por=usuario_id,
                )
        except IntegrityError as error:
            raise MarcaRepetida(f"Ya está marcado {e.objeto_tipo} «{e.objeto_clave}» con ese tipo") from error
        return int(marca.pk)

    def cambiar_estado(self, campana_id: int, marca_id: int, estado: str, usuario_id: int | None) -> bool:
        return bool(
            MarcaRevision.objects.filter(pk=marca_id, campana_id=campana_id).update(
                estado_id=estado, revisado_por=usuario_id, revisado_en=timezone.now()
            )
        )

    def listar(self, campana_id: int) -> list[MarcaLeida]:
        return [
            MarcaLeida(
                m.pk, m.tipo_id, m.motivo_id, m.estado_id or "marcada", m.objeto_tipo, m.objeto_clave, m.nota,
                m.creado_en, m.revisado_en,
            )
            for m in MarcaRevision.objects.filter(campana_id=campana_id)
        ]  # fmt: skip
