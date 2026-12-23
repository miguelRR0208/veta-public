"""Oraciones de lectura de «Mi estado» (`oro.estado_lectura`; UI-15; RF-M1-15; E13, sesión 6).

- **Actualizar** (al llegar indicadores nuevos y al cargar la semilla): arma cada tarjeta con plantilla, saca
  su oración (`dominio/lecturas_estado.py`) y el resumen de cada tema. Si la oración vigente ya dice lo mismo
  (mismo periodo y mismas cifras) no se toca, aunque el operador la haya redactado a su manera; si cambió, la
  vigente se retira y la nueva queda **por revisar**, con un aviso (IC-18). Una oración **sin revisar** cuyo
  texto cambió porque cambió la plantilla también se reemplaza. Una oración que ya no tiene de dónde salir se
  retira.
- **Revisar** (desde el panel): una persona acepta la oración o la redacta de otra forma, sin números que no
  estén en sus datos (R11, misma regla que los datos citables). Solo lo revisado y vigente se muestra.

Son datos públicos de la entidad: no dependen de la campaña. La bitácora no guarda el texto.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol

from veta.plataforma.aplicacion import operacion
from veta.territorial.dominio.citables import DatoNoCitable, validar_frase
from veta.territorial.dominio.estado import armar
from veta.territorial.dominio.lecturas_estado import PRECISION_BAJA, Lectura, leer_tarjeta, resumir
from veta.territorial.puertos.estado import LectorEstado

OBJETO = "oro.estado_lectura"
AVISO_POR_REVISAR = "lecturas_por_revisar"

Duenio = tuple[str, str]  # («tema» o «tarjeta», clave)


class NoEncontrada(LookupError):
    pass


class LecturaInvalida(ValueError):
    pass


@dataclass(frozen=True)
class LecturaNueva:
    duenio: Duenio
    cvegeo: str
    periodo: str
    texto: str
    valores: dict[str, str]
    cifra: Decimal | None = None
    cifra_texto: str | None = None
    etiqueta: str | None = None


@dataclass(frozen=True)
class LecturaGuardada:
    id: int
    duenio: Duenio
    periodo: str
    texto: str
    valores: dict[str, str]
    revisada: bool
    vigente: bool


class RepositorioLecturas(Protocol):
    def vigentes(self, cvegeo: str) -> dict[Duenio, LecturaGuardada]: ...

    def lectura(self, lectura_id: int) -> LecturaGuardada | None: ...

    def crear(self, nueva: LecturaNueva, usuario_id: int | None) -> int:
        """Crea la oración vigente y sin revisar."""
        ...

    def retirar(self, lectura_id: int, usuario_id: int | None) -> None: ...

    def revisar(self, lectura_id: int, texto: str, usuario_id: int | None, ahora: datetime) -> None: ...


def _bitacora(accion: str, lectura_id: int, usuario_id: int | None, **detalle: object) -> None:
    operacion.registrar_en_bitacora(
        accion, objeto_tipo=OBJETO, objeto_id=lectura_id, usuario_id=usuario_id, detalle=dict(detalle) or None
    )


def _de_tarjeta(clave: str, cvegeo: str, lectura: Lectura) -> LecturaNueva:
    return LecturaNueva(
        duenio=("tarjeta", clave),
        cvegeo=cvegeo,
        periodo=lectura.periodo,
        texto=lectura.texto,
        valores=lectura.valores,
        cifra=lectura.cifra,
        cifra_texto=lectura.cifra_texto,
        etiqueta=lectura.etiqueta,
    )


def calcular_lecturas(lector: LectorEstado) -> list[LecturaNueva]:
    """Las oraciones que tocan hoy con los datos de oro (sin guardar nada)."""
    entidad = lector.entidad(None)
    if entidad is None:
        return []
    temas = [t for t in lector.temas() if t.padre is None]
    tarjetas = [t for t in lector.tarjetas() if t.plantilla]
    series = lector.series([t.clave for t in tarjetas])
    indicadores = sorted({s.indicador for definidas in series.values() for s in definidas})
    puntos = lector.puntos(entidad.cvegeo, indicadores)
    referencias = lector.referencias(indicadores)
    excluir = {p.dato_id for lista in puntos.values() for p in lista if PRECISION_BAJA in p.marcas}

    por_tarjeta: dict[str, Lectura] = {}
    for t in tarjetas:
        lectura = leer_tarjeta(
            t.plantilla, armar(t.eje, series[t.clave], puntos, referencias), t.unidad, excluir, t.titulo
        )
        if lectura is not None:
            por_tarjeta[t.clave] = lectura

    nuevas = [
        _de_tarjeta(t.clave, entidad.cvegeo, por_tarjeta[t.clave])
        for t in tarjetas
        if t.con_lectura and t.clave in por_tarjeta
    ]
    for tema in temas:
        resumen = resumir([por_tarjeta[c] for c in tema.resumen if c in por_tarjeta])
        if resumen is not None:
            nuevas.append(
                LecturaNueva(
                    duenio=("tema", tema.clave),
                    cvegeo=entidad.cvegeo,
                    periodo=resumen.periodo,
                    texto=resumen.texto,
                    valores=resumen.valores,
                )
            )
    return nuevas


def actualizar_lecturas(
    *, lector: LectorEstado, repo: RepositorioLecturas, usuario_id: int | None = None
) -> int:
    """Propone las oraciones que cambiaron y retira las que ya no salen; devuelve cuántas se propusieron."""
    entidad = lector.entidad(None)
    if entidad is None:
        return 0
    vigentes = repo.vigentes(entidad.cvegeo)
    propuestas = 0
    for nueva in calcular_lecturas(lector):
        actual = vigentes.pop(nueva.duenio, None)
        if (
            actual is not None
            and actual.periodo == nueva.periodo
            and actual.valores == nueva.valores
            # Sin revisar, una plantilla nueva reemplaza al texto viejo; revisada, se queda la del operador.
            and (actual.revisada or actual.texto == nueva.texto)
        ):
            continue
        if actual is not None:
            repo.retirar(actual.id, usuario_id)
            _bitacora("cambio", actual.id, usuario_id, motivo="datos_nuevos")
        lectura_id = repo.crear(nueva, usuario_id)
        _bitacora("alta", lectura_id, usuario_id, duenio=":".join(nueva.duenio), periodo=nueva.periodo)
        propuestas += 1
    for sobrante in vigentes.values():
        repo.retirar(sobrante.id, usuario_id)
        _bitacora("baja", sobrante.id, usuario_id, motivo="sin_datos_o_sin_plantilla")
    if propuestas:
        operacion.emitir_aviso(
            AVISO_POR_REVISAR,
            f"Mi estado: {propuestas} "
            f"{'oración de lectura espera' if propuestas == 1 else 'oraciones de lectura esperan'} "
            "revisión en el panel. Mientras tanto la pantalla muestra las cifras sin oración.",
        )
    return propuestas


def revisar_lectura(
    lectura_id: int,
    *,
    texto: str | None = None,
    repo: RepositorioLecturas,
    usuario_id: int | None,
    ahora: datetime | None = None,
) -> str:
    """Acepta la oración (o la redacción del operador) y devuelve el texto que quedó."""
    guardada = repo.lectura(lectura_id)
    if guardada is None:
        raise NoEncontrada(f"No existe la oración {lectura_id}")
    if not guardada.vigente:
        raise LecturaInvalida("La oración ya no está vigente: llegaron datos nuevos")
    try:
        final = validar_frase(texto if texto is not None else guardada.texto, guardada.valores)
    except DatoNoCitable as error:
        raise LecturaInvalida(str(error).replace("en el dato", "en sus datos")) from error
    repo.revisar(lectura_id, final, usuario_id, ahora or datetime.now(UTC))
    _bitacora("revision", lectura_id, usuario_id, redaccion_propia=final != guardada.texto)
    return final
