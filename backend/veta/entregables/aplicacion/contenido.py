"""Contenido de las vistas de impresión (E5, sesión 3; decisiones de diseño del 5 nov, guía de diseño).

Arma los datos que dibuja la vista de impresión de la SPA (`imprimir.html`) y, para el diagnóstico y el
escenario, la tabla de CSV y Excel. Lo mismo sirve para la vista previa de UI-12 (sesión 4): lo que se ve es
lo que se exporta (ADR-007). Los números viajan como texto decimal exacto; la vista los formatea.

Cada vista dice de dónde sale lo impreso: las versiones de bronce de sus datos (mientras `operacion.linaje`
llega en E6) y, para el discurso, el medio de cada documento citado. La marca «estimado» se hereda: basta un
dato estimado para que el entregable la lleve.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from veta.entorno.aplicacion import consultas_verificacion, conversacion
from veta.entregables.dominio.entregable import (
    COMPONENTES,
    LEYENDA_ESCENARIO,
    NOTA_CONVERSACION,
    NOTA_DEMANDA,
    NOTA_R10,
    TIPOS,
    TIPOS_ENCUESTA,
    TOPE_ACTORES_INFORMATIVO,
    TOPE_CITABLES,
    TOPE_CITAS_INFORMATIVO,
    TOPE_CONVERSACION,
    TOPE_DESTACADOS,
    TOPE_HALLAZGOS,
    TOPE_PRIORIDAD,
    TOPE_TEMAS_INFORMATIVO,
    TOPE_VISITAS_INFORMATIVO,
    NoEncontrado,
    Solicitud,
    Tabla,
    componente_dominante,
    elegir_exportables,
    fecha_larga,
    marca,
    ordenar_destacados,
    ordenar_hallazgos,
    primeros,
    textos_fuentes,
    validar_semana,
    validar_veda,
)
from veta.entregables.puertos.entregables import (
    Ajustes,
    ElectoralLeido,
    HallazgoLeido,
    LectorEntregables,
    MunicipioLeido,
)

SEGMENTOS = {"base": "Base", "disputa": "Disputa", "recuperable": "Recuperable", "perdida": "Perdida"}
NOMBRE_COMPONENTE = {
    "oportunidad": "Oportunidad electoral",
    "peso_electoral": "Peso electoral",
    "necesidad": "Necesidad",
    "deficit_atencion": "Déficit de atención",
    "quejas": "Quejas publicadas",
}
CITAS_RESUMEN = 1  # para que el resumen quepa en una carta; las demás, «y n más»
CITAS_HALLAZGOS = 6


@dataclass(frozen=True)
class Contenido:
    datos: dict[str, Any]
    fuentes: tuple[str, ...]
    con_encuestas: bool
    tabla: Tabla | None = None
    versiones: tuple[int, ...] = ()  # E6: las versiones de bronce de lo impreso, para su linaje


@dataclass
class _Acumulado:
    """Lo que se junta mientras se arma una vista: versiones, medios, encuestas y la marca «estimado»."""

    versiones: set[int]
    medios: set[str]
    encuestas: bool = False
    estimado: bool = False
    hoy: date | None = None

    def fuentes(self, lector: LectorEntregables) -> tuple[str, ...]:
        return textos_fuentes(lector.fuentes(sorted(self.versiones)), (f"Medio: {m}" for m in self.medios))


def _texto(valor: Decimal | None) -> str | None:
    return None if valor is None else format(valor.normalize(), "f")


def _votos(valor: Decimal) -> str:
    return str(valor.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def armar(
    campana_id: int, solicitud: Solicitud, *, hoy: date, ajustes: Ajustes, lector: LectorEntregables
) -> Contenido:
    """Los datos de la vista; lanza `NoEncontrado`, `NoExportable` (R7) o `EnVeda` (L-05)."""
    campana = lector.campana(campana_id)
    if campana is None:
        raise NoEncontrado("No hay campaña activa")
    acumulado = _Acumulado(set(), set(), hoy=hoy)
    armadores = {
        "resumen_municipal": _resumen,
        "hallazgos": _hallazgos,
        "diagnostico": _diagnostico,
        "escenarios": _escenario,
        "reporte_semanal": _reporte,
        "ficha_rival": _ficha,
        "resumen_informativo": _informativo,
    }
    titulo, cuerpo, tabla = armadores[solicitud.tipo](campana_id, solicitud, ajustes, lector, acumulado)
    validar_veda(
        con_encuestas=acumulado.encuestas,
        hoy=hoy,
        fecha_jornada=ajustes.fecha_jornada,
        dias_veda=ajustes.dias_veda,
    )
    fuentes = acumulado.fuentes(lector)
    datos = {
        "tipo": solicitud.tipo,
        "titulo": titulo,
        "formato": solicitud.formato,
        "encabezado": {
            "campana": campana,
            "fecha": hoy.isoformat(),
            "fecha_texto": fecha_larga(hoy),
            "marca": marca(campana, hoy),
            "destinatario": solicitud.destinatario,
        },
        "fuentes": list(fuentes),
        "estimado": acumulado.estimado,
        **cuerpo,
    }
    return Contenido(datos, fuentes, acumulado.encuestas, tabla, tuple(sorted(acumulado.versiones)))


def _hallazgo(
    h: HallazgoLeido, citas: int, lector: LectorEntregables, acumulado: _Acumulado
) -> dict[str, Any]:
    textos: list[str] = []
    for e in h.evidencia:
        acumulado.encuestas |= e.tipo in TIPOS_ENCUESTA
        leida = lector.cita(e)
        if leida is None:
            continue
        if leida.version_id is not None:
            acumulado.versiones.add(leida.version_id)
        if leida.medio:
            acumulado.medios.add(leida.medio)
        texto = leida.cita.texto()
        if texto not in textos:
            textos.append(texto)
    acumulado.estimado |= "estimado" in h.marcas
    mostradas, resto = primeros(textos, citas)
    return {
        "hallazgo_id": h.hallazgo_id,
        "oracion": h.oracion,
        "tipo": h.tipo_nombre,
        "confianza": h.confianza,
        "caducidad": h.caducidad.isoformat(),
        "marcas": list(h.marcas),
        "citas": mostradas,
        "citas_mas": resto,
    }


# ----------------------------------------------------------------------------------- resumen municipal


def _resumen(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    assert s.cvegeo is not None  # noqa: S101  lo exige la solicitud
    municipio = lector.municipio(s.cvegeo)
    if municipio is None:
        raise NoEncontrado(f"No existe el municipio {s.cvegeo}")
    if municipio.version_id is not None:
        acumulado.versiones.add(municipio.version_id)
    poblacion = None
    if municipio.poblacion is not None:
        p = municipio.poblacion
        acumulado.versiones.add(p.version_id)
        poblacion = {
            "indicador": p.indicador,
            "valor": _texto(p.valor),
            "unidad": p.unidad,
            "periodo": p.periodo,
        }

    destacados = ordenar_destacados(
        lector.destacados(campana_id, s.cvegeo), clave=lambda d: (d.indicador_clave, d.regla, d.necesidad)
    )
    destacados_impresos, destacados_mas = primeros(destacados, TOPE_DESTACADOS)
    for d in destacados_impresos:
        acumulado.versiones.add(d.version_id)

    citables_impresos, citables_mas = primeros(
        sorted(lector.citables(s.cvegeo), key=lambda c: c.tema), TOPE_CITABLES
    )
    for c in citables_impresos:
        acumulado.versiones.update(c.version_ids)

    hallazgos = ordenar_hallazgos(lector.hallazgos(campana_id, cvegeo=s.cvegeo))
    hallazgos_impresos, hallazgos_mas = primeros(hallazgos, TOPE_HALLAZGOS)

    electoral = lector.electoral(campana_id, s.cvegeo)
    if electoral is not None:
        acumulado.versiones.add(electoral.version_id)
        acumulado.estimado |= electoral.estimado

    cuerpo = {
        **_municipio_y_basicos(municipio, poblacion),
        "destacados": [
            {
                "indicador": d.indicador,
                "regla": d.regla,
                "explicacion": d.explicacion,
                "marcas": list(d.marcas),
            }
            for d in destacados_impresos
        ],
        "destacados_mas": destacados_mas,
        "citables": [{"tema": c.tema, "frase": c.frase} for c in citables_impresos],
        "citables_mas": citables_mas,
        "hallazgos": [_hallazgo(h, CITAS_RESUMEN, lector, acumulado) for h in hallazgos_impresos],
        "hallazgos_mas": hallazgos_mas,
        "electoral": _electoral(electoral),
    }
    return f"Resumen municipal · {municipio.nombre}", cuerpo, None


def _municipio_y_basicos(municipio: MunicipioLeido, poblacion: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "municipio": {"cvegeo": municipio.cvegeo, "nombre": municipio.nombre, "cabecera": municipio.cabecera},
        "basicos": {
            "poblacion": poblacion,
            "superficie_km2": _texto(municipio.area_km2),
            "localidades": municipio.localidades,
        },
    }


def _electoral(electoral: ElectoralLeido | None) -> dict[str, Any] | None:
    if electoral is None:
        return None
    return {
        "eleccion": electoral.eleccion,
        "ganador": electoral.ganador,
        "porcentaje_ganador": _texto(electoral.porcentaje_ganador),
        "segmento": electoral.segmento,
        "porcentaje_campana": _texto(electoral.porcentaje_campana),
        "estimado": electoral.estimado,
        "incompleto": electoral.incompleto,
    }


# ------------------------------------------------------------------------- resumen informativo (E11)
#
# RF-M2-03 (diseño del 12 nov): informa, no sugiere agenda ni qué decir. Sin mapa, sin «lo que destaca» ni
# hallazgos (se quedan en el resumen municipal). Cada cifra lleva su fuente y su fecha; la fecha de una nota
# se rotula; la demanda lleva documentos, medio propio y la nota R10; nada de nombres del público (R5).


def _fuente(lector: LectorEntregables, version_id: int | None) -> str | None:
    if version_id is None:
        return None
    textos = textos_fuentes(lector.fuentes([version_id]))
    return textos[0] if textos else None


def _informativo(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    assert s.cvegeo is not None and acumulado.hoy is not None  # noqa: S101  lo exige la solicitud
    hoy = acumulado.hoy
    municipio = lector.municipio(s.cvegeo)
    if municipio is None:
        raise NoEncontrado(f"No existe el municipio {s.cvegeo}")
    if municipio.version_id is not None:
        acumulado.versiones.add(municipio.version_id)
    poblacion = None
    if municipio.poblacion is not None:
        pb = municipio.poblacion
        acumulado.versiones.add(pb.version_id)
        poblacion = {
            "indicador": pb.indicador,
            "valor": _texto(pb.valor),
            "unidad": pb.unidad,
            "periodo": pb.periodo,
            "fuente": _fuente(lector, pb.version_id),
        }

    electoral = lector.electoral(campana_id, s.cvegeo)
    linea_electoral = _electoral(electoral)
    if electoral is not None and linea_electoral is not None:
        acumulado.versiones.add(electoral.version_id)
        acumulado.estimado |= electoral.estimado
        linea_electoral["fuente"] = _fuente(lector, electoral.version_id)

    prioridades = lector.prioridades(campana_id)
    con_indice = sorted(
        (f for f in prioridades if f.indice is not None), key=lambda f: (-(f.indice or 0), f.cvegeo)
    )
    propia = next((f for f in prioridades if f.cvegeo == s.cvegeo), None)
    lugar = next((k for k, f in enumerate(con_indice, start=1) if f.cvegeo == s.cvegeo), None)
    visitas = lector.visitas(campana_id, s.cvegeo)
    prioridad = (
        None
        if propia is None
        else {
            "lugar": lugar,
            "total": len(con_indice),
            "indice": _texto(propia.indice),
            "cobertura": propia.cobertura,
            "candidato": visitas.actor,
        }
    )

    citables = sorted(lector.citables(s.cvegeo), key=lambda c: c.tema)
    citables_impresos, citables_mas = primeros(citables, TOPE_CITABLES)
    for c in citables_impresos:
        acumulado.versiones.update(c.version_ids)
    con_cifra = {c.tema for c in citables}
    sin_cifra = sorted(x for x in lector.temas_citables(s.cvegeo[:2]) if x not in con_cifra)

    d = lector.discurso(s.cvegeo)
    actores, actores_mas = primeros(list(d.actores), TOPE_ACTORES_INFORMATIVO)
    temas, temas_mas = primeros(list(d.temas), TOPE_TEMAS_INFORMATIVO)
    citas, citas_mas = primeros(list(d.citas), TOPE_CITAS_INFORMATIVO)
    for c_ in citas:
        acumulado.medios.add(c_.medio)

    dem = lector.demanda(campana_id, s.cvegeo, hoy)
    temas_demanda, temas_demanda_mas = primeros(list(dem.temas), TOPE_TEMAS_INFORMATIVO)

    lista = list(visitas.visitas)
    recientes, recientes_mas = primeros(lista, TOPE_VISITAS_INFORMATIVO)
    for v in recientes:
        if v.medio:
            acumulado.medios.add(v.medio)
    ultima = lista[0] if lista else None

    cuerpo = {
        **_municipio_y_basicos(municipio, poblacion),
        "electoral": linea_electoral,
        "prioridad": prioridad,
        "citables": [
            {"tema": c.tema, "frase": c.frase, "fuente": c.fuente, "periodo": c.periodo}
            for c in citables_impresos
        ],
        "citables_mas": citables_mas,
        "sin_cifra": sin_cifra,
        "discurso": {
            "afirmaciones": d.afirmaciones,
            "documentos": d.documentos,
            "medio_propio": d.en_medio_propio,
            "primera": d.primera.isoformat() if d.primera else None,
            "ultima": d.ultima.isoformat() if d.ultima else None,
            "actores": [
                {"actor": a.nombre, "afirmaciones": a.afirmaciones, "medio_propio": a.en_medio_propio}
                for a in actores
            ],
            "actores_mas": actores_mas,
            "temas": [{"tema": t_, "afirmaciones": n} for t_, n in temas],
            "temas_mas": temas_mas,
            "citas": [
                {
                    "actor": c_.actor,
                    "texto": c_.texto,
                    "forma": c_.forma,
                    "tipo": c_.tipo,
                    "medio": c_.medio,
                    "medio_propio": c_.medio_propio,
                    "fecha": c_.fecha.isoformat(),
                    "localizador": c_.localizador,
                    "enlace": c_.enlace,
                }
                for c_ in citas
            ],
            "citas_mas": citas_mas,
        },
        "demanda": {
            "meses": dem.meses,
            "desde": dem.desde.isoformat() if dem.desde else None,
            "hasta": dem.hasta.isoformat(),
            "documentos": dem.documentos,
            "medio_propio": dem.en_medio_propio,
            "temas": [
                {"tema": x.tema, "documentos": x.documentos, "medio_propio": x.en_medio_propio}
                for x in temas_demanda
            ],
            "temas_mas": temas_demanda_mas,
            "nota": NOTA_DEMANDA,
        },
        "visitas": {
            "actor": visitas.actor,
            "total": len(lista),
            "con_fecha_de_nota": sum(1 for v in lista if v.fecha_es_publicacion),
            "ultima": None
            if ultima is None
            else {
                "fecha": ultima.fecha.isoformat(),
                "fecha_es_publicacion": ultima.fecha_es_publicacion,
                "dias": (hoy - ultima.fecha).days,
            },
            "recientes": [
                {
                    "fecha": v.fecha.isoformat(),
                    "fecha_es_publicacion": v.fecha_es_publicacion,
                    "tipo": v.tipo,
                    "medio": v.medio,
                    "medio_propio": v.medio_propio,
                    "temas": list(v.temas),
                }
                for v in recientes
            ],
            "recientes_mas": recientes_mas,
        },
    }
    return f"{TIPOS['resumen_informativo']} · {municipio.nombre}", cuerpo, None


# ------------------------------------------------------------------------------------------ hallazgos


def _hallazgos(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    leidos = lector.hallazgos(campana_id, ids=s.hallazgos)
    elegidos = elegir_exportables(leidos, s.hallazgos)
    grupos: dict[tuple[int, str], list[HallazgoLeido]] = {}
    for h in ordenar_hallazgos(elegidos):
        grupos.setdefault((h.tipo_orden, h.tipo_nombre), []).append(h)
    cuerpo = {
        "grupos": [
            {
                "tipo": lista[0].tipo,
                "nombre": nombre,
                "hallazgos": [_hallazgo(h, CITAS_HALLAZGOS, lector, acumulado) for h in lista],
            }
            for (_, nombre), lista in sorted(grupos.items())
        ],
        "total": len(elegidos),
    }
    return TIPOS["hallazgos"], cuerpo, None


# ---------------------------------------------------------------------------------------- diagnóstico


def _diagnostico(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    filas = lector.prioridades(campana_id)
    if not filas:
        raise NoEncontrado("La campaña todavía no tiene su cálculo de segmentos y prioridad (E4)")
    acumulado.versiones.update(lector.versiones_diagnostico(campana_id))
    acumulado.estimado |= any(f.estimado for f in filas)
    conteo = Counter(f.segmento for f in filas)
    ordenadas = sorted(filas, key=lambda f: (f.indice is None, -(f.indice or 0), f.nombre))
    componentes = {f.cvegeo: componente_dominante(f.componentes, ajustes.pesos) for f in filas}
    municipios = [
        {
            "cvegeo": f.cvegeo,
            "nombre": f.nombre,
            "segmento": f.segmento,
            "indice": _texto(f.indice),
            "componente": componentes[f.cvegeo],
            "cobertura": f.cobertura,
            "estimado": f.estimado,
            "incompleto": f.incompleto,
        }
        for f in ordenadas
    ]
    cuerpo = {
        "nota": NOTA_R10,
        "segmentos": {**{s_: conteo.get(s_, 0) for s_ in SEGMENTOS}, "sin_segmento": conteo.get(None, 0)},
        "prioritarios": [m for m in municipios if m["indice"] is not None][:TOPE_PRIORIDAD],
        "municipios": municipios,
        "pesos": {c: _texto(ajustes.pesos.get(c)) for c in COMPONENTES},
        "total": len(filas),
    }
    tabla = Tabla(
        (
            "Clave INEGI",
            "Municipio",
            "Segmento",
            "Índice de prioridad",
            "Componente dominante",
            "Cobertura",
            "Estimado",
            "Incompleto",
        ),
        tuple(
            (
                f.cvegeo,
                f.nombre,
                SEGMENTOS.get(f.segmento or "", "Sin segmento"),
                _texto(f.indice),
                NOMBRE_COMPONENTE.get(componentes[f.cvegeo] or ""),
                (f.cobertura or "").replace("_", " ") or None,
                "sí" if f.estimado else "no",
                "sí" if f.incompleto else "no",
            )
            for f in ordenadas
        ),
    )
    return TIPOS["diagnostico"], cuerpo, tabla


# ---------------------------------------------------------------------------------------- escenarios


def _escenario(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    assert s.escenario_id is not None  # noqa: S101  lo exige la solicitud
    e = lector.escenario(campana_id, s.escenario_id)
    if e is None:
        raise NoEncontrado(f"No existe el escenario {s.escenario_id} en la campaña")
    acumulado.versiones.add(e.version_id)
    resultados = lector.resultados_escenario(campana_id, e.id)
    estado = next((r for r in resultados if r.nivel == "estado"), None)
    municipios = sorted((r for r in resultados if r.nivel == "municipio"), key=lambda r: r.nombre)
    acumulado.estimado |= any(r.estimado for r in resultados)
    filas = [
        {
            "cvegeo": r.clave,
            "nombre": r.nombre,
            "gana": r.gana,
            "margen_votos": _votos(r.margen_votos),
            "estimado": r.estimado,
        }
        for r in municipios
    ]
    ganan = sum(r.gana for r in municipios)
    cuerpo = {
        "leyenda": LEYENDA_ESCENARIO,
        "escenario": {
            "nombre": e.nombre,
            "eleccion": e.eleccion,
            "partidos": [{"clave": p, "transferencia": e.transferencias.get(p, "100")} for p in e.partidos],
            "reparto": e.reparto,
            "supuestos": e.supuestos,
        },
        "marcador": {"gana": ganan, "no_gana": len(municipios) - ganan, "total": len(municipios)},
        "estado": None
        if estado is None
        else {"gana": estado.gana, "margen_votos": _votos(estado.margen_votos)},
        "municipios": filas,
    }
    tabla = Tabla(
        ("Clave INEGI", "Municipio", "Resultado", "Margen (votos)", "Estimado"),
        tuple(
            (
                r.clave,
                r.nombre,
                "Gana" if r.gana else "No gana",
                _votos(r.margen_votos),
                "sí" if r.estimado else "no",
            )
            for r in municipios
        ),
    )
    return f"{TIPOS['escenarios']} · {e.nombre}", cuerpo, tabla


# ------------------------------------------------------------------- conversación (E9, sesión 4)
#
# Reporte semanal y ficha de rival (decisiones del 11 nov): 3 elementos por sección con «y n más»; cada
# cita con su texto, forma, medio, fecha, localizador y liga al original; el medio propio aparte (R8) y la
# nota R10.
# Los datos salen de la capa de aplicación de entorno (ADR-039); de aquí solo se arma lo que se dibuja.


def _conteo(c: Any) -> dict[str, int]:
    return {
        "afirmaciones": c.afirmaciones,
        "documentos": c.documentos,
        "medio_propio": c.afirmaciones_medio_propio,
        "independientes": c.afirmaciones - c.afirmaciones_medio_propio,
    }


def _citas(detalles: Any, total: int, nombres: dict[str, str], acumulado: _Acumulado) -> dict[str, Any]:
    citas = []
    for d in list(detalles)[:TOPE_CONVERSACION]:
        if d.medio:
            acumulado.medios.add(d.medio)
        citas.append(
            {
                "clave": d.clave,
                "actor": nombres.get(d.actor, d.actor),
                "tipo": d.tipo,
                "forma": d.forma,
                "texto": d.texto,
                "medio": d.medio,
                "medio_propio": d.medio_propio,
                "fecha": d.fecha.isoformat(),
                "localizador": d.localizador,
                "enlace": d.enlace or d.url,
                "municipios": list(d.municipios),
                "verificacion": d.estado_verificacion,
            }
        )
    return {"citas": citas, "citas_mas": max(total - len(citas), 0)}


def _legible(clave: str, nombres: dict[str, str]) -> str:
    return nombres.get(clave, clave.replace("_", " "))


def _por_blanco(x: Any, nombres: dict[str, str]) -> list[dict[str, Any]]:
    if x is None:
        return []
    return [
        {"blanco": _legible(b, nombres), "afirmaciones": n}
        for b, n in sorted(x.blancos.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


def _nombre_municipio(cvegeo: str, lector: LectorEntregables) -> str:
    leido = lector.municipio(cvegeo)
    return leido.nombre if leido else cvegeo


def _reporte(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    assert s.semana is not None and acumulado.hoy is not None  # noqa: S101  lo exige la solicitud
    validar_semana(s.semana, acumulado.hoy)
    lunes, fin = s.semana, s.semana + timedelta(days=6)
    ctx = conversacion.contexto(campana_id)
    per = conversacion.Periodo(lunes, fin)
    nombres = ctx.nombres
    temas = conversacion.catalogo().temas

    candidato = None
    if ctx.candidato:
        m = conversacion.menciones(ctx, ctx.candidato, per, limite=TOPE_CONVERSACION)
        candidato = {
            "actor": nombres.get(ctx.candidato, ctx.candidato),
            "dicen_de": _conteo(m.dicen_de),
            "por_actor": [
                {"actor": _legible(a, nombres), **_conteo(c)}
                for a, c in sorted(m.dicen_de_por_actor.items(), key=lambda kv: -kv[1].afirmaciones)
            ],
            "por_tipo": {t: c.afirmaciones for t, c in sorted(m.dicen_de_por_tipo.items())},
            **_citas(m.recientes_dicen_de, m.dicen_de.afirmaciones, nombres, acumulado),
            "dice": _conteo(m.dice),
        }

    a = conversacion.alertas(ctx, hoy=acumulado.hoy, semana=lunes)
    alertas = [
        {
            "alcance": x.alcance,
            "dimension": x.dimension,
            "sujeto": temas.get(x.sujeto, x.sujeto) if x.dimension == "tema" else _legible(x.sujeto, nombres),
            "municipio": _nombre_municipio(x.cvegeo, lector) if x.cvegeo else None,
            "inicio": x.inicio.isoformat(),
            "fin": x.fin.isoformat(),
            "conteo": x.conteo,
            "previos": list(x.previos),
            "promedio": _texto(x.promedio),
            "medio_propio": x.medio_propio,
        }
        for x in a.alertas
        if x.dimension == "tema" or x.sujeto in ctx.contendientes
    ]
    alertas_impresas, alertas_mas = primeros(alertas, TOPE_CONVERSACION)

    de_la_semana = [h for h in lector.hallazgos(campana_id) if lunes <= h.fecha <= fin]
    hallazgos_impresos, hallazgos_mas = primeros(ordenar_hallazgos(de_la_semana), TOPE_CONVERSACION)

    rivales = []
    for r in ctx.rivales:
        m = conversacion.menciones(ctx, r, per, limite=TOPE_CONVERSACION)
        rivales.append(
            {
                "actor": _legible(r, nombres),
                "dice": _conteo(m.dice),
                "temas": [
                    {"tema": temas.get(t, t), "afirmaciones": c.afirmaciones}
                    for t, c in sorted(m.dice_por_tema.items(), key=lambda kv: (-kv[1].afirmaciones, kv[0]))
                ][:TOPE_CONVERSACION],
                "ataques": _por_blanco(m.ataques_y_defensas.get("ataque"), nombres),
                "defensas": _por_blanco(m.ataques_y_defensas.get("defensa"), nombres),
                **_citas(m.recientes_dice, m.dice.afirmaciones, nombres, acumulado),
            }
        )

    nuevas: list[dict[str, Any]] = []
    for actor in ctx.contendientes:
        p = conversacion.propuestas_de(ctx, actor)
        for x in p.propuestas:
            if x.primera is not None and lunes <= x.primera <= fin:
                nuevas.append(
                    {
                        "actor": _legible(actor, nombres),
                        "origen": "propuesta",
                        "texto": x.descripcion,
                        "tema": temas.get(x.tema, x.tema),
                        "concrecion": x.concrecion,
                        "fecha": x.primera.isoformat(),
                        "enlace": None,
                    }
                )
        for d in p.por_consolidar:
            if lunes <= d.fecha <= fin:
                acumulado.medios.add(d.medio)
                nuevas.append(
                    {
                        "actor": _legible(actor, nombres),
                        "origen": "por_consolidar",
                        "texto": d.texto,
                        "tema": temas.get(d.tema, d.tema),
                        "concrecion": None,
                        "fecha": d.fecha.isoformat(),
                        "enlace": d.enlace or d.url,
                    }
                )
    nuevas.sort(key=lambda x: (x["fecha"], x["actor"]), reverse=True)
    nuevas_impresas, nuevas_mas = primeros(nuevas, TOPE_CONVERSACION)

    encuestas = consultas_verificacion.encuestas_publicadas(lunes, fin)
    acumulado.encuestas |= bool(encuestas)
    for f in encuestas:
        if f.encuesta.medio:
            acumulado.medios.add(f.encuesta.medio)
    cuerpo = {
        "semana": {"inicio": lunes.isoformat(), "fin": fin.isoformat()},
        "nota": NOTA_CONVERSACION,
        "base": _conteo(a.base),
        "candidato": candidato,
        "alertas": alertas_impresas,
        "alertas_mas": alertas_mas,
        "regla_alerta": {
            "umbral": _texto(a.regla.umbral),
            "semanas_previas": a.regla.semanas_previas,
            "minimo": a.regla.minimo,
            "semanas_municipio": a.regla.semanas_municipio,
        },
        "hallazgos": [_hallazgo(h, 1, lector, acumulado) for h in hallazgos_impresos],
        "hallazgos_mas": hallazgos_mas,
        "rivales": rivales,
        "propuestas": nuevas_impresas,
        "propuestas_mas": nuevas_mas,
        "encuestas": [
            {
                "casa": f.encuesta.ficha.casa,
                "fecha_publicacion": f.encuesta.ficha.fecha_publicacion.isoformat()
                if f.encuesta.ficha.fecha_publicacion
                else None,
                "muestra": f.encuesta.ficha.muestra,
                "margen": _texto(f.encuesta.ficha.margen_error),
                "registrada_ante": f.encuesta.ficha.registrada_ante,
                "medio": f.encuesta.medio,
                "medio_propio": f.encuesta.ficha.medio_propio,
                "avisos": list(f.avisos),
            }
            for f in encuestas
        ],
    }
    titulo = f"{TIPOS['reporte_semanal']} · del {fecha_larga(lunes)} al {fecha_larga(fin)}"
    return titulo, cuerpo, None


def _celda(c: Any) -> dict[str, Any] | None:
    if c is None:
        return None
    return {
        "afirmaciones": c.afirmaciones,
        "medio_propio": c.afirmaciones_medio_propio,
        "propuestas": c.propuestas,
        "por_consolidar": len(c.por_consolidar),
        "concrecion": c.concrecion,
    }


def _ficha(
    campana_id: int, s: Solicitud, ajustes: Ajustes, lector: LectorEntregables, acumulado: _Acumulado
) -> tuple[str, dict[str, Any], Tabla | None]:
    assert s.actor is not None and acumulado.hoy is not None  # noqa: S101  lo exige la solicitud
    ctx = conversacion.contexto(campana_id)
    if s.actor not in ctx.nombres:
        raise NoEncontrado(f"«{s.actor}» no está en el catálogo de actores")
    nombres = ctx.nombres
    temas = conversacion.catalogo().temas
    per = conversacion.periodo(None, None, hoy=acumulado.hoy, dias=ctx.parametros.ventana_discurso_dias)
    r = conversacion.rival(ctx, s.actor, per, limite=TOPE_CONVERSACION)

    fuerza = lector.fuerza_electoral(s.actor)
    for f in fuerza:
        acumulado.versiones.add(f.version_id)
        acumulado.estimado |= f.estimado

    m = r.menciones
    municipios = []
    for cvegeo, n in r.visitas.municipios[:TOPE_CONVERSACION]:
        municipios.append({"municipio": _nombre_municipio(cvegeo, lector), "visitas": n})

    p = conversacion.propuestas_de(ctx, s.actor)
    propuestas_impresas, propuestas_mas = primeros(list(p.propuestas), TOPE_CONVERSACION)

    t = conversacion.temas(ctx, per)
    comparados = []
    if ctx.candidato and ctx.candidato != s.actor:
        for fila in t.filas:
            suya, del_candidato = fila.celdas.get(s.actor), fila.celdas.get(ctx.candidato)
            if suya and del_candidato and suya.afirmaciones and del_candidato.afirmaciones:
                comparados.append(
                    {
                        "tema": fila.descripcion,
                        "rival": _celda(suya),
                        "candidato": _celda(del_candidato),
                        "etiquetas": list(fila.etiquetas),
                    }
                )

    hallazgos = ordenar_hallazgos(lector.hallazgos_de_actor(campana_id, s.actor))
    hallazgos_impresos, hallazgos_mas = primeros(hallazgos, TOPE_CONVERSACION)
    cuerpo = {
        "actor": nombres[s.actor],
        "candidato": nombres.get(ctx.candidato, ctx.candidato) if ctx.candidato else None,
        "periodo": {"inicio": per.desde.isoformat(), "fin": per.hasta.isoformat()},
        "nota": NOTA_CONVERSACION,
        "comparabilidad": {"comparable": r.comparabilidad.comparable, "texto": r.comparabilidad.texto},
        "fuerza": [
            {
                "eleccion": f.eleccion,
                "demarcacion": f.demarcacion,
                "postulado_por": [x.upper() for x in f.partidos],
                "porcentaje": _texto(f.porcentaje),
                "primero": f.primero,
                "estimado": f.estimado,
            }
            for f in fuerza
        ],
        "dice": _conteo(m.dice),
        "por_tipo": {k: c.afirmaciones for k, c in sorted(m.dice_por_tipo.items())},
        "ataques": _por_blanco(m.ataques_y_defensas.get("ataque"), nombres),
        "defensas": _por_blanco(m.ataques_y_defensas.get("defensa"), nombres),
        "encuadres": [
            {
                "subtema": e.subtema,
                "afirmaciones": e.conteo.afirmaciones,
                "temas": [temas.get(x, x) for x in e.temas],
            }
            for e in r.encuadres[:TOPE_CONVERSACION]
        ],
        **_citas(m.recientes_dice, m.dice.afirmaciones, nombres, acumulado),
        "giras": {
            "total": r.visitas.total,
            "municipios": municipios,
            "municipios_mas": max(len(r.visitas.municipios) - TOPE_CONVERSACION, 0),
            "con_fecha_de_publicacion": r.visitas.con_fecha_de_publicacion,
        },
        "anuncios": [
            {
                "moneda": g.moneda,
                "anuncios": g.anuncios,
                "con_gasto": g.con_gasto,
                "minimo": _texto(g.minimo),
                "maximo": _texto(g.maximo),
            }
            for g in r.gasto
        ],
        "propuestas": {
            "total": len(p.propuestas),
            "por_concrecion": dict(p.por_concrecion),
            "por_consolidar": len(p.por_consolidar),
            "ejemplos": [
                {"texto": x.descripcion, "tema": temas.get(x.tema, x.tema), "concrecion": x.concrecion}
                for x in propuestas_impresas
            ],
            "mas": propuestas_mas,
        },
        "temas": comparados,
        "hallazgos": [_hallazgo(h, 1, lector, acumulado) for h in hallazgos_impresos],
        "hallazgos_mas": hallazgos_mas,
    }
    return f"{TIPOS['ficha_rival']} · {nombres[s.actor]}", cuerpo, None
