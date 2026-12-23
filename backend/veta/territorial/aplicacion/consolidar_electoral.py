"""Caso de uso: pasar los cómputos por casilla del IEEZ de plata a oro (E3, commit 6; ADR-017, ADR-018,
ADR-027; decisiones del Plan, «E3 en curso»).

Escucha `plata.conjunto_validado` (cargas completas o parciales: lo detenido en plata no llega). Por cada
elección del archivo (proceso y cargo):

1. **Boleta.** Lee los encabezados de las actas como opciones (D-23). Un encabezado desconocido, votos en una
   columna de reserva o un proceso sin jornada conocida detienen todo: no se escribe nada en oro. Una
   columna de independiente idéntica a otra en todas las actas es copia (Guadalupe 2021) y no pasa, con aviso.
2. **Marco.** 2024 se liga al marco provisional (`mgs_32`). 2021 tiene su propio marco «por número de
   sección», sin geometría: cada sección toma el municipio de la sección con el mismo número en el
   provisional o, si no existe ahí, del nombre que publica el IEEZ; y se liga al provisional con proporción 1
   (`base = numero_seccion`, estimado). Las que no existen en el provisional se avisan y quedan sin
   correspondencia.
3. **Casillas.** Tipo normalizado (D-24) desde el texto o las columnas del IEEZ. Sección del marco de la
   elección; si no está, sin sección y con aviso (cuenta en el municipio). Municipio desde la sección o, si
   no hay, por nombre (`catalogos/equivalencias_nombre.csv`); VOTOMEX no tiene municipio. Una casilla con
   tipo ilegible, o repetida, se detiene (todas sus copias). Anuladas: sin votos ni total.
4. **Votos.** Una fila por opción que compitió en la casilla (celda vacía = no compitió, no hay fila). Las
   marcas de plata viajan: las de una columna de votos, al voto; las demás (el total), a la casilla.

El reporte es la carga de esta consolidación en `plata.carga` (regla `REGLA_ORO`) con sus validaciones:
avisos por sección fuera del marco, nombre que no se liga, municipio que no coincide, columna copiada, y un
resumen por elección de casillas con suma fuera de tolerancia y de anuladas. Idempotente: si ya hay carga
para la versión con esta regla, no hace nada.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Any, Protocol

from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion import cargas_externas
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna
from veta.ingesta.aplicacion.consultas import ActaLeida, LectorConfigurado
from veta.plataforma.aplicacion import operacion as servicios
from veta.territorial.aplicacion.consolidar_marco import ACUERDO_PROVISIONAL
from veta.territorial.dominio.boleta import ALIAS_IEEZ_2021, EncabezadoDesconocido, Opcion, leer_boleta
from veta.territorial.dominio.casillas import CasillaInvalida, TipoCasilla, casilla_2021, casilla_2024
from veta.territorial.dominio.elecciones import (
    EleccionDesconocida,
    cargo_de,
    columnas_copiadas,
    jornada_de,
    nombre_para_ligar,
    reservadas_con_votos,
)
from veta.territorial.puertos.electoral import (
    CasillaParaGuardar,
    EleccionParaGuardar,
    MarcoParaGuardar,
    RepositorioElectoral,
    SeccionDelMarco,
    SeccionNueva,
    VotoParaGuardar,
)

Transaccion = Callable[[], AbstractContextManager[Any]]

REGLA_ORO = "territorial.electoral-1"
EVENTO_ELECTORAL_ACTUALIZADO = "oro.electoral_actualizado"
ENTIDAD_IEEZ = "32"  # el IEEZ es el instituto electoral de Zacatecas
PROCESO_2021 = "2020-2021"
ACUERDO_2021 = "2021, por número de sección"
METODO_2021 = "mismo número de sección, proporción 1; estimado (ADR-027)"
VOTOMEX = "votomex"
SUMA = "suma_fuera_tolerancia"
REPETIDO = "identificador_repetido"


class MarcoInexistente(LookupError):
    """Falta el marco provisional: se consolida primero `mgs_32` y el despachador reintenta (ADR-038)."""


class LectorComputos(Protocol):
    def es_computos_ieez(self, version_id: int) -> bool: ...

    def actas_ieez(self, version_id: int) -> list[ActaLeida]: ...


class Cargas(Protocol):
    def carga_existente(self, version_id: int, regla: str) -> bool: ...

    def registrar(
        self,
        version_id: int,
        regla: str,
        *,
        filas_leidas: int,
        filas_cargadas: int,
        incidencias: Sequence[IncidenciaExterna],
    ) -> str:
        """Registra la carga y sus validaciones; devuelve su estado (completa, parcial o detenida)."""
        ...


class CargasIngesta:
    """La carga de esta consolidación queda en la plata de ingesta (patrón de las cargas externas)."""

    def carga_existente(self, version_id: int, regla: str) -> bool:
        return cargas_externas.carga_existente(version_id, regla) is not None

    def registrar(
        self,
        version_id: int,
        regla: str,
        *,
        filas_leidas: int,
        filas_cargadas: int,
        incidencias: Sequence[IncidenciaExterna],
    ) -> str:
        return cargas_externas.registrar_carga_externa(
            version_id,
            regla,
            filas_leidas=filas_leidas,
            filas_cargadas=filas_cargadas,
            incidencias=incidencias,
        ).estado


class Publicador(Protocol):
    def publicar(self, evento: EventoDominio) -> bool: ...


class Operacion:
    """Eventos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)


@dataclass(frozen=True)
class ResultadoElectoral:
    estado: str
    casillas: dict[tuple[str, int], int]  # (cargo D-22, año) → casillas guardadas


@dataclass(frozen=True)
class _Plan:
    proceso: str
    cargo_ieez: str
    cargo: str
    actas: list[ActaLeida]
    opciones: tuple[Opcion, ...]

    @property
    def nombre(self) -> str:
        return f"{self.cargo_ieez} {jornada_de(self.proceso).year}"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _aviso(regla: str, detalle: str, *, alcance: str = "archivo") -> IncidenciaExterna:
    return IncidenciaExterna(regla=regla, detalle=detalle, accion="avisar", alcance=alcance)


def _detener_archivo(regla: str, detalle: str) -> IncidenciaExterna:
    return IncidenciaExterna(regla=regla, detalle=detalle, accion="detener", alcance="archivo")


def _detener_registro(
    acta: ActaLeida, regla: str, columna: str, detalle: str, valor: str | None
) -> IncidenciaExterna:
    return IncidenciaExterna(
        regla=regla,
        detalle=detalle,
        accion="detener",
        alcance="registro",
        miembro=acta.hoja,
        fila=acta.fila_hoja,
        columna=columna,
        valor_leido=valor,
        registro={
            "fila_origen": acta.fila_origen,
            "municipio": acta.municipio_ieez,
            "seccion": acta.seccion,
            "casilla": acta.tipo_casilla,
            "total_votos": acta.total_votos,
            "votos": dict(acta.votos),
        },
    )


def _encabezados(actas: Sequence[ActaLeida]) -> list[str]:
    vistos: dict[str, None] = {}
    for acta in actas:
        vistos.update(dict.fromkeys(acta.votos))
    return list(vistos)


def _planear(actas: Sequence[ActaLeida], incidencias: list[IncidenciaExterna]) -> list[_Plan]:
    """Agrupa por elección y lee la boleta; las incidencias que detienen todo quedan en `incidencias`."""
    grupos: dict[tuple[str, str], list[ActaLeida]] = defaultdict(list)
    for acta in actas:
        grupos[(acta.proceso, acta.cargo)].append(acta)
    planes: list[_Plan] = []
    for (proceso, cargo_ieez), propias in grupos.items():
        try:
            cargo = cargo_de(cargo_ieez)
            jornada_de(proceso)
            alias = ALIAS_IEEZ_2021 if proceso == PROCESO_2021 else None
            boleta = leer_boleta(_encabezados(propias), alias)
        except (EleccionDesconocida, EncabezadoDesconocido) as error:
            incidencias.append(_detener_archivo("formato_no_admitido", f"{cargo_ieez} {proceso}: {error}"))
            continue
        con_votos = [a.votos for a in propias if not a.anulada]
        reservadas = reservadas_con_votos(con_votos, boleta.reservadas)
        for columna, votos in reservadas.items():
            incidencias.append(
                _detener_archivo(
                    "columna_reservada_con_votos",
                    f"{cargo_ieez} {proceso}: la columna de reserva «{columna}» trae {votos} votos; "
                    "el formato cambió y no se adivina a quién pertenecen",
                )
            )
        independientes = [o.clave_columna for o in boleta.opciones if o.tipo == "independiente"]
        copias = columnas_copiadas(con_votos, independientes)
        for copia, original in copias.items():
            incidencias.append(
                _aviso(
                    "columna_copiada",
                    f"{cargo_ieez} {proceso}: «{copia}» repite a «{original}» en todas las casillas; "
                    "es una copia y no pasa a oro",
                )
            )
        opciones = tuple(o for o in boleta.opciones if o.clave_columna not in copias)
        planes.append(_Plan(proceso, cargo_ieez, cargo, propias, opciones))
    return planes


class _Municipios:
    """Municipio de una casilla por su nombre, con los avisos de los nombres que no se ligan."""

    def __init__(self, por_nombre: Mapping[str, str]) -> None:
        self.por_nombre = por_nombre
        self.sin_pareja: Counter[str] = Counter()

    def de(self, nombre: str) -> str | None:
        if not nombre.strip() or nombre_para_ligar(nombre) == VOTOMEX:
            return None
        cvegeo = self.por_nombre.get(nombre_para_ligar(nombre))
        if cvegeo is None:
            self.sin_pareja[nombre] += 1
        return cvegeo


def _marco_2021(
    actas: Sequence[ActaLeida],
    provisional: Mapping[int, SeccionDelMarco],
    municipios: _Municipios,
    version_id: int,
    repo: RepositorioElectoral,
    incidencias: list[IncidenciaExterna],
) -> tuple[int, dict[int, SeccionDelMarco]]:
    """Crea o actualiza el marco de 2021 por número de sección, sus secciones y su correspondencia."""
    distritos: dict[int, Counter[int]] = defaultdict(Counter)
    nombres: dict[int, str] = {}
    for acta in actas:
        if acta.seccion is None:
            continue
        nombres.setdefault(acta.seccion, acta.municipio_ieez)
        if acta.distrito_local is not None:
            distritos[acta.seccion][acta.distrito_local] += 1
    nuevas: list[SeccionNueva] = []
    for numero in sorted(nombres):
        del_provisional = provisional.get(numero)
        cvegeo = del_provisional.cvegeo_mun if del_provisional else municipios.de(nombres[numero])
        if del_provisional is None:
            incidencias.append(
                _aviso(
                    "seccion_fuera_del_marco",
                    f"La sección {numero} de 2021 ({nombres[numero]}) no está en el marco provisional: "
                    "queda sin correspondencia y sus resultados solo cuentan en el municipio",
                )
            )
        if cvegeo is None:
            continue
        comunes = distritos[numero].most_common(1)
        nuevas.append(SeccionNueva(numero, cvegeo, comunes[0][0] if comunes else None))
    jornada = jornada_de(PROCESO_2021)
    marco_id = repo.guardar_marco(
        MarcoParaGuardar(
            cve_ent=ENTIDAD_IEEZ,
            acuerdo=ACUERDO_2021,
            procesos=PROCESO_2021,
            vigente_desde=jornada,
            vigente_hasta=jornada,
            distritos_federales=None,
            distritos_locales=len({s.distrito_local for s in nuevas if s.distrito_local is not None}),
            secciones=len(nuevas),
            version_id=version_id,
        )
    )
    ids = repo.guardar_secciones_sin_geometria(marco_id, ENTIDAD_IEEZ, nuevas)
    pares = [(ids[s.seccion], provisional[s.seccion].id) for s in nuevas if s.seccion in provisional]
    repo.guardar_correspondencias(pares, "numero_seccion", METODO_2021)
    return marco_id, {
        s.seccion: SeccionDelMarco(ids[s.seccion], s.cvegeo_mun, s.distrito_local) for s in nuevas
    }


def _tipo(acta: ActaLeida) -> TipoCasilla:
    if acta.proceso == PROCESO_2021:
        return casilla_2021(
            acta.tipo_casilla, acta.id_casilla, acta.ext_contigua, acta.seccion, acta.principio
        )
    return casilla_2024(acta.tipo_casilla)


def _casillas(
    plan: _Plan,
    secciones: Mapping[int, SeccionDelMarco],
    municipios: _Municipios,
    incidencias: list[IncidenciaExterna],
) -> list[CasillaParaGuardar]:
    leidas: list[tuple[ActaLeida, CasillaParaGuardar]] = []
    fuera: dict[int, list[ActaLeida]] = defaultdict(list)
    distinto: dict[int, list[ActaLeida]] = defaultdict(list)
    for acta in plan.actas:
        try:
            tipo = _tipo(acta)
        except CasillaInvalida as error:
            incidencias.append(
                _detener_registro(acta, "valor_fuera_catalogo", "casilla", str(error), acta.tipo_casilla)
            )
            continue
        seccion = None
        if tipo.tipo not in {"voto_anticipado", "extranjero"} and acta.seccion is not None:
            seccion = secciones.get(acta.seccion)
            if seccion is None:
                fuera[acta.seccion].append(acta)
        por_nombre = None if tipo.tipo == "extranjero" else municipios.de(acta.municipio_ieez)
        if seccion is not None and por_nombre is not None and por_nombre != seccion.cvegeo_mun:
            distinto[seccion.id].append(acta)
        votos: list[VotoParaGuardar] = []
        marcas_casilla: list[str] = []
        for columna, tipos in acta.marcas.items():
            if columna not in acta.votos:
                marcas_casilla.extend(tipos)
        if not acta.anulada:
            for opcion in plan.opciones:
                cantidad = acta.votos.get(opcion.clave_columna)
                if cantidad is not None:
                    votos.append(
                        VotoParaGuardar(
                            opcion.clave_columna, cantidad, tuple(acta.marcas.get(opcion.clave_columna, ()))
                        )
                    )
        leidas.append(
            (
                acta,
                CasillaParaGuardar(
                    fila_origen=acta.fila_origen,
                    seccion_id=seccion.id if seccion else None,
                    cvegeo_mun=seccion.cvegeo_mun if seccion else por_nombre,
                    distrito_local=acta.distrito_local,
                    tipo=tipo.tipo,
                    numero=tipo.numero,
                    contigua=tipo.contigua,
                    principio=tipo.principio,
                    anulada=acta.anulada,
                    lista_nominal=acta.lista_nominal,
                    total_votos=None if acta.anulada else acta.total_votos,
                    instalada=acta.instalada,
                    estatus_acta=acta.estatus_acta,
                    marcas=tuple(marcas_casilla),
                    votos=tuple(votos),
                ),
            )
        )

    for numero, propias in sorted(fuera.items()):
        incidencias.append(
            _aviso(
                "seccion_fuera_del_marco",
                f"{plan.nombre}: la sección {numero} ({propias[0].municipio_ieez}) no está en el "
                f"marco; {_plural(len(propias), 'casilla queda', 'casillas quedan')} sin sección, "
                "solo en el municipio",
            )
        )
    for propias in distinto.values():
        acta = propias[0]
        incidencias.append(
            _aviso(
                "municipio_no_coincide",
                f"{plan.nombre}: la sección {acta.seccion} es de otro municipio en el marco que el "
                f"que publica el IEEZ ({acta.municipio_ieez}); se usa el del marco",
            )
        )

    def clave(c: CasillaParaGuardar) -> tuple[object, ...]:
        return (c.cvegeo_mun, c.distrito_local, c.seccion_id, c.tipo, c.numero, c.contigua, c.principio)

    # Las que plata marcó con identificador repetido son casillas distintas mal numeradas por la fuente:
    # comparten identificador a propósito y no se detienen.
    repetidas = {
        k for k, n in Counter(clave(c) for _, c in leidas if REPETIDO not in c.marcas).items() if n > 1
    }
    casillas: list[CasillaParaGuardar] = []
    for acta, casilla in leidas:
        if REPETIDO not in casilla.marcas and clave(casilla) in repetidas:
            incidencias.append(
                _detener_registro(
                    acta,
                    "registro_duplicado",
                    "casilla",
                    f"{plan.nombre}: la casilla está repetida",
                    acta.tipo_casilla,
                )
            )
        else:
            casillas.append(casilla)

    mal_numeradas = sum(1 for c in casillas if REPETIDO in c.marcas)
    if mal_numeradas:
        incidencias.append(
            _aviso(
                "registro_duplicado",
                f"{plan.nombre}: {_plural(mal_numeradas, 'casilla', 'casillas')} con el mismo "
                "identificador que otra y votos distintos; pasan como casillas distintas, con la marca "
                "identificador_repetido",
            )
        )
    suma = sum(1 for c in casillas if SUMA in c.marcas)
    if suma:
        incidencias.append(
            _aviso(
                SUMA,
                f"{plan.nombre}: {_plural(suma, 'casilla', 'casillas')} cuyas partes no suman el total; "
                "pasan con el total publicado y la marca",
            )
        )
    anuladas = sum(1 for c in casillas if c.anulada)
    if anuladas:
        incidencias.append(
            _aviso(
                "casilla_anulada",
                f"{plan.nombre}: {_plural(anuladas, 'casilla anulada', 'casillas anuladas')} por el "
                "tribunal; sin votos y fuera de la participación",
            )
        )
    return casillas


def consolidar_computos(
    version_id: int,
    *,
    repo: RepositorioElectoral,
    lector: LectorComputos | None = None,
    cargas: Cargas | None = None,
    operacion: Publicador | None = None,
    transaccion: Transaccion = nullcontext,
) -> ResultadoElectoral | None:
    lector = lector or LectorConfigurado()
    cargas = cargas or CargasIngesta()
    operacion = operacion or Operacion()
    if not lector.es_computos_ieez(version_id) or cargas.carga_existente(version_id, REGLA_ORO):
        return None
    provisional_id = repo.marco_id(ENTIDAD_IEEZ, ACUERDO_PROVISIONAL)
    if provisional_id is None:
        raise MarcoInexistente("Falta el marco provisional (mgs_32): se consolida antes que los cómputos")
    actas = lector.actas_ieez(version_id)
    incidencias: list[IncidenciaExterna] = []
    planes = _planear(actas, incidencias)

    with transaccion():
        if any(i.detiene_archivo for i in incidencias):
            estado = cargas.registrar(
                version_id, REGLA_ORO, filas_leidas=len(actas), filas_cargadas=0, incidencias=incidencias
            )
            return ResultadoElectoral(estado, {})

        provisional = repo.secciones_del_marco(provisional_id)
        municipios = _Municipios(repo.municipios_por_nombre(ENTIDAD_IEEZ))
        marcos: dict[str, tuple[int, Mapping[int, SeccionDelMarco]]] = {}
        de_2021 = [a for p in planes if p.proceso == PROCESO_2021 for a in p.actas]
        if de_2021:
            marcos[PROCESO_2021] = _marco_2021(
                de_2021, provisional, municipios, version_id, repo, incidencias
            )

        guardadas: dict[tuple[str, int], int] = {}
        for plan in planes:
            marco_id, secciones = marcos.get(plan.proceso, (provisional_id, provisional))
            jornada = jornada_de(plan.proceso)
            eleccion_id = repo.guardar_eleccion(
                EleccionParaGuardar(
                    cve_ent=ENTIDAD_IEEZ,
                    cargo=plan.cargo,
                    anio=jornada.year,
                    fecha_jornada=jornada,
                    proceso=plan.proceso,
                    marco_id=marco_id,
                    version_id=version_id,
                )
            )
            casillas = _casillas(plan, secciones, municipios, incidencias)
            guardadas[(plan.cargo, jornada.year)] = repo.reemplazar_resultados(
                eleccion_id, plan.opciones, casillas
            )

        for nombre, veces in sorted(municipios.sin_pareja.items()):
            incidencias.append(
                _aviso(
                    "clave_inexistente",
                    f"El municipio «{nombre}» del IEEZ no se liga con el catálogo "
                    f"({_plural(veces, 'casilla', 'casillas')}); se agrega su nombre a "
                    "catalogos/equivalencias_nombre.csv",
                )
            )
        estado = cargas.registrar(
            version_id,
            REGLA_ORO,
            filas_leidas=len(actas),
            filas_cargadas=sum(guardadas.values()),
            incidencias=incidencias,
        )
        operacion.publicar(
            EventoDominio(
                EVENTO_ELECTORAL_ACTUALIZADO,
                {"version_id": version_id, "estado": estado},
                f"electoral:{version_id}",
            )
        )
    return ResultadoElectoral(estado, guardadas)
