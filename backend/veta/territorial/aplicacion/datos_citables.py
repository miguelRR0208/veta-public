"""Casos de uso de los datos citables (`oro.dato_citable`; RF-M1-11; E5, decisiones AD y 4 del 5 nov).

- **Marcar** (desde el panel): toma el valor más reciente del indicador en el territorio, con su periodo
  anterior en la misma metodología si lo hay, y genera la frase. Es la cifra oficial única del tema en el
  territorio: si ya había otra vigente, se retira. Un valor de precisión baja no se cita.
- **Revisar:** una persona acepta la frase o la redacta de otra forma, sin cifras nuevas (R7, R11). Solo lo
  revisado y vigente se usa (la regla `cifra_titular` del motor de hallazgos).
- **Retirar:** deja de ser vigente.
- **Actualizar** (al llegar indicadores nuevos): un dato cuyo valor ya no es el más reciente deja de ser
  vigente y se propone uno nuevo sin revisar con el valor nuevo; el operador recibe un aviso (IC-18). La
  cifra titular que salía del anterior caduca `sin_sustento` en la siguiente corrida del motor.

Los datos citables son públicos (son cifras oficiales, no interpretación): no dependen de la campaña. Revisar
y retirar publican `oro.datos_citables_actualizados` con quien lo hizo, para que el motor corra en sus
campañas. La bitácora no guarda la frase.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol

from veta.compartido.cifras import frase_cifra
from veta.compartido.eventos import EventoDominio
from veta.plataforma.aplicacion import operacion
from veta.territorial.dominio.citables import DatoNoCitable, validar_frase, validar_valor

OBJETO = "oro.dato_citable"
EVENTO_CITABLES = "oro.datos_citables_actualizados"
AVISO_POR_REVISAR = "datos_citables_por_revisar"


class NoEncontrado(LookupError):
    pass


@dataclass(frozen=True)
class ValorCitable:
    valor_id: int
    indicador_id: int
    territorio_id: int
    tema_id: int
    cvegeo: str
    territorio: str
    indicador: str
    unidad: str
    valor: Decimal
    periodo: str
    fuente: str
    cv: Decimal | None
    marcas: tuple[str, ...]
    anterior_id: int | None = None
    valor_anterior: Decimal | None = None
    periodo_anterior: str | None = None

    def frase(self) -> tuple[str, dict[str, str]]:
        anterior = None
        if self.anterior_id is not None and self.valor_anterior is not None and self.periodo_anterior:
            anterior = (self.valor_anterior, self.periodo_anterior)
        return frase_cifra(
            territorio=self.territorio,
            indicador=self.indicador,
            unidad=self.unidad,
            valor=self.valor,
            periodo=self.periodo,
            fuente=self.fuente,
            anterior=anterior,
        )


@dataclass(frozen=True)
class DatoGuardado:
    id: int
    valor_id: int
    tema_id: int
    territorio_id: int
    frase: str
    revisado: bool
    vigente: bool


class RepositorioCitables(Protocol):
    def valor_mas_reciente(self, indicador_id: int, cvegeo: str) -> ValorCitable | None: ...

    def valor(self, valor_id: int) -> ValorCitable | None: ...

    def vigente_de(self, tema_id: int, territorio_id: int) -> DatoGuardado | None: ...

    def dato(self, dato_id: int) -> DatoGuardado | None: ...

    def crear(self, valor: ValorCitable, frase: str, usuario_id: int | None) -> int:
        """Crea el dato vigente y sin revisar (con el periodo anterior si el valor lo trae)."""
        ...

    def retirar(self, dato_id: int, usuario_id: int | None) -> None: ...

    def revisar(self, dato_id: int, frase: str, usuario_id: int | None, ahora: datetime) -> None: ...

    def desactualizados(self) -> list[tuple[int, int]]:
        """(dato vigente, valor más reciente) de los datos cuyo valor ya no es el más reciente."""
        ...


def _bitacora(accion: str, dato_id: int, usuario_id: int | None, **detalle: object) -> None:
    operacion.registrar_en_bitacora(
        accion, objeto_tipo=OBJETO, objeto_id=dato_id, usuario_id=usuario_id, detalle=dict(detalle) or None
    )


def _publicar(accion: str, dato_id: int, usuario_id: int | None, ahora: datetime) -> None:
    operacion.publicar(
        EventoDominio(
            EVENTO_CITABLES,
            {"usuario_id": usuario_id},
            f"{EVENTO_CITABLES}:{accion}:{dato_id}:{ahora.isoformat()}",
        )
    )


def _crear(valor: ValorCitable, repo: RepositorioCitables, usuario_id: int | None) -> int:
    anterior = repo.vigente_de(valor.tema_id, valor.territorio_id)
    if anterior is not None:
        repo.retirar(anterior.id, usuario_id)
        _bitacora("baja", anterior.id, usuario_id, motivo="otro_dato_del_tema")
    frase, _ = valor.frase()
    nuevo = repo.crear(valor, frase, usuario_id)
    _bitacora("alta", nuevo, usuario_id, valor_id=valor.valor_id)
    return nuevo


def marcar_dato_citable(
    indicador_id: int, cvegeo: str, *, repo: RepositorioCitables, usuario_id: int | None
) -> int:
    valor = repo.valor_mas_reciente(indicador_id, cvegeo)
    if valor is None:
        raise NoEncontrado(f"El indicador no tiene valor en {cvegeo}")
    validar_valor(valor.cv, valor.marcas)
    return _crear(valor, repo, usuario_id)


def _vigente(dato_id: int, repo: RepositorioCitables) -> DatoGuardado:
    dato = repo.dato(dato_id)
    if dato is None:
        raise NoEncontrado(f"No existe el dato citable {dato_id}")
    if not dato.vigente:
        raise DatoNoCitable("El dato citable ya no está vigente")
    return dato


def revisar_dato_citable(
    dato_id: int,
    *,
    frase: str | None = None,
    repo: RepositorioCitables,
    usuario_id: int | None,
    ahora: datetime | None = None,
) -> None:
    dato = _vigente(dato_id, repo)
    valor = repo.valor(dato.valor_id)
    if valor is None:
        raise NoEncontrado(f"No existe el valor {dato.valor_id}")
    _, valores = valor.frase()
    final = validar_frase(frase if frase is not None else dato.frase, valores)
    momento = ahora or datetime.now(UTC)
    repo.revisar(dato_id, final, usuario_id, momento)
    _bitacora("revision", dato_id, usuario_id, redaccion_propia=final != dato.frase)
    _publicar("revision", dato_id, usuario_id, momento)


def retirar_dato_citable(
    dato_id: int, *, repo: RepositorioCitables, usuario_id: int | None, ahora: datetime | None = None
) -> None:
    _vigente(dato_id, repo)
    repo.retirar(dato_id, usuario_id)
    _bitacora("baja", dato_id, usuario_id)
    _publicar("baja", dato_id, usuario_id, ahora or datetime.now(UTC))


def actualizar_datos_citables(*, repo: RepositorioCitables, usuario_id: int | None = None) -> int:
    propuestos = 0
    for dato_id, valor_id in repo.desactualizados():
        repo.retirar(dato_id, usuario_id)
        _bitacora("cambio", dato_id, usuario_id, motivo="valor_mas_reciente", valor_id=valor_id)
        valor = repo.valor(valor_id)
        if valor is None:
            continue
        try:
            validar_valor(valor.cv, valor.marcas)
        except DatoNoCitable:
            continue
        frase, _ = valor.frase()
        nuevo = repo.crear(valor, frase, usuario_id)
        _bitacora("alta", nuevo, usuario_id, valor_id=valor.valor_id, reemplaza=dato_id)
        propuestos += 1
    if propuestos:
        operacion.emitir_aviso(
            AVISO_POR_REVISAR,
            f"Llegaron valores más recientes: {propuestos} "
            f"{'dato citable espera' if propuestos == 1 else 'datos citables esperan'} revisión en el panel.",
        )
    return propuestos
