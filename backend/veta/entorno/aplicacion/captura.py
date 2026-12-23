"""Casos de uso de la captura por fragmento (E10, sesión 2; HU-03, RF-G-05, RF-G-09, RF-M2-04).

- **Armar lotes sin repetir lo leído.** Los textos de VETA (con original en bronce) que todavía no están en
  un lote se seleccionan con las reglas del prototipo, una sola vez con todos los actores contendientes, y se
  empaquetan por tipo (prensa, video, trayectoria, archivo). Al entrar a un lote cada documento sube a
  `oro.documento` y su texto queda congelado: los localizadores `§n` de lo que se capture ya no se mueven.
- **Capturar.** La captura es humana (R7): el operador elige de listas cerradas y el sistema valida la cita,
  propone los valores fuera de catálogo y registra el avance. Guardar una afirmación publica
  `discurso.afirmacion_aprobada` (refresca la lectura); terminar el lote publica
  `discurso.lote_terminado`, que
  corre las reglas de hallazgos del discurso en las campañas de quien capturó.
- **Anonimización (ADR-033).** Un documento con nombres marcados por el detector no se captura hasta que el
  operador resuelve cada marca.

El llamador abre la transacción (el adaptador de la API): lo guardado y su evento quedan juntos.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from veta.compartido.eventos import EventoDominio
from veta.entorno.dominio import lotes as reglas_lotes
from veta.entorno.dominio.captura import (
    CapturaInvalida,
    CatalogosCaptura,
    EntradaAfirmacion,
    EntradaPercepcion,
    EntradaSenal,
    Marca,
    evaluar_afirmacion,
    evaluar_percepcion,
    evaluar_senal,
    resolver_marca,
    siguiente_afirmacion_id,
)
from veta.entorno.dominio.parametros import ParametrosRecoleccion
from veta.entorno.puertos.captura import (
    AfirmacionCapturada,
    DocumentoEnLote,
    LoteDetalle,
    LoteResumen,
    OpcionesCaptura,
    RepositorioCaptura,
)
from veta.plataforma.aplicacion import catalogo_actores, operacion
from veta.territorial.aplicacion import municipios as catalogo_municipios

__all__ = [
    "EVENTO_AFIRMACION_APROBADA",
    "EVENTO_DEMANDA_REGISTRADA",
    "EVENTO_LOTE_TERMINADO",
    "CapturaInvalida",
    "EstadoNoPermitido",
    "NoEncontrado",
    "OpcionesFormulario",
    "armar_lotes",
    "guardar_afirmacion",
    "guardar_percepcion",
    "guardar_senal",
    "leer_lote",
    "listar_lotes",
    "marcar_documento",
    "opciones_formulario",
    "quitar_afirmacion",
    "quitar_percepcion",
    "quitar_senal",
    "resolver_anonimizacion",
    "terminar_lote",
]

EVENTO_AFIRMACION_APROBADA = "discurso.afirmacion_aprobada"
EVENTO_DEMANDA_REGISTRADA = "discurso.demanda_registrada"
EVENTO_LOTE_TERMINADO = "discurso.lote_terminado"

CONTENDIENTE = "contendiente"
ESTADO_DOC_PENDIENTE, ESTADO_DOC_CAPTURADO, ESTADO_DOC_SIN = "pendiente", "capturado", "sin_afirmaciones"
LOTE_PENDIENTE, LOTE_EN_CAPTURA, LOTE_CAPTURADO = "pendiente", "en_captura", "capturado"
ABIERTOS = (LOTE_PENDIENTE, LOTE_EN_CAPTURA)
CVE_ENT = "32"  # alcance del nodo (CLAUDE.md: Zacatecas); las claves llevan entidad para crecer


class NoEncontrado(LookupError):
    pass


class EstadoNoPermitido(ValueError):
    pass


@dataclass(frozen=True)
class OpcionesFormulario:
    opciones: OpcionesCaptura
    actores: tuple[tuple[str, str, str], ...]  # (clave, nombre, tipo), activos
    municipios: tuple[tuple[str, str], ...]  # (cvegeo, nombre)
    umbral_cita: Decimal


def _municipios() -> dict[str, str]:
    return catalogo_municipios.nombres_de_municipios(CVE_ENT)


def opciones_formulario(repo: RepositorioCaptura, parametros: ParametrosRecoleccion) -> OpcionesFormulario:
    actores = sorted(
        (a for a in catalogo_actores.catalogo().values() if a.activo), key=lambda a: (a.tipo, a.nombre)
    )
    return OpcionesFormulario(
        opciones=repo.opciones(),
        actores=tuple((a.clave, a.nombre, a.tipo) for a in actores),
        municipios=tuple(_municipios().items()),
        umbral_cita=Decimal(str(parametros.umbral_cita)),
    )


def _catalogos(opciones: OpcionesCaptura) -> CatalogosCaptura:
    def claves(xs: Sequence[object]) -> frozenset[str]:
        return frozenset(getattr(x, "clave") for x in xs)  # noqa: B009

    return CatalogosCaptura(
        actores=frozenset(a.clave for a in catalogo_actores.catalogo().values() if a.activo),
        temas=claves(opciones.temas),
        blancos=claves(opciones.blancos),
        formas=claves(opciones.formas),
        tipos=claves(opciones.tipos),
        concreciones=claves(opciones.concreciones),
        confianzas=claves(opciones.confianzas),
        municipios=frozenset(_municipios()),
        tipos_senal=claves(opciones.tipos_senal),
        formulada_por=claves(opciones.formulada_por),
        sectores=claves(opciones.sectores),
    )


# ---------------------------------------------------------------------------------------------- lotes


def armar_lotes(
    repo: RepositorioCaptura, parametros: ParametrosRecoleccion, *, hoy: date, usuario_id: int | None = None
) -> tuple[list[str], list[str]]:
    """(lotes creados, avisos). Idempotente: lo que ya está en un lote no vuelve a entrar."""
    contendientes = [
        a.clave for a in catalogo_actores.catalogo().values() if a.activo and a.tipo == CONTENDIENTE
    ]
    candidatos = repo.candidatos()
    leidos, en_lote = repo.ya_leidos_con_texto(), repo.ya_en_lote()
    existentes = repo.ids_de_lotes()
    creados: list[str] = []
    avisos: list[str] = []
    por_tipo: dict[str, list[tuple[int, reglas_lotes.DocumentoParaLote]]] = {}
    for c in candidatos:
        por_tipo.setdefault(c.tipo_lote, []).append((c.documento_texto_id, c.documento))
    for tipo in sorted(por_tipo):
        filas = por_tipo[tipo]
        id_de = {d.doc_id: pk for pk, d in filas}
        docs = [d for _, d in filas]
        if reglas_lotes.usa_relevancia(tipo):
            con_texto, titulares = reglas_lotes.seleccionar(
                docs,
                actores=contendientes,
                niveles=parametros.niveles_lote,
                ya_leidos_con_texto=leidos,
                ya_en_lote=en_lote,
            )
        else:
            con_texto = [d for d in docs if d.doc_id not in leidos and d.representante and d.tiene_texto]
            titulares = []
        if not con_texto:
            continue
        paquetes = reglas_lotes.empaquetar(
            [(d.doc_id, d.palabras) for d in con_texto],
            [d.doc_id for d in titulares],
            parametros.palabras_lote,
        )
        for paquete in paquetes:
            lote_id = reglas_lotes.siguiente_lote_id(tipo, hoy.year, existentes)
            creado, nuevos = repo.crear_lote(
                lote_id,
                tipo,
                [(id_de[doc], palabras) for doc, palabras in paquete.documentos],
                [id_de[doc] for doc in paquete.titulares],
                usuario_id,
            )
            avisos += nuevos
            if creado:
                existentes.append(lote_id)
                creados.append(lote_id)
    if creados:
        _bitacora(
            "lotes_armados", objeto_tipo="lote_captura", usuario_id=usuario_id, detalle={"lotes": creados}
        )
    return creados, avisos


def listar_lotes(repo: RepositorioCaptura) -> list[LoteResumen]:
    return repo.lotes()


def leer_lote(repo: RepositorioCaptura, lote_id: str) -> LoteDetalle:
    detalle = repo.lote(lote_id)
    if detalle is None:
        raise NoEncontrado(f"No existe el lote «{lote_id}»")
    return detalle


def _abierto(repo: RepositorioCaptura, lote_id: str, doc_id: str) -> DocumentoEnLote:
    estado = repo.estado_de_lote(lote_id)
    if estado is None:
        raise NoEncontrado(f"No existe el lote «{lote_id}»")
    if estado not in ABIERTOS:
        raise EstadoNoPermitido(f"El lote «{lote_id}» ya se terminó: no admite cambios")
    documento = repo.documento(lote_id, doc_id)
    if documento is None:
        raise NoEncontrado(f"El documento «{doc_id}» no está en el lote «{lote_id}»")
    return documento


def _sin_marcas(documento: DocumentoEnLote) -> None:
    if documento.marcas:
        n = len(documento.marcas)
        raise EstadoNoPermitido(
            "Resuelve primero "
            + ("el nombre marcado" if n == 1 else f"los {n} nombres marcados")
            + " por el detector"
        )


def _fragmentos(documento: DocumentoEnLote) -> Mapping[str, str]:
    return {f.localizador: f.texto for f in documento.fragmentos}


# Paso de la captura → acción de la bitácora (catálogo cerrado); el paso queda en el detalle.
_ACCIONES = {
    "lotes_armados": "alta",
    "afirmacion_capturada": "alta",
    "afirmacion_quitada": "baja",
    "senal_capturada": "alta",
    "senal_quitada": "baja",
    "percepcion_capturada": "alta",
    "percepcion_quitada": "baja",
    "documento_marcado": "cambio",
    "anonimizacion_resuelta": "cambio",
    "lote_terminado": "cambio",
}


def _bitacora(
    paso: str,
    *,
    objeto_tipo: str,
    objeto_id: int | None = None,
    usuario_id: int | None,
    detalle: dict[str, object] | None = None,
) -> None:
    operacion.registrar_en_bitacora(
        _ACCIONES[paso],
        objeto_tipo=objeto_tipo,
        objeto_id=objeto_id,
        usuario_id=usuario_id,
        detalle={"paso": paso, **(detalle or {})},
    )


def _publicar(nombre: str, carga: dict[str, object], clave: str) -> None:
    operacion.publicar(EventoDominio(nombre, carga, f"{nombre}:{clave}"))


# ---------------------------------------------------------------------------------------------- captura


def guardar_afirmacion(
    repo: RepositorioCaptura,
    parametros: ParametrosRecoleccion,
    lote_id: str,
    doc_id: str,
    entrada: EntradaAfirmacion,
    *,
    usuario_id: int | None,
) -> AfirmacionCapturada:
    documento = _abierto(repo, lote_id, doc_id)
    _sin_marcas(documento)
    evaluada = evaluar_afirmacion(
        entrada,
        _fragmentos(documento),
        documento.tipo,
        _catalogos(repo.opciones()),
        Decimal(str(parametros.umbral_cita)),
    )
    afirmacion_id = siguiente_afirmacion_id(lote_id, repo.ids_de_afirmaciones(lote_id))
    repo.guardar_afirmacion(lote_id, doc_id, afirmacion_id, entrada, evaluada, usuario_id)
    _publicar(
        EVENTO_AFIRMACION_APROBADA,
        {"afirmacion_id": afirmacion_id, "lote_id": lote_id, "usuario_id": usuario_id},
        afirmacion_id,
    )
    _bitacora(
        "afirmacion_capturada",
        objeto_tipo="afirmacion",
        usuario_id=usuario_id,
        detalle={"afirmacion_id": afirmacion_id, "por_clasificar": evaluada.por_clasificar},
    )
    return AfirmacionCapturada(
        afirmacion_id=afirmacion_id,
        actor=entrada.actor,
        localizador=entrada.localizador,
        forma=entrada.forma,
        texto=entrada.texto.strip(),
        tema=evaluada.tema,
        tipo=entrada.tipo,
        concrecion=entrada.concrecion,
        estado_verificacion=evaluada.estado_verificacion,
        coincidencia=evaluada.coincidencia,
        municipios=evaluada.municipios,
        blancos=evaluada.blancos,
        mencionados=evaluada.mencionados,
        propuestos=evaluada.propuestos,
        cifras=len(entrada.cifras),
        sectores=evaluada.sectores,
    )


def avisos_de(afirmacion: AfirmacionCapturada, umbral: Decimal) -> list[str]:
    """Lo que la pantalla debe decir de una afirmación ya guardada (mismos textos que al validar)."""
    avisos = []
    if afirmacion.coincidencia is not None and afirmacion.coincidencia < umbral:
        avisos.append(
            f"La cita coincide {afirmacion.coincidencia * 100:.0f} % con el fragmento "
            f"{afirmacion.localizador}: "
            "se guarda por verificar."
        )
    if afirmacion.propuestos:
        avisos.append("Hay valores fuera de catálogo: la afirmación queda por clasificar.")
    return avisos


def _ubicada(
    buscar: Callable[[], tuple[str, str, bool] | None], repo: RepositorioCaptura, que: str
) -> tuple[str, str]:
    ubicada = buscar()
    if ubicada is None or not ubicada[2]:
        raise NoEncontrado(f"No existe {que} o ya se quitó")
    lote_id, doc_id, _ = ubicada
    _abierto(repo, lote_id, doc_id)
    return lote_id, doc_id


def _al_quitar(repo: RepositorioCaptura, lote_id: str, doc_id: str) -> None:
    if repo.vigentes_en_documento(lote_id, doc_id) == 0:
        repo.marcar_documento(lote_id, doc_id, ESTADO_DOC_PENDIENTE)


def quitar_afirmacion(repo: RepositorioCaptura, afirmacion_id: str, *, usuario_id: int | None) -> None:
    """Quita (deja no vigente) una afirmación de un lote abierto; su id no se reutiliza."""
    lote_id, doc_id = _ubicada(
        lambda: repo.afirmacion_de_lote(afirmacion_id), repo, f"la afirmación «{afirmacion_id}»"
    )
    repo.retirar_afirmacion(afirmacion_id)
    _al_quitar(repo, lote_id, doc_id)
    _publicar(
        EVENTO_AFIRMACION_APROBADA,
        {"afirmacion_id": afirmacion_id, "lote_id": lote_id, "usuario_id": usuario_id, "retirada": True},
        f"{afirmacion_id}:retirada",
    )
    _bitacora(
        "afirmacion_quitada",
        objeto_tipo="afirmacion",
        usuario_id=usuario_id,
        detalle={"afirmacion_id": afirmacion_id},
    )


def guardar_senal(
    repo: RepositorioCaptura, lote_id: str, doc_id: str, entrada: EntradaSenal, *, usuario_id: int | None
) -> list[int]:
    """Una fila por municipio (la agregación cuenta documentos distintos: nada se infla)."""
    documento = _abierto(repo, lote_id, doc_id)
    _sin_marcas(documento)
    municipios = evaluar_senal(entrada, _fragmentos(documento), _catalogos(repo.opciones()))
    ids = repo.guardar_senales(lote_id, doc_id, entrada, municipios, usuario_id)
    _publicar(EVENTO_DEMANDA_REGISTRADA, {"senales": ids, "lote_id": lote_id}, f"{lote_id}:{ids[0]}")
    _bitacora(
        "senal_capturada", objeto_tipo="demanda_ciudadana", usuario_id=usuario_id, detalle={"senales": ids}
    )
    return ids


def quitar_senal(repo: RepositorioCaptura, senal_id: int, *, usuario_id: int | None) -> None:
    lote_id, doc_id = _ubicada(lambda: repo.senal_de_lote(senal_id), repo, f"la señal {senal_id}")
    repo.retirar_senal(senal_id)
    _al_quitar(repo, lote_id, doc_id)
    _publicar(EVENTO_DEMANDA_REGISTRADA, {"senales": [senal_id], "retirada": True}, f"{senal_id}:retirada")
    _bitacora("senal_quitada", objeto_tipo="demanda_ciudadana", objeto_id=senal_id, usuario_id=usuario_id)


def guardar_percepcion(
    repo: RepositorioCaptura,
    parametros: ParametrosRecoleccion,
    lote_id: str,
    doc_id: str,
    entrada: EntradaPercepcion,
    *,
    usuario_id: int | None,
) -> tuple[int, tuple[str, ...]]:
    """(id de la percepción, avisos). Una cita que no coincide entra «por verificar», sin detener nada."""
    documento = _abierto(repo, lote_id, doc_id)
    _sin_marcas(documento)
    evaluada = evaluar_percepcion(
        entrada,
        _fragmentos(documento),
        _catalogos(repo.opciones()),
        Decimal(str(parametros.umbral_cita)),
    )
    percepcion_id = repo.guardar_percepcion(lote_id, doc_id, entrada, evaluada, usuario_id)
    # Mismo evento que la demanda: solo pide refrescar la lectura.
    _publicar(
        EVENTO_DEMANDA_REGISTRADA,
        {"percepciones": [percepcion_id], "lote_id": lote_id},
        f"percepcion:{percepcion_id}",
    )
    _bitacora(
        "percepcion_capturada",
        objeto_tipo="percepcion",
        objeto_id=percepcion_id,
        usuario_id=usuario_id,
        detalle={"lote_id": lote_id, "doc_id": doc_id},
    )
    return percepcion_id, evaluada.avisos


def quitar_percepcion(repo: RepositorioCaptura, percepcion_id: int, *, usuario_id: int | None) -> None:
    lote_id, doc_id = _ubicada(
        lambda: repo.percepcion_de_lote(percepcion_id), repo, f"la percepción {percepcion_id}"
    )
    repo.retirar_percepcion(percepcion_id)
    _al_quitar(repo, lote_id, doc_id)
    _publicar(
        EVENTO_DEMANDA_REGISTRADA,
        {"percepciones": [percepcion_id], "retirada": True},
        f"percepcion:{percepcion_id}:retirada",
    )
    _bitacora("percepcion_quitada", objeto_tipo="percepcion", objeto_id=percepcion_id, usuario_id=usuario_id)


def marcar_documento(
    repo: RepositorioCaptura, lote_id: str, doc_id: str, estado: str, *, usuario_id: int | None
) -> None:
    """`sin_afirmaciones` (leído, nada que capturar) o `pendiente` (volver a abrirlo). `capturado` lo pone
    guardar una afirmación, una señal o una percepción."""
    documento = _abierto(repo, lote_id, doc_id)
    if estado == ESTADO_DOC_SIN:
        _sin_marcas(documento)
        if repo.vigentes_en_documento(lote_id, doc_id):
            raise EstadoNoPermitido("El documento tiene afirmaciones, señales o percepciones: quítalas antes")
    elif estado != ESTADO_DOC_PENDIENTE:
        raise CapturaInvalida([f"estado: «{estado}» no se marca a mano"])
    elif repo.vigentes_en_documento(lote_id, doc_id):
        estado = ESTADO_DOC_CAPTURADO
    repo.marcar_documento(lote_id, doc_id, estado)
    if repo.estado_de_lote(lote_id) == LOTE_PENDIENTE:
        repo.cambiar_estado_lote(lote_id, LOTE_EN_CAPTURA)
    _bitacora(
        "documento_marcado",
        objeto_tipo="lote_documento",
        usuario_id=usuario_id,
        detalle={"lote_id": lote_id, "doc_id": doc_id, "estado": estado},
    )


def resolver_anonimizacion(
    repo: RepositorioCaptura,
    lote_id: str,
    doc_id: str,
    marca: Marca,
    decision: str,
    *,
    usuario_id: int | None,
) -> None:
    documento = _abierto(repo, lote_id, doc_id)
    fragmento = next((f for f in documento.fragmentos if f.localizador == marca.localizador), None)
    if fragmento is None:
        raise CapturaInvalida([f"localizador: «{marca.localizador}» no es un fragmento de este documento"])
    texto, restantes = resolver_marca(fragmento.texto, list(documento.marcas), marca, decision)
    repo.guardar_fragmento(
        lote_id, doc_id, marca.localizador, texto, restantes, 1 if decision == "persona" else 0
    )
    # Solo la decisión, nunca el nombre (R5, R9).
    _bitacora(
        "anonimizacion_resuelta",
        objeto_tipo="documento_texto",
        usuario_id=usuario_id,
        detalle={"doc_id": doc_id, "localizador": marca.localizador, "decision": decision},
    )


def terminar_lote(repo: RepositorioCaptura, lote_id: str, *, usuario_id: int | None) -> None:
    detalle = leer_lote(repo, lote_id)
    if detalle.resumen.estado not in ABIERTOS:
        raise EstadoNoPermitido(f"El lote «{lote_id}» ya se terminó")
    faltan = [d.doc_id for d in detalle.documentos if d.estado == ESTADO_DOC_PENDIENTE and not d.solo_titular]
    if faltan:
        raise EstadoNoPermitido(
            f"Faltan {len(faltan)} documentos por capturar o marcar como leídos sin afirmaciones"
        )
    repo.cambiar_estado_lote(lote_id, LOTE_CAPTURADO)
    _publicar(EVENTO_LOTE_TERMINADO, {"lote_id": lote_id, "usuario_id": usuario_id}, lote_id)
    _bitacora(
        "lote_terminado", objeto_tipo="lote_captura", usuario_id=usuario_id, detalle={"lote_id": lote_id}
    )
