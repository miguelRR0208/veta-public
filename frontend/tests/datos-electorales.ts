/** Datos sintéticos de la pantalla electoral (UI-06) para las pruebas unitarias y de extremo a extremo. */
import { cobertura, demandaEstatal } from "./datos-gira"

const partidos = [
  { clave: "pan", nombre: "PAN" },
  { clave: "pri", nombre: "PRI" },
  { clave: "morena", nombre: "MORENA" },
]
const GUBERNATURA_2021 = {
  id: 1, cargo: "gubernatura", cargo_nombre: "Gubernatura", anio: 2021, proceso: "2020-2021", fecha_jornada: "2021-06-06",
    estimado_por_seccion: true, partidos, independientes: [] as string[], fuente: "IEEZ", version_id: 1 }
const AYUNTAMIENTO_2024 = { id: 2, cargo: "ayuntamiento", cargo_nombre: "Ayuntamiento", anio: 2024, proceso: "2023-2024", fecha_jornada: "2024-06-02",
    estimado_por_seccion: false, partidos, independientes: ["CAND_IND_1"], fuente: "IEEZ", version_id: 2 }
export const ELECCIONES = [GUBERNATURA_2021, AYUNTAMIENTO_2024]

const resumen = (porcentajes: Record<string, string>, extra: Record<string, unknown> = {}) => {
  const orden = Object.entries(porcentajes).filter(([k]) => k !== "NULOS").sort((a, b) => Number(b[1]) - Number(a[1]))
  return {
    total_votos: 1000, participacion: "0.55", casillas: 4, anuladas: 0, actas_rp: 0, marcadas: 0,
    primero: orden[0]?.[0] ?? null, segundo: orden[1]?.[0] ?? null,
    margen: orden[0] && orden[1] ? String(Number(orden[0][1]) - Number(orden[1][1])) : null, estimado: false, porcentajes, ...extra,
  }
}

const cuadro = (x: number) => [[[[x, 22.5], [x + 0.4, 22.5], [x + 0.4, 22.9], [x, 22.9], [x, 22.5]]]]
const zona = (clave: string, nombre: string, valor: string | null, clase: number | null, x: number, r: ReturnType<typeof resumen> | null) => ({
  type: "Feature", id: clave, geometry: { type: "MultiPolygon", coordinates: cuadro(x) },
  properties: { clave, nombre, valor, clase, resumen: r },
})

export function mapaElectoral(eleccion: number, partido: string, municipio: string | null) {
  const e = ELECCIONES.find((x) => x.id === eleccion) ?? AYUNTAMIENTO_2024
  const seccion = municipio !== null
  return {
    type: "FeatureCollection",
    features: seccion
      ? [
          zona("100", "Sección 100", "0.6", 1, -103.2, resumen({ morena: "0.6", pri: "0.3", NULOS: "0.1" }, { estimado: e.estimado_por_seccion })),
          zona("101", "Sección 101", "0.2", 0, -103.0, resumen({ morena: "0.2", pri: "0.7", NULOS: "0.1" }, { anuladas: 1 })),
        ]
      : [
          zona("32010", "Fresnillo", "0.5", 1, -103.2, resumen({ morena: "0.5", pri: "0.4", NULOS: "0.1" })),
          zona("32056", "Zacatecas", "0.3", 0, -102.8, resumen({ pan: "0.45", morena: "0.3", NULOS: "0.25" })),
          zona("32034", "Nochistlán de Mejía", null, null, -102.4, null),
        ],
    metadatos: {
      eleccion: e, nivel: seccion ? "seccion" : "municipio", partido: partido.split(","),
      leyenda: { metodo: "cuantiles", minimo: seccion ? "0.2" : "0.3", cortes: seccion ? ["0.2", "0.6"] : ["0.3", "0.5"] },
      estimado: seccion && e.estimado_por_seccion,
      nota: seccion && e.estimado_por_seccion ? "Estimado: la elección se votó con otra cartografía (ADR-027)." : null,
    },
  }
}

export function resultadoTerritorio(nivel: string, clave: string) {
  const nombre = nivel === "estado" ? "Zacatecas" : nivel === "municipio" ? (clave === "32010" ? "Fresnillo" : "Zacatecas") : `Sección ${clave}`
  return {
    nivel, clave, nombre,
    elecciones: [
      { eleccion: GUBERNATURA_2021, resumen: resumen({ morena: "0.48", pri: "0.38", pan: "0.1", NULOS: "0.04" }, { estimado: nivel === "seccion" }) },
      { eleccion: AYUNTAMIENTO_2024, resumen: resumen({ morena: "0.42", pri: "0.35", pan: "0.15", CAND_IND_1: "0.04", NULOS: "0.04" }, { anuladas: nivel === "estado" ? 3 : 0 }) },
    ],
  }
}

export const DISTRITOS = {
  type: "FeatureCollection",
  features: [{ type: "Feature", id: "1", geometry: { type: "MultiPolygon", coordinates: cuadro(-103) }, properties: { clave: "1", nombre: "Distrito local 1" } }],
}

export const ACTORES = [{ clave: "actor_a", nombre: "Actor A" }]

export function fuerza(partido: string | null, actor: string | null) {
  if (actor) {
    return {
      partido: null, actor, elecciones: ELECCIONES, municipios: [],
      candidaturas: [{ eleccion: AYUNTAMIENTO_2024, demarcacion_nivel: "municipio", demarcacion_clave: "32010", demarcacion_nombre: "Fresnillo",
        nombre_candidatura: "Candidatura A", columnas: ["pri"], porcentaje: "0.4", primero: false }],
    }
  }
  return {
    partido: [partido], actor: null, elecciones: ELECCIONES, candidaturas: [],
    municipios: [
      { cvegeo: "32010", nombre: "Fresnillo", valores: { "1": "0.5", "2": "0.4" }, promedio: "0.45" },
      { cvegeo: "32056", nombre: "Zacatecas", valores: { "1": "0.2", "2": null }, promedio: "0.2" },
    ],
  }
}

/** Responde una ruta de la API electoral; null si no es de esta pantalla. */
export function responderElectoral(url: URL): unknown {
  const q = url.searchParams
  if (url.pathname === "/api/electoral/elecciones") return ELECCIONES
  if (url.pathname === "/api/electoral/actores") return ACTORES
  if (url.pathname === "/api/mapa/secciones") return mapaElectoral(Number(q.get("eleccion")), q.get("partido") ?? "", q.get("municipio"))
  if (url.pathname === "/api/mapa/distritos") return DISTRITOS
  if (url.pathname === "/api/electoral/fuerza") return fuerza(q.get("partido"), q.get("actor"))
  const resultado = /^\/api\/electoral\/resultado\/([a-z]+)\/(\w+)$/.exec(url.pathname)
  if (resultado) return resultadoTerritorio(resultado[1] ?? "", resultado[2] ?? "")
  return null
}

// ---------------------------------------------------------------------------- capas de la campaña (E4)

const LEYENDA = "Describe patrones de resultados publicados: no es pronóstico ni encuesta."
const segmento = (clave: string, nombre: string, s: string, margen: string, extra: Record<string, unknown> = {}) => ({
  nivel: clave.length === 5 ? "municipio" : "seccion", clave, nombre, municipio: clave.length === 5 ? null : "32010", segmento: s,
  porcentaje_actual: "0.4", mejor_porcentaje_historico: "0.45", primer_rival: "morena", porcentaje_primer_rival: "0.425",
  margen, votos_perdidos: "1200.4", brecha_para_ganar: "800", abstencion: "5000", participacion: "0.55", lista_nominal: 10000,
  rivales: { morena: "0.425" }, estimado: false, incompleto: false, elecciones_usadas: 2, ...extra,
})
export const SEGMENTOS_MUNICIPIO = [
  segmento("32010", "Fresnillo", "disputa", "-2.5"),
  segmento("32056", "Zacatecas", "recuperable", "-12", { incompleto: true }),
]
export const SEGMENTOS_SECCION = [
  segmento("100", "Sección 100", "base", "8", { estimado: true }),
  segmento("101", "Sección 101", "perdida", "-30"),
]

const prioridad = (cvegeo: string, nombre: string, indice: string | null, extra: Record<string, unknown> = {}) => ({
  cvegeo, nombre, indice, faltantes: [] as string[], segmento: "disputa", oportunidad: "1", peso_electoral: "0.5", necesidad: "0.6",
  necesidad_marcada: false, deficit_atencion: "1", clasificacion_cobertura: "ignorado", afinidad_tematica: "0.5", debilidad: false,
  temas_afinidad: ["Agua", "Seguridad"], temas_cubiertos: ["Agua"], estimado: false, incompleto: false, ...extra,
})
export const PRIORIDAD = {
  parametros_id: 1,
  pesos: { oportunidad: "40", peso_electoral: "25", necesidad: "20", deficit_atencion: "15" },
  leyenda: LEYENDA,
  cobertura: { documentos: 3, minimo: 20, suficiente: false, periodo_inicio: "2026-08-07", periodo_fin: "2026-11-04", aviso: null },
  filas: [
    prioridad("32010", "Fresnillo", "80.5"),
    prioridad("32056", "Zacatecas", "40.25", { incompleto: true }),
    prioridad("32034", "Nochistlán de Mejía", null, { faltantes: ["peso_electoral"] }),
  ],
}

export const ESCENARIO = {
  id: 5, nombre: "PRI + PAN", eleccion_id: 2, partidos: ["pri", "pan"], transferencias: { pri: "100", pan: "80" },
  reparto: "proporcional", supuestos: "Supuesto de prueba", rivales_usados: ["morena"], parametros_id: 1,
}
const filaEscenario = (clave: string, nombre: string, gana: boolean, estimado = false) => ({
  nivel: clave.length === 5 ? "municipio" : "seccion", clave, nombre, votos_combinacion: gana ? "600" : "300",
  primer_rival: "morena", votos_primer_rival: "450", gana, margen_votos: gana ? "150" : "-150", estimado,
})
export function resultadoEscenario(id: number, nivel: string) {
  const filas = nivel === "seccion"
    ? [filaEscenario("100", "Sección 100", true, true), filaEscenario("101", "Sección 101", false)]
    : [filaEscenario("32010", "Fresnillo", true), filaEscenario("32056", "Zacatecas", false)]
  const gana = filas.filter((f) => f.gana).length
  return {
    escenario: { ...ESCENARIO, id }, leyenda: "Escenario: no es pronóstico ni encuesta.", nivel,
    marcador: { gana, no_gana: filas.length - gana }, filas,
  }
}

/** Responde una ruta de las capas de la campaña; null si no es de ellas. */
export function responderCampana(url: URL, escenarios: unknown[] = [ESCENARIO]): unknown {
  const q = url.searchParams
  if (url.pathname === "/api/electoral/segmentos") {
    const seccion = q.get("nivel") === "seccion"
    return {
      parametros_id: 1, nivel: seccion ? "seccion" : "municipio", leyenda: LEYENDA,
      base_votos: "Votos perdidos, brecha para ganar y abstención están calculados sobre la lista nominal.",
      supuestos: ["La alianza de hoy se aplica a las elecciones pasadas."],
      filas: seccion ? SEGMENTOS_SECCION : SEGMENTOS_MUNICIPIO,
    }
  }
  if (url.pathname === "/api/prioridad") return PRIORIDAD
  if (url.pathname === "/api/gira/cobertura") return cobertura(url.searchParams.get("actor"))
  // «Lo que se pide» es pública; aquí se simula con cruce, como la responde la API con campaña activa.
  if (url.pathname === "/api/demanda") return demandaEstatal(Number(url.searchParams.get("meses") ?? 12), true)
  if (url.pathname === "/api/escenarios") return escenarios
  const r = /^\/api\/escenarios\/(\d+)\/resultado$/.exec(url.pathname)
  if (r) return resultadoEscenario(Number(r[1]), q.get("nivel") ?? "municipio")
  return null
}
