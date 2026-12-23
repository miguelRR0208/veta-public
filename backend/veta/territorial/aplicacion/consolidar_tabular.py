"""Caso de uso: consolidar en oro los conjuntos tabulares genéricos y el DENUE (E7, Sesión 2).

Escucha `plata.conjunto_validado`, como el consolidador de la EIC. Atiende a las versiones que
guardan en `plata.dato_tabular` (Banxico, y cualquier conjunto tabular con su esquema) y al DENUE,
cuyos conteos por municipio se calculan al consolidar.

Se detiene sin escribir nada si:
- la versión no es tabular ni del DENUE, o su conjunto no tiene indicadores de una sola variable
  todavía (las columnas de los archivos nuevos se confirman al recibir el primer archivo real);
- la versión no tiene fecha de corte (se corrige con `corregir_ficha`, ADR-041);
- el universo no está completo: falta un municipio del catálogo o sobra un territorio que no
  existe (RT-03);
- una variable del catálogo trae texto en vez de número (el caso de la categoría D0-D4 de la
  sequía, I-052: su codificación a número está pendiente de decisión y no se inventa);
- una fila trae dimensiones que no son la fecha (el caso del SESNSP, I-040/I-041: el desglose por
  tipo de delito no cabe en `oro.indicador_valor` y su agregación está pendiente de definir).
Idempotente: mismo indicador, territorio, periodo y metodología, una sola fila.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from datetime import date
from decimal import Decimal
from typing import Any

from veta.compartido.calidad import UMBRAL_CV_PRECISION_BAJA
from veta.compartido.denue_niveles import nivel_de_actividad, total_del_area
from veta.compartido.eventos import EventoDominio
from veta.ingesta.aplicacion.consultas import FilaTabularLeida, LectorConfigurado, LectorTabularPlata
from veta.plataforma.aplicacion import operacion as servicios
from veta.territorial.dominio.valores import (
    ValorCanonico,
    ValorInvalido,
    armar_valor,
    periodo_de_corte,
    periodo_de_quincena,
    periodo_semestral,
    periodo_trimestral,
)

from .consolidar_valores import (
    ConsolidacionImposible,
    FilaReferencia,
    FilaValor,
    RepositorioReferencias,
    RepositorioValores,
)

Transaccion = Callable[[], AbstractContextManager[Any]]
# La cifra nacional de una encuesta viaja en plata con esta clave (E13, sesión 5; la misma de ingesta).
CLAVE_NACIONAL = "00"
PRECISION_BAJA = "precision_baja"


class Operacion:
    """Eventos de plataforma (ADR-039); las pruebas la sustituyen por un falso."""

    def publicar(self, evento: EventoDominio) -> bool:
        return servicios.publicar(evento)


def _periodo(frecuencia: str, fecha: date) -> tuple[date, date, str]:
    """El periodo de una fila según la frecuencia del indicador, calculado desde la fecha."""
    if frecuencia == "trimestral":
        return periodo_trimestral(fecha)
    if frecuencia == "quincenal":
        return periodo_de_quincena(fecha)
    if frecuencia == "semestral":
        return periodo_semestral(fecha)
    if frecuencia in ("anual", "quinquenal", "decenal", "por_evento"):
        return periodo_de_corte(fecha)
    raise ConsolidacionImposible(
        f"La frecuencia «{frecuencia}» no tiene regla de periodo: defínela antes de consolidar"
    )


def _fecha_de_fila(fila: FilaTabularLeida, corte: date, dimension: str = "fecha") -> date:
    texto = fila.dimensiones.get(dimension)
    if texto is None:
        return corte
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ConsolidacionImposible(
            f"La fila {fila.fila_origen} trae una fecha «{texto}» que no es AAAA-MM-DD"
        ) from None


def _periodo_de_fila(frecuencia: str, fila: FilaTabularLeida, corte: date) -> tuple[date, date, str]:
    """E8: un flujo anual del procesador trae `inicio` y `fecha` (1 ene a 31 dic): ese es el periodo, con el
    año como etiqueta. Sin `inicio`, la regla de la frecuencia."""
    fin = _fecha_de_fila(fila, corte)
    if "inicio" not in fila.dimensiones:
        return _periodo(frecuencia, fin)
    inicio = _fecha_de_fila(fila, corte, "inicio")
    if inicio > fin:
        raise ConsolidacionImposible(f"La fila {fila.fila_origen} trae un periodo al revés")
    if frecuencia == "trimestral":
        # E13, sesión 5 (ENOE): un trimestre completo lleva su etiqueta «AAAA-Tn»; nunca se suman trimestres.
        trimestre = periodo_trimestral(fin)
        if (inicio, fin) != trimestre[:2]:
            raise ConsolidacionImposible(
                f"La fila {fila.fila_origen} no es un trimestre completo ({inicio.isoformat()} a "
                f"{fin.isoformat()})"
            )
        return trimestre
    etiqueta = (
        str(fin.year)
        if (inicio.month, inicio.day, fin.month, fin.day) == (1, 1, 12, 31)
        else (f"{inicio.isoformat()}/{fin.isoformat()}")
    )
    return inicio, fin, etiqueta


def _universo_municipal(claves: set[str], repo: RepositorioValores) -> tuple[dict[str, int], set[str]]:
    """Las claves presentes deben existir en el catálogo y cubrir todos sus municipios. Un archivo que solo
    trae entidades (fuentes solo estatales: PIBE, IMSS; E8) no se mide contra los municipios: no tiene
    ninguno."""
    ids = repo.territorios(claves)
    desconocidos = sorted(claves - set(ids))
    if desconocidos:
        raise ConsolidacionImposible(f"Territorios que no están en el catálogo: {', '.join(desconocidos)}")
    if claves and all(len(c) == 2 for c in claves):
        return ids, set()
    entidades = {c[:2] for c in claves if len(c) == 5} | {c for c in claves if len(c) == 2}
    municipios = {c for c in claves if len(c) == 5}
    faltantes = sorted(repo.municipios_de(entidades) - municipios)
    if faltantes:
        raise ConsolidacionImposible(
            f"El archivo no trae {len(faltantes)} municipios del catálogo: {', '.join(faltantes)}"
        )
    return ids, municipios


def _valor_de_fila(fila: FilaTabularLeida) -> ValorCanonico:
    """El valor con su precisión. Un conteo administrativo es completo (sin error de muestra); una
    estimación de encuesta trae su precisión publicada (E13, sesión 5) y, con un CV de 30 % o más, la marca
    `precision_baja` (criterio del INEGI). Las marcas de la variable en plata (la cifra preliminar, E13)
    viajan con el valor."""
    encuesta = bool(fila.estimadores)
    marcas = list(fila.marcas)
    cv = fila.estimadores.get("cv")
    if cv is not None and cv >= UMBRAL_CV_PRECISION_BAJA:
        marcas.append(PRECISION_BAJA)
    return armar_valor(
        {"valor": str(fila.valor), **{k: str(v) for k, v in fila.estimadores.items()}},
        marcas=marcas,
        censo_completo=not encuesta,
        muestra_insuficiente=False,
    )


def consolidar_tabular(
    version_id: int,
    *,
    repo: RepositorioValores,
    referencias: RepositorioReferencias | None = None,
    lector: LectorTabularPlata | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> int | None:
    """`referencias` guarda las cifras nacionales (clave «00» en plata) en `oro.indicador_referencia`; sin él,
    una versión que las traiga se detiene en vez de perderlas."""
    lector = lector or LectorConfigurado()
    operacion = operacion or Operacion()
    filas = lector.filas_tabulares(version_id)
    if not filas:
        return None
    corte = lector.fecha_corte(version_id)
    if corte is None:
        raise ConsolidacionImposible(
            f"La versión {version_id} no tiene fecha de corte: corrígela con `corregir_ficha` (ADR-041)"
        )
    indicadores = repo.indicadores_del_conjunto(lector.conjunto_de_version(version_id), corte)
    if not indicadores:
        return None
    por_variable = {i.variable: i for i in indicadores}
    claves = {f.cvegeo for f in filas if f.variable in por_variable and f.cvegeo != CLAVE_NACIONAL}
    ids, _ = _universo_municipal(claves, repo)
    filas_valor: list[FilaValor] = []
    filas_referencia: list[FilaReferencia] = []
    for fila in filas:
        indicador = por_variable.get(fila.variable)
        if indicador is None:
            continue
        if set(fila.dimensiones) - {"fecha", "inicio"}:
            raise ConsolidacionImposible(
                f"La variable {fila.variable} trae dimensiones {sorted(fila.dimensiones)}: "
                "el desglose no cabe en oro.indicador_valor"
            )
        if fila.texto is not None:
            raise ConsolidacionImposible(
                f"La variable {fila.variable} trae texto («{fila.texto}») en vez de número: "
                "su codificación está pendiente de decidir"
            )
        if fila.valor is None:
            continue  # sin dato publicado: no se inventa un cero; la fila no existe
        try:
            valor = _valor_de_fila(fila)
        except ValorInvalido as error:
            raise ConsolidacionImposible(f"{fila.cvegeo} {fila.variable}: {error}") from error
        inicio, fin, etiqueta = _periodo_de_fila(indicador.frecuencia, fila, corte)
        if fila.cvegeo == CLAVE_NACIONAL:
            filas_referencia.append(
                FilaReferencia(
                    indicador_id=indicador.indicador_id,
                    metodologia_id=indicador.metodologia_id,
                    periodo_inicio=inicio,
                    periodo_fin=fin,
                    periodo_etiqueta=etiqueta,
                    valor=valor,
                    version_id=version_id,
                )
            )
            continue
        filas_valor.append(
            FilaValor(
                indicador_id=indicador.indicador_id,
                territorio_id=ids[fila.cvegeo],
                metodologia_id=indicador.metodologia_id,
                periodo_inicio=inicio,
                periodo_fin=fin,
                periodo_etiqueta=etiqueta,
                valor=valor,
                version_id=version_id,
            )
        )
    if filas_referencia and referencias is None:
        raise ConsolidacionImposible(
            f"La versión {version_id} trae cifras nacionales y no hay dónde guardarlas "
            "(oro.indicador_referencia)"
        )
    with transaccion():
        total = repo.guardar_valores(filas_valor)
        if referencias is not None and filas_referencia:
            referencias.guardar_referencias(filas_referencia)
        operacion.publicar(
            EventoDominio(
                "oro.indicadores_actualizados",
                {"version_id": version_id, "valores": total},
                f"indicadores:{version_id}",
            )
        )
    return total


VARIABLE_TOTAL_DENUE = "total"  # la variable del esquema esperado del DENUE (columna `Total`)


def consolidar_denue(
    version_id: int,
    *,
    repo: RepositorioValores,
    lector: LectorTabularPlata | None = None,
    operacion: Operacion | None = None,
    transaccion: Transaccion = nullcontext,
) -> int | None:
    """El DENUE entra como conteos por municipio (R4): la API `Cuantificar` ya devolvió el
    conteo por área y actividad, y el procesador tabular lo guardó como una fila por área con
    la variable `total` y la actividad (AE) como dimensión. Con la actividad «0» la API devuelve
    todos los niveles de la jerarquía a la vez (sector, subsector, rama…): el total del municipio
    es el del nivel de sector y los demás niveles deben sumar lo mismo, o se detiene (sumar todas
    las filas triplicaría el conteo; ver `compartido/denue_niveles.py`). Se guarda un valor por
    municipio para I-015. Un municipio con `Total` "0" vale cero, no un hueco: la ausencia es el
    dato. Si la versión no cubre los 58 municipios, se detiene. Sin filas no hay nada que
    consolidar: se detiene en vez de publicar ceros."""
    lector = lector or LectorConfigurado()
    operacion = operacion or Operacion()
    if not lector.es_denue(version_id):
        return None
    corte = lector.fecha_corte(version_id)
    if corte is None:
        raise ConsolidacionImposible(
            f"La versión {version_id} no tiene fecha de corte: corrígela con `corregir_ficha` (ADR-041)"
        )
    indicador = repo.indicador_por_clave("I-015", corte)
    if indicador is None:
        return None
    filas = lector.filas_tabulares(version_id)
    if not filas:
        raise ConsolidacionImposible("El DENUE no trae ningún conteo: nada que consolidar")
    por_nivel: dict[str, dict[int, Decimal]] = {}
    vistas: set[tuple[str, str]] = set()
    for fila in filas:
        if fila.variable != VARIABLE_TOTAL_DENUE:
            raise ConsolidacionImposible(
                f"El DENUE trae la variable «{fila.variable}»: solo se consolida «{VARIABLE_TOTAL_DENUE}»"
            )
        if fila.valor is None:
            raise ConsolidacionImposible(
                f"El DENUE trae texto («{fila.texto}») en la variable «{VARIABLE_TOTAL_DENUE}» "
                f"en vez de un conteo en el municipio {fila.cvegeo}"
            )
        if len(fila.cvegeo) != 5 or not fila.cvegeo.isdigit():
            raise ConsolidacionImposible(
                f"El DENUE trae un área que no es un municipio de 5 dígitos: {fila.cvegeo}"
            )
        # La API devuelve la jerarquía completa de actividades (sector, subsector, rama…) y cada
        # establecimiento sale una vez por nivel: se junta por nivel y se cuenta una sola vez.
        actividad = fila.dimensiones.get("AE", "")
        if (fila.cvegeo, actividad) in vistas:
            raise ConsolidacionImposible(f"El DENUE repite la actividad «{actividad}» en {fila.cvegeo}")
        vistas.add((fila.cvegeo, actividad))
        try:
            nivel = nivel_de_actividad(actividad)
        except ValueError as error:
            raise ConsolidacionImposible(f"El DENUE en {fila.cvegeo}: {error}") from error
        niveles = por_nivel.setdefault(fila.cvegeo, {})
        niveles[nivel] = niveles.get(nivel, Decimal(0)) + fila.valor
    conteos: dict[str, Decimal] = {}
    for clave, niveles in por_nivel.items():
        try:
            conteos[clave] = total_del_area(clave, niveles)
        except ValueError as error:
            raise ConsolidacionImposible(f"El DENUE: {error}") from error
    universo = repo.municipios_de({"32"})
    ausentes = sorted(universo - set(conteos))
    if ausentes:
        raise ConsolidacionImposible(
            f"El DENUE no trae {len(ausentes)} municipios del catálogo: {', '.join(ausentes)}"
        )
    ids = repo.territorios(universo)
    inicio, fin, etiqueta = _periodo(indicador.frecuencia, corte)
    filas_valor = [
        FilaValor(
            indicador_id=indicador.indicador_id,
            territorio_id=ids[clave],
            metodologia_id=indicador.metodologia_id,
            periodo_inicio=inicio,
            periodo_fin=fin,
            periodo_etiqueta=etiqueta,
            valor=ValorCanonico(
                valor=conteos[clave],
                error_estandar=None,
                limite_inferior=None,
                limite_superior=None,
                cv=None,
                marcas=("censo_completo",),  # conteo completo del directorio, no una muestra
            ),
            version_id=version_id,
        )
        for clave in sorted(universo)
    ]
    with transaccion():
        total = repo.guardar_valores(filas_valor)
        operacion.publicar(
            EventoDominio(
                "oro.indicadores_actualizados",
                {"version_id": version_id, "valores": total},
                f"indicadores:{version_id}",
            )
        )
    return total
