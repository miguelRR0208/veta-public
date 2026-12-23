"""Repositorios ORM del verificador de cifras y de su configuración (E8, sesión 2)."""

from decimal import Decimal
from typing import Any

from veta.entorno.dominio.captura_encuestas import Casa
from veta.entorno.dominio.cifras import Liga, PeriodoNombrado
from veta.entorno.dominio.semillas_verificacion import (
    SemillaEscenario,
    SemillaLiga,
    SemillaMetrica,
    SemillaPeriodo,
    SemillaPostulacion,
)
from veta.entorno.puertos.verificacion import CifraGuardada, CotejoAGuardar

from .discurso import CifraCitada, Encuesta
from .encuestas import CasaEncuestadora
from .verificacion import CifraIndicador, EscenarioEncuesta, MetricaSerie, PostulacionEncuesta
from .verificacion import PeriodoNombrado as PeriodoOrm

# Los modelos de otro módulo se alcanzan por la llave, sin importar sus adaptadores (contrato de módulos).
Indicador: Any = CifraIndicador._meta.get_field("indicador").related_model
Actor: Any = PostulacionEncuesta._meta.get_field("actor").related_model


def _id_indicador(clave: str | None) -> int | None:
    if clave is None:
        return None
    pk = Indicador.objects.filter(clave=clave).values_list("pk", flat=True).first()
    if pk is None:
        raise LookupError(f"el indicador «{clave}» no está en el catálogo (cargar_indicadores)")
    return int(pk)


class RepositorioConfiguracionVerificacionOrm:
    def asegurar_liga(self, semilla: SemillaLiga) -> int:
        liga = semilla.liga
        if CifraIndicador.objects.filter(indicador_texto=liga.indicador_texto).exists():
            return 0
        CifraIndicador.objects.create(
            indicador_texto=liga.indicador_texto,
            indicador_id=_id_indicador(liga.indicador),
            motivo_id=liga.motivo,
            territorio=liga.territorio,
            agregacion_id=liga.agregacion,
            factor=liga.factor,
            tolerancia_relativa=liga.tolerancia_relativa,
            tolerancia_absoluta=liga.tolerancia_absoluta,
            nota=semilla.nota,
        )
        return 1

    def asegurar_periodo(self, semilla: SemillaPeriodo) -> int:
        _, creado = PeriodoOrm.objects.get_or_create(
            nombre=semilla.nombre,
            defaults={"inicio": semilla.inicio, "fin": semilla.fin, "nota": semilla.nota},
        )
        return int(creado)

    def asegurar_escenario(self, semilla: SemillaEscenario) -> int:
        _, creado = EscenarioEncuesta.objects.get_or_create(
            clave=semilla.clave, defaults={"nombre": semilla.nombre, "nota": semilla.nota}
        )
        return int(creado)

    def asegurar_metrica(self, semilla: SemillaMetrica) -> int:
        _, creado = MetricaSerie.objects.get_or_create(
            metrica_id=semilla.metrica, defaults={"grupo_id": semilla.grupo}
        )
        return int(creado)

    def asegurar_casa(self, casa: Casa) -> int:
        _, creado = CasaEncuestadora.objects.get_or_create(
            clave=casa.clave, defaults={"nombre": casa.nombre, "alias": list(casa.alias)}
        )
        return int(creado)

    def asegurar_postulacion(self, semilla: SemillaPostulacion) -> int:
        encuesta = Encuesta.objects.filter(encuesta_id=semilla.encuesta).first()
        if encuesta is None:
            raise LookupError(f"{semilla.encuesta} (no está registrada)")
        actores = dict(
            Actor.objects.filter(clave__in=[semilla.actor, semilla.postulado_por]).values_list("clave", "pk")
        )
        if faltan := [k for k in (semilla.actor, semilla.postulado_por) if k not in actores]:
            raise LookupError(f"{semilla.encuesta}: {', '.join(faltan)} fuera del catálogo de actores")
        _, creado = PostulacionEncuesta.objects.get_or_create(
            encuesta=encuesta,
            escenario=semilla.escenario,
            actor_id=actores[semilla.actor],
            defaults={"postulado_por_id": actores[semilla.postulado_por], "nota": semilla.nota},
        )
        return int(creado)


class RepositorioCotejoOrm:
    def ligas(self) -> dict[str, Liga]:
        return {
            f.indicador_texto: Liga(
                f.indicador_texto,
                f.indicador.clave if f.indicador_id else None,  # type: ignore[attr-defined]
                f.motivo_id,
                f.territorio or None,
                str(f.agregacion_id),
                Decimal(f.factor),
                Decimal(f.tolerancia_relativa),
                Decimal(f.tolerancia_absoluta),
            )
            for f in CifraIndicador.objects.select_related("indicador")
        }

    def periodos_nombrados(self) -> dict[str, PeriodoNombrado]:
        return {p.nombre: PeriodoNombrado(p.inicio, p.fin) for p in PeriodoOrm.objects.all()}

    def cifras(self) -> list[CifraGuardada]:
        filas = (
            CifraCitada.objects.filter(vigente=True)
            .order_by("cifra_id")
            .values(
                "id",
                "cifra_id",
                "afirmacion__actor__clave",
                "indicador_texto",
                "valor",
                "valor_maximo",
                "periodo_referido",
                "afirmacion__documento__fecha",
                "territorio",
                "estado_id",
                "estado_origen_id",
            )
        )
        return [
            CifraGuardada(
                f["id"],
                f["cifra_id"],
                f["afirmacion__actor__clave"],
                f["indicador_texto"],
                f["valor"],
                f["valor_maximo"],
                f["periodo_referido"],
                f["afirmacion__documento__fecha"],
                f["territorio"],
                f["estado_id"],
                f["estado_origen_id"],
            )
            for f in filas
        ]

    def guardar(self, cifra_id: int, cotejo: CotejoAGuardar) -> bool:
        cifra = CifraCitada.objects.get(pk=cifra_id)
        nuevos: dict[str, Any] = {
            "motivo_id": cotejo.motivo,
            "indicador_id": _id_indicador(cotejo.indicador),
            "indicador_valor_id": cotejo.indicador_valor,
            "periodo_inicio": cotejo.periodo_inicio,
            "periodo_fin": cotejo.periodo_fin,
            "cotejo": cotejo.rastro,
        }
        if cotejo.calculado:
            nuevos["estado_id"] = cotejo.estado
            nuevos["estado_origen_id"] = "calculado"
            # Sin valor oficial no se borra lo que trajo el paquete (su nota de fuente o su valor).
            if cotejo.valor_oficial is not None:
                nuevos["valor_oficial"] = cotejo.valor_oficial
                nuevos["fuente_oficial_comparable"] = cotejo.fuente_oficial
        cambios = [k for k, v in nuevos.items() if getattr(cifra, k) != v]
        if not cambios:
            return False
        for k in cambios:
            setattr(cifra, k, nuevos[k])
        campos = [k.removesuffix("_id") if k.endswith("_id") else k for k in cambios]
        cifra.save(update_fields=[*campos, "actualizado_en"])
        return True
