"""Caso de uso: importar el paquete de discurso (contratos 1.1 a 1.3) a oro (IC-16, ADR-015, ADR-026).

Corre cuando llega una versión del conjunto «Contrato de discurso 1.1» (evento
`fuente.version_cargada`) y deja todo en una sola transacción:

1. Solo versiones de ese conjunto; y una versión ya importada con estas reglas no se repite (idempotente).
2. Lee el paquete por ingesta (columnas permitidas, topes). Si falta una tabla o una columna
   obligatoria, o los catálogos de actores no valen, se detiene el archivo entero y no se escribe nada.
3. Siembra los actores del paquete que falten (los que el operador ya cambió o retiró no se tocan) y
   valida las tablas con las reglas del contrato (RT-18).
4. Anonimiza el texto numerado (ADR-033, DT-53): cada fragmento pasa por el mismo anonimizador que la
   recolección antes de guardarse en plata, y el resultado avisa cuántas personas del público se
   reemplazaron y cuántos nombres quedan por revisar (sin decir cuáles). Las citas ya se validaron contra el
   texto del paquete.
5. Sincroniza oro y el texto numerado: crea lo nuevo, actualiza lo corregido dejando el valor anterior en
   `oro.discurso_cambio` y marca como no vigente, sin borrar, solo lo que el alcance del paquete permite
   retirar (4 dic 2026, `compartido.alcance_paquete`): lo que ya no viene de un documento que el paquete trae
   y lo que el manifiesto nombra en `retirar`. Un paquete con unas cuantas publicaciones no retira lo demás.
   Lo detenido conserva su versión anterior.
6. Registra la carga en plata (corrida, validaciones, cuarentena y estado de la versión) por ingesta.
7. Publica `discurso.documentos_importados`: de ahí sigue la cadena (`gira` importa los eventos y
   `hallazgos` los hallazgos), que necesita los documentos y las afirmaciones ya en oro.
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from typing import Any

from veta.compartido.alcance_paquete import AlcanceInvalido, AlcancePaquete, leer_alcance
from veta.compartido.eventos import EventoDominio
from veta.entorno.dominio.anonimizacion import ResultadoAnonimizacion
from veta.entorno.dominio.discurso import (
    ActorConocido,
    Problema,
    ResultadoDiscurso,
    actores_sin_catalogo,
    validar,
)
from veta.entorno.dominio.paquete import (
    a_contenido,
    actores_del_paquete,
    contrato_no_admitido,
    faltantes,
)
from veta.entorno.puertos.discurso import RepositorioDiscurso, TextoOrigen
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna, ResultadoCargaExterna
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, PaqueteLeido
from veta.plataforma.aplicacion.catalogo_actores import (
    ActorDelCatalogo,
    ActorNoValido,
    ActorNuevo,
    ResultadoSiembra,
)

CONJUNTO_DISCURSO = ("F-40", "Contrato de discurso 1.1")
VERSION_REGLAS = "discurso-2026.12.4"  # retiro por alcance del paquete (4 dic 2026)
REGLA_PERSONAS = "padron_o_campo_personal"
EVENTO_DOCUMENTOS_IMPORTADOS = "discurso.documentos_importados"
NOTA_POR_CLASIFICAR = (
    "Por clasificar: venía en un resultado de encuesta y no estaba en el catálogo de actores"
)

Transaccion = Callable[[], AbstractContextManager[Any]]


@dataclass(frozen=True)
class Piezas:
    """Lo que el caso de uso necesita de ingesta, plataforma y la base (las pruebas ponen falsos)."""

    es_del_conjunto: Callable[[int, tuple[str, str]], bool]
    carga_existente: Callable[[int, str], ResultadoCargaExterna | None]
    leer_paquete: Callable[[int], PaqueteLeido]
    sembrar: Callable[[list[ActorNuevo]], ResultadoSiembra]
    catalogo: Callable[[], Mapping[str, ActorDelCatalogo]]
    registrar_carga: Callable[..., ResultadoCargaExterna]
    publicar: Callable[[EventoDominio], Any]
    repo: RepositorioDiscurso
    anonimizar: Callable[[str], ResultadoAnonimizacion]  # el de la recolección, con sus reglas y diccionario


@dataclass(frozen=True)
class ResultadoImportacion:
    estado: str  # completa, parcial o detenida
    carga_id: int
    filas_leidas: int
    filas_cargadas: int
    filas_detenidas: int
    repetida: bool = False


def _incidencia(p: Problema) -> IncidenciaExterna:
    return IncidenciaExterna(
        regla=p.regla,
        detalle=p.detalle,
        accion=p.accion,
        alcance=p.alcance,
        miembro=p.miembro,
        fila=p.fila,
        columna=p.columna,
        valor_leido=p.valor,
        registro=p.registro,
    )


def _detener_archivo(
    piezas: Piezas, version_id: int, incidencias: Sequence[IncidenciaExterna], leidas: int = 0
) -> ResultadoImportacion:
    carga = piezas.registrar_carga(
        version_id, VERSION_REGLAS, filas_leidas=leidas, filas_cargadas=0, incidencias=list(incidencias)
    )
    return ResultadoImportacion(carga.estado, carga.id, carga.filas_leidas, 0, 0)


# Columna con el id de cada tabla que el manifiesto puede nombrar en `retirar`.
_ID_RETIRABLE = {
    "documentos": ("tablas/documentos.csv", "doc_id"),
    "encuestas": ("tablas/encuestas.csv", "encuesta_id"),
    "propuestas": ("tablas/propuestas.csv", "propuesta_id"),
    "trayectoria": ("tablas/trayectoria.csv", "registro_id"),
}


def _alcance(paquete: PaqueteLeido) -> AlcancePaquete:
    """Qué puede retirar el paquete: los ids que trae cada tabla y la lista `retirar` del manifiesto."""
    presentes = {
        tabla: {f.get(columna, "").strip() for f in paquete.tablas.get(miembro, [])} - {""}
        for tabla, (miembro, columna) in _ID_RETIRABLE.items()
    }
    return leer_alcance(paquete.textos.get("manifiesto.json"), presentes)


def _avisos_alcance(alcance: AlcancePaquete) -> list[IncidenciaExterna]:
    if not alcance.ignorados:
        return []
    lista = ", ".join(f"{tabla} {i}" for tabla, i in alcance.ignorados)
    return [
        IncidenciaExterna(
            "registro_duplicado",
            f"El manifiesto pide retirar lo que el mismo paquete trae; se conserva: {lista}",
            accion="avisar",
            alcance="archivo",
            miembro="manifiesto.json",
        )
    ]


def _anonimizar_textos(
    resultado: ResultadoDiscurso, anonimizar: Callable[[str], ResultadoAnonimizacion]
) -> IncidenciaExterna | None:
    """Reemplaza en sitio el texto de cada fragmento por su versión anonimizada (titular incluido).

    Las notas de la recolección de VETA ya se anonimizaron al recolectarse y el repositorio no toca su texto;
    pasar otra vez por aquí no les cambia nada que se guarde."""
    reemplazos = revisar = 0
    for doc_id, fragmentos in resultado.fragmentos.items():
        nuevos = []
        for f in fragmentos:
            r = anonimizar(f.texto)
            reemplazos += r.reemplazos
            revisar += len(r.por_revisar)
            nuevos.append(f if r.texto == f.texto else replace(f, texto=r.texto))
        resultado.fragmentos[doc_id] = nuevos
    # Contrato 1.3: la cita textual de la demanda y de la percepción (y las notas de la percepción) se guardan
    # en oro, así que pasan por el mismo anonimizador que el texto.
    citas: list[tuple[dict[str, Any], tuple[str, ...]]] = [(d, ("cita",)) for d in resultado.demanda]
    citas += [(x, ("cita", "notas")) for x in resultado.percepcion]
    for fila, campos in citas:
        for campo in campos:
            if not fila.get(campo):
                continue
            r = anonimizar(fila[campo])
            reemplazos += r.reemplazos
            revisar += len(r.por_revisar)
            fila[campo] = r.texto
    if not reemplazos and not revisar:
        return None
    return IncidenciaExterna(
        REGLA_PERSONAS,
        f"Anonimización del texto del paquete: {reemplazos} personas del público reemplazadas y {revisar} "
        "posibles nombres por revisar en la captura",
        accion="avisar",
        alcance="archivo",
        miembro="textos/",
    )


def importar_discurso(
    version_id: int,
    *,
    entidades: Sequence[str],
    piezas: Piezas,
    transaccion: Transaccion = nullcontext,
) -> ResultadoImportacion | None:
    if not piezas.es_del_conjunto(version_id, CONJUNTO_DISCURSO):
        return None
    previa = piezas.carga_existente(version_id, VERSION_REGLAS)
    if previa is not None:
        return ResultadoImportacion(
            previa.estado, previa.id, previa.filas_leidas, previa.filas_cargadas, previa.filas_detenidas, True
        )

    with transaccion():
        try:
            paquete = piezas.leer_paquete(version_id)
        except PaqueteInvalido as error:
            return _detener_archivo(
                piezas,
                version_id,
                [IncidenciaExterna("formato_no_admitido", str(error), alcance="archivo")],
            )

        motivo = contrato_no_admitido(paquete.textos)
        if motivo is not None:
            return _detener_archivo(
                piezas,
                version_id,
                [
                    IncidenciaExterna(
                        "formato_no_admitido", motivo, alcance="archivo", miembro="manifiesto.json"
                    )
                ],
            )

        faltas = faltantes(paquete.tablas)
        if faltas:
            return _detener_archivo(
                piezas,
                version_id,
                [
                    IncidenciaExterna(
                        "columna_faltante",
                        f"Falta la tabla {f.miembro}"
                        if f.columna is None
                        else f"Falta la columna «{f.columna}»",
                        alcance="archivo",
                        miembro=f.miembro,
                        columna=f.columna,
                    )
                    for f in faltas
                ],
            )

        try:
            alcance = _alcance(paquete)
        except AlcanceInvalido as error:
            return _detener_archivo(
                piezas,
                version_id,
                [
                    IncidenciaExterna(
                        "formato_no_admitido", str(error), alcance="archivo", miembro="manifiesto.json"
                    )
                ],
            )

        contenido = a_contenido(paquete.tablas, paquete.textos)
        nuevos = [
            ActorNuevo(a.clave, a.nombre, a.tipo, a.patrones, a.activo, a.notas)
            for a in actores_del_paquete(
                paquete.tablas["catalogos/actores.csv"], paquete.tablas["catalogos/opciones_encuesta.csv"]
            )
        ]
        try:
            piezas.sembrar(nuevos)
        except ActorNoValido as error:
            return _detener_archivo(
                piezas,
                version_id,
                [
                    IncidenciaExterna(
                        "valor_fuera_catalogo", str(error), alcance="archivo", miembro="catalogos/actores.csv"
                    )
                ],
            )

        catalogo = piezas.catalogo()
        por_clasificar = actores_sin_catalogo(paquete.tablas["tablas/encuestas_resultados.csv"], catalogo)
        sembrados = 0
        for clave in por_clasificar:
            try:  # una clave que no vale como clave de actor deja sus resultados en cuarentena
                piezas.sembrar([ActorNuevo(clave, clave, "opcion", notas=NOTA_POR_CLASIFICAR)])
                sembrados += 1
            except ActorNoValido:
                continue
        if sembrados:
            catalogo = piezas.catalogo()
        resultado = validar(
            contenido,
            {c: ActorConocido(a.tipo, a.activo, a.nombre) for c, a in catalogo.items()},
            entidades=tuple(entidades),
        )
        aviso_personas = _anonimizar_textos(resultado, piezas.anonimizar)
        textos = {
            doc_id: TextoOrigen(f"textos/{doc_id}.txt", paquete.huellas[f"textos/{doc_id}.txt"])
            for doc_id in contenido.textos
            if f"textos/{doc_id}.txt" in paquete.huellas
        }
        piezas.repo.guardar(resultado, version_id, {c: a.id for c, a in catalogo.items()}, textos, alcance)
        carga = piezas.registrar_carga(
            version_id,
            VERSION_REGLAS,
            filas_leidas=resultado.filas_leidas,
            filas_cargadas=resultado.filas_cargadas,
            incidencias=[_incidencia(p) for p in resultado.problemas]
            + (
                [
                    IncidenciaExterna(
                        "valor_fuera_catalogo",
                        f"{sembrados} claves de actor_o_partido no estaban en el catálogo: se sembraron como "
                        "«por clasificar» (clasifícalas en el panel)",
                        accion="avisar",
                        alcance="archivo",
                        miembro="tablas/encuestas_resultados.csv",
                    )
                ]
                if sembrados
                else []
            )
            + ([aviso_personas] if aviso_personas else [])
            + _avisos_alcance(alcance),
        )
        piezas.publicar(
            EventoDominio(
                EVENTO_DOCUMENTOS_IMPORTADOS,
                {"version_id": version_id, "carga_id": carga.id, "estado": carga.estado},
                f"discurso:{version_id}:{VERSION_REGLAS}",
            )
        )
    return ResultadoImportacion(
        carga.estado, carga.id, carga.filas_leidas, carga.filas_cargadas, carga.filas_detenidas
    )
