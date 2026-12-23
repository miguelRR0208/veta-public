/**
 * Datos sintéticos de «Gira y cobertura» (UI-07) y de la capa «Cobertura» (E11, sesión 4). Los municipios son
 * los de `datos-electorales.ts` (la misma geometría); actores y medios son inventados.
 */
const ACTORES = [
  { clave: "actor_a", nombre: "Actor A", es_candidato: true },
  { clave: "actor_b", nombre: "Actor B", es_candidato: false },
]

const fila = (cvegeo: string, municipio: string, lugar: number | null, indice: string | null, clasificacion: string | null, extra: Record<string, unknown> = {}) => ({
  lugar, cvegeo, municipio, indice, clasificacion, visitas: 0, visitas_solo_medio_propio: 0, menciones: 0,
  menciones_por_tipo: {} as Record<string, number>, temas: {} as Record<string, number>, documentos: 0,
  ultima_visita: null as string | null, ultima_visita_es_publicacion: null as boolean | null, dias_desde_ultima: null as number | null,
  ...extra,
})

const FILAS_A = [
  fila("32010", "Fresnillo", 1, "80.5", "solo_de_palabra", {
    menciones: 3, menciones_por_tipo: { propuesta: 2, ataque: 1 }, temas: { agua: 2, seguridad: 1 }, documentos: 3,
    ultima_visita: "2026-07-01", ultima_visita_es_publicacion: true, dias_desde_ultima: 134,
  }),
  fila("32056", "Zacatecas", 2, "40.25", "atendido", {
    visitas: 2, visitas_solo_medio_propio: 1, menciones: 1, menciones_por_tipo: { vision: 1 }, temas: { agua: 1 }, documentos: 2,
    ultima_visita: "2026-11-01", ultima_visita_es_publicacion: false, dias_desde_ultima: 11,
  }),
  fila("32034", "Nochistlán de Mejía", null, null, "ignorado"),
]

export function cobertura(actor: string | null) {
  const elegido = ACTORES.find((a) => a.clave === actor) ?? ACTORES[0]!
  const rival = !elegido.es_candidato
  return {
    aviso: "Solo lo que publica la prensa: no es la agenda de nadie.",
    actor: elegido,
    actores: ACTORES,
    base: rival
      ? { periodo_inicio: "2026-08-14", periodo_fin: "2026-11-12", documentos: 25, minimo: 20, suficiente: true, aviso: null }
      : {
          periodo_inicio: "2026-08-14", periodo_fin: "2026-11-12", documentos: 3, minimo: 20, suficiente: false,
          aviso: "Base insuficiente: 3 documentos en el periodo, menos que el mínimo de 20. Con pocos datos casi todos los municipios salen como ignorados.",
        },
    prioritarios_n: 2,
    prioritarios_sin_visita: rival
      ? [
          { lugar: 1, cvegeo: "32010", municipio: "Fresnillo", indice: "80.5", clasificacion: "ignorado", visitas: 0,
            ultima_visita: null, ultima_visita_es_publicacion: null, dias_desde_ultima: null, deficit_atencion: "15" },
          { lugar: 2, cvegeo: "32056", municipio: "Zacatecas", indice: "40.25", clasificacion: "ignorado", visitas: 0,
            ultima_visita: null, ultima_visita_es_publicacion: null, dias_desde_ultima: null, deficit_atencion: "15" },
        ]
      : [
          { lugar: 1, cvegeo: "32010", municipio: "Fresnillo", indice: "80.5", clasificacion: "solo_de_palabra", visitas: 0,
            ultima_visita: "2026-07-01", ultima_visita_es_publicacion: true, dias_desde_ultima: 134, deficit_atencion: "9.75" },
        ],
    sin_indice: [{ cvegeo: "32034", municipio: "Nochistlán de Mejía" }],
    filas: rival ? FILAS_A.map((f) => fila(f.cvegeo, f.municipio, f.lugar, f.indice, "ignorado")) : FILAS_A,
  }
}

const visita = (id: string, fecha: string, cvegeo: string, municipio: string, extra: Record<string, unknown> = {}) => ({
  evento_id: id, actor_clave: "actor_a", actor_nombre: "Actor A", acompana: false, fecha, fecha_es_publicacion: false,
  tipo: "gira", cvegeo, municipio, localidad: null, con_quien: [] as string[], temas: {} as Record<string, number>, doc_id: `d-${id}`,
  documento_titulo: `Titular ${id}`, documento_url: `https://medio.example/${id}`, medio: "Medio A", medio_propio: false, ...extra,
})

export function visitasEstado(actor: string | null, desde: string | null) {
  const todas = actor === "actor_a"
    ? [
        visita("ev-3", "2026-11-01", "32056", "Zacatecas", { temas: { agua: 1 }, medio: "Medio P", medio_propio: true }),
        visita("ev-2", "2026-11-01", "32056", "Zacatecas", { tipo: "reunion", acompana: true, actor_nombre: "Actor C", con_quien: ["Actor A"] }),
        visita("ev-1", "2026-07-01", "32010", "Fresnillo", { fecha_es_publicacion: true, temas: { agua: 2, seguridad: 1 } }),
      ]
    : []
  const visitas = desde ? todas.filter((v) => v.fecha >= desde) : todas
  return {
    aviso: "Solo lo que publica la prensa: no es la agenda de nadie.",
    total: visitas.length,
    con_fecha_de_publicacion: visitas.filter((v) => v.fecha_es_publicacion).length,
    en_medio_propio: visitas.filter((v) => v.medio_propio).length,
    municipios: new Set(visitas.map((v) => v.cvegeo)).size,
    por_mes: [],
    visitas,
  }
}

export const CATALOGO_TEMAS = {
  actores: [], blancos: [], concreciones: [], confianzas: [], formas: [], formulada_por: [], municipios: [], sectores: [],
  temas: [
    { clave: "agua", nombre: "Agua y presas", grupo: null },
    { clave: "seguridad", nombre: "Seguridad pública", grupo: null },
  ],
  tipos: [], tipos_senal: [], umbral_cita: 90,
}

/** Respuestas de gira para las simulaciones; null si la ruta no es de gira. */
export function responderGira(url: URL): unknown {
  if (url.pathname === "/api/gira/cobertura") return cobertura(url.searchParams.get("actor"))
  if (url.pathname === "/api/gira/visitas") return visitasEstado(url.searchParams.get("actor"), url.searchParams.get("desde"))
  if (url.pathname === "/api/captura/opciones") return CATALOGO_TEMAS
  if (url.pathname === "/api/demanda")
    return demandaEstatal(
      Number(url.searchParams.get("meses") ?? 12),
      true,
      url.searchParams.get("quien") ?? "todos",
      url.searchParams.get("fuente") ?? "todas",
    )
  return null
}

// ------------------------------------------------------------------------------------- demanda (UI-14)

const cuenta = (clave: string, nombre: string, documentos: number, en_medio_propio = 0) => ({ clave, nombre, documentos, en_medio_propio })

const mun = (cvegeo: string, municipio: string) => ({ cvegeo, municipio })

/** Un problema (asunto) sintético; `quien` es el desglose por quién lo plantea. */
function problema(clave: string, cambios: Record<string, unknown> = {}) {
  return {
    clave,
    asunto: clave,
    tema: "otro",
    tema_nombre: "Otro",
    municipios: [mun("32056", "Zacatecas")],
    fuentes: 1,
    amplitud: 1,
    senales: 1,
    quien: { medio: 1 },
    primera: "2026-06-01",
    ultima: "2026-06-01",
    meses: 1,
    persistente: false,
    sin_voz_ciudadana: false,
    nuevo: false,
    cita: null,
    ...cambios,
  }
}

const AGUA = problema("falta de agua en las colonias", {
  tema: "agua",
  tema_nombre: "Agua y presas",
  municipios: [mun("32010", "Fresnillo"), mun("32056", "Zacatecas")],
  fuentes: 3,
  amplitud: 6,
  senales: 5,
  quien: { ciudadania: 3, autoridad: 2 },
  primera: "2026-08-02",
  ultima: "2026-11-05",
  meses: 3,
  persistente: true,
  sin_voz_ciudadana: false,
  cita: { texto: "Llevamos tres semanas sin agua en la colonia", fuente: "Medio A", fecha: "2026-11-05", redes: false },
})
const GANADO = problema("robo de ganado", {
  tema: "seguridad",
  tema_nombre: "Seguridad pública",
  fuentes: 2,
  amplitud: 2,
  senales: 2,
  quien: { organizacion: 2 },
  primera: "2026-11-01",
  ultima: "2026-11-10",
  nuevo: true,
})
const BACHES = problema("baches en la carretera", {
  tema: "infraestructura",
  tema_nombre: "Infraestructura",
  municipios: [mun("32010", "Fresnillo")],
  fuentes: 2,
  amplitud: 2,
  senales: 2,
  quien: { ciudadania: 2 },
  primera: "2026-11-20",
  ultima: "2026-11-25",
  nuevo: true,
  cita: { texto: "Ya estamos hartos de los baches", fuente: "Facebook, grupo «Vecinos de Fresnillo»", fecha: "2026-11-25", redes: true },
})
/** Doce asuntos más de una sola señal, para el «Ver más» (14 en total con agua y ganado). */
const MENORES = Array.from({ length: 12 }, (_, i) => problema(`asunto menor ${String(i + 1).padStart(2, "0")}`))

/** Demanda del estado: agua (4 documentos, 1 de medio propio) y seguridad (2); el cruce solo con campaña. Por asunto:
 * agua (amplitud 6, persistente, con cita), ganado (nuevo, de organizaciones) y doce menores; en redes, baches. */
export function demandaEstatal(meses: number, conCampana: boolean, quien = "todos", fuente = "todas") {
  const vacia = meses === 3
  const quienes: Record<string, string[]> = {
    todos: [],
    gente: ["ciudadania"],
    organizaciones: ["organizacion"],
    medios_autoridades: ["medio", "autoridad"],
  }
  const deQuien = (p: ReturnType<typeof problema>) =>
    quien === "todos" || Object.keys(p.quien as Record<string, number>).some((q) => quienes[quien]?.includes(q))
  const prensa = fuente === "redes" ? [] : [AGUA, GANADO, ...MENORES]
  const redes = fuente === "prensa" ? [] : [BACHES]
  const problemas = vacia ? [] : [...prensa, ...redes].filter(deQuien).sort((a, b) => b.amplitud - a.amplitud || b.senales - a.senales)
  const senales = problemas.reduce((n, p) => n + p.senales, 0)
  return {
    nota: "Señal de quien publica (notas y transcripciones públicas), no encuesta ni medición de opinión. Cada cifra es un número de documentos; el medio propio se cuenta aparte.",
    nota_cruce: "Coincidencia en el mismo municipio entre las quejas publicadas y un indicador oficial adverso: describe un patrón agregado, no una causa.",
    meses,
    desde: meses === 0 ? null : "2025-11-12",
    hasta: "2026-11-12",
    documentos: vacia ? 0 : 5,
    en_medio_propio: vacia ? 0 : 1,
    municipios: vacia ? 0 : 2,
    minimo_documentos: 3,
    por_tema: vacia
      ? []
      : [
          { ...cuenta("seguridad", "Seguridad pública", 2), detalle: [cuenta("32056", "Zacatecas", 2)] },
          { ...cuenta("agua", "Agua y presas", 4, 1), detalle: [cuenta("32010", "Fresnillo", 3, 1), cuenta("32056", "Zacatecas", 1)] },
        ],
    por_municipio: vacia
      ? []
      : [
          { ...cuenta("32010", "Fresnillo", 3, 1), detalle: [cuenta("agua", "Agua y presas", 3, 1)] },
          { ...cuenta("32056", "Zacatecas", 3), detalle: [cuenta("seguridad", "Seguridad pública", 2), cuenta("agua", "Agua y presas", 1)] },
        ],
    cruce: conCampana
      ? [
          {
            tema: "agua", tema_nombre: "Agua y presas", indicador: "I-050", indicador_nombre: "Viviendas con agua entubada",
            sentido: "mas_es_mejor", periodo: "2025",
            filas: [
              { cvegeo: "32010", municipio: "Fresnillo", documentos: 3, en_medio_propio: 1, valor: "61.2", desfavorable: true, coincide: true },
              { cvegeo: "32056", municipio: "Zacatecas", documentos: 1, en_medio_propio: 0, valor: "95.1", desfavorable: false, coincide: false },
            ],
          },
        ]
      : null,
    quien,
    fuente,
    nota_honestidad:
      "Son señales de lo que se publica, no una encuesta. Que un municipio no tenga señales no significa que no tenga problemas.",
    senales,
    fuentes: vacia ? 0 : 7,
    senales_sin_asunto: 0,
    problemas,
    resumen_municipios: vacia
      ? []
      : [
          {
            cvegeo: "32010",
            municipio: "Fresnillo",
            senales: 5,
            fuentes: 3,
            asuntos: [{ asunto: "falta de agua en las colonias", senales: 3, fuentes: 2 }],
            oracion: "En Fresnillo lo más reportado: falta de agua en las colonias (3 señales, 2 fuentes) y baches en la carretera (2 señales, 2 fuentes).",
          },
          {
            cvegeo: "32056",
            municipio: "Zacatecas",
            senales: 4,
            fuentes: 2,
            asuntos: [{ asunto: "robo de ganado", senales: 2, fuentes: 2 }],
            oracion: "En Zacatecas lo más reportado: robo de ganado (2 señales, 2 fuentes).",
          },
        ],
    sin_cobertura: [mun("32001", "Apozol"), mun("32034", "Nochistlán de Mejía")],
    redes:
      fuente === "prensa"
        ? null
        : {
            nota: "Publicaciones públicas de grupos y páginas de Facebook, anonimizadas. Muestra lo que se comenta, no cuánta gente lo piensa.",
            senales: vacia ? 0 : 2,
            percepciones: vacia ? 0 : 3,
            publicaciones: vacia ? 0 : 3,
            grupos: vacia ? 0 : 2,
            problemas: vacia ? [] : redes.filter(deQuien),
            municipios: vacia ? [] : [{ cvegeo: "32010", municipio: "Fresnillo", publicaciones: 3, senales: 2, percepciones: 3, grupos: 2 }],
            percepcion: vacia
              ? []
              : [
                  {
                    sobre: "gobierno_estatal",
                    nombre: "Gobierno del estado",
                    tipo: "gobierno",
                    favorable: 1,
                    desfavorable: 2,
                    mixto: 0,
                    total: 3,
                    asuntos: ["hartazgo con la policía"],
                  },
                ],
          },
  }
}
