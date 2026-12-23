/**
 * Datos sintéticos de la conversación (E9, sesión 5) para vitest y Playwright: actores, medios y textos ficticios.
 * Ningún actor, medio ni cifra sale de la campaña real.
 */

export const AVISO = "Señales de quien publica (actores y medios), no medición de opinión ni encuesta."
export const PERIODO = { desde: "2026-08-13", hasta: "2026-11-11" }

export const conteo = (afirmaciones: number, documentos: number, medioPropio = 0) => ({
  afirmaciones,
  documentos,
  afirmaciones_medio_propio: medioPropio,
  documentos_medio_propio: medioPropio > 0 ? 1 : 0,
  independientes: documentos - (medioPropio > 0 ? 1 : 0),
  claves: [] as string[],
})

const base = (actor: string, documentos: number, afirmaciones: number, fuentes: [string, number][]) => ({
  actor,
  documentos,
  afirmaciones,
  documentos_medio_propio: 0,
  primera: "2026-09-01",
  ultima: "2026-10-30",
  fuentes,
})

export const cita = (clave: string, actor: string, extra: Record<string, unknown> = {}) => ({
  clave,
  actor,
  tipo: "ataque",
  tema: "agua",
  forma: "cita_directa",
  texto: `Texto sintético ${clave}`,
  localizador: "§2",
  estado_verificacion: "por_verificar_fuente",
  documento: "d-1",
  titulo: "Nota sintética",
  medio: "Medio 1",
  medio_propio: false,
  url: "https://ejemplo.mx/nota-1",
  fecha: "2026-10-20",
  enlace: "https://ejemplo.mx/nota-1#:~:text=Texto",
  municipios: ["Municipio Uno"],
  ...extra,
})

export const CATALOGO = {
  actores: [
    { clave: "actor_a", nombre: "Actor A", grupo: "contendiente" },
    { clave: "actor_b", nombre: "Actor B", grupo: "contendiente" },
  ],
  blancos: [{ clave: "partido_x", nombre: "Partido X", grupo: "partido" }],
  concreciones: [],
  confianzas: [],
  formas: [],
  formulada_por: [],
  sectores: [],
  temas: [
    { clave: "agua", nombre: "Agua", grupo: "" },
    { clave: "seguridad", nombre: "Seguridad", grupo: "" },
    { clave: "campo", nombre: "Campo", grupo: "" },
  ],
  tipos: [
    { clave: "ataque", nombre: "Ataque", grupo: "" },
    { clave: "vision", nombre: "Visión", grupo: "" },
    { clave: "propuesta", nombre: "Propuesta", grupo: "" },
  ],
  tipos_senal: [],
  municipios: [
    { cvegeo: "32010", nombre: "Municipio Uno" },
    { cvegeo: "32056", nombre: "Municipio Dos" },
  ],
  umbral_cita: 0.9,
}

export const OPCIONES_ENCUESTA = {
  casas: [],
  escenarios: [],
  metricas: [],
  metodos: [],
  registros: [],
  coincidencias: [],
  actores: [
    { clave: "actor_a", nombre: "Actor A", grupo: "contendiente" },
    { clave: "actor_b", nombre: "Actor B", grupo: "contendiente" },
  ],
}

export const menciones = (actor: string, municipio: string | null = null) => ({
  aviso: AVISO,
  actor,
  periodo: PERIODO,
  base: base(actor, 4, 5, [["prensa", 3], ["video", 1]]),
  dice: conteo(3, 2, 1),
  dice_por_tipo: { vision: conteo(2, 1), ataque: conteo(1, 1) },
  dice_por_tema: { agua: conteo(3, 2, 1) },
  ataques_y_defensas: { ataque: { afirmaciones: 1, blancos: { partido_x: 1 } } },
  dicen_de: conteo(2, 2, 1),
  dicen_de_por_actor: { actor_b: conteo(2, 2, 1) },
  dicen_de_por_tipo: { ataque: conteo(2, 2, 1) },
  recientes_dice: [cita("l-001", actor, { tipo: "vision" })],
  recientes_dicen_de: [
    cita("l-002", "actor_b"),
    cita("l-003", "actor_b", { medio_propio: true, medio: "Medio P", forma: "parafrasis", estado_verificacion: "verificado" }),
  ],
  municipio,
  sin_municipio: 1,
})

export const ALERTAS = {
  aviso: AVISO,
  citas: { "l-1": cita("l-1", "actor_b", { texto: "Frase sintética de la alerta" }) } as Record<string, ReturnType<typeof cita>>,
  semana: "2026-11-02",
  fin: "2026-11-08",
  regla: { umbral: "2", semanas_previas: 2, minimo: 3, semanas_municipio: 4 },
  base: conteo(10, 6),
  alertas: [
    {
      alcance: "estatal", dimension: "sobre", sujeto: "actor_a", cvegeo: null, inicio: "2026-11-02", fin: "2026-11-08",
      conteo: 6, previos: [1, 2], promedio: "1.5", umbral: "2", medio_propio: 1, claves: ["l-1"], documentos: ["d-1", "d-2"],
    },
    {
      alcance: "municipal", dimension: "tema", sujeto: "agua", cvegeo: "32010", inicio: "2026-10-12", fin: "2026-11-08",
      conteo: 4, previos: [1, 1], promedio: "1", umbral: "2", medio_propio: 0, claves: ["l-2"], documentos: ["d-3"],
    },
  ],
  coordinadas: [
    {
      grupo: "b-1", desde: "2026-11-03", hasta: "2026-11-04", medios: ["Medio 1", "Medio 2", "Medio 3"], medios_propios: ["Medio P"],
      documentos: [{ documento: "p-1", fecha: "2026-11-03", medio: "Medio 1", medio_propio: false, titulo: "Boletín sintético", url: "https://ejemplo.mx/b1" }],
      marca: null,
    },
  ],
}  // prettier-ignore

const celda = (afirmaciones: number, propuestas = 0, concrecion: string | null = null, medioPropio = 0) => ({
  afirmaciones,
  documentos: afirmaciones,
  afirmaciones_medio_propio: medioPropio,
  propuestas,
  por_consolidar: [] as string[],
  concrecion,
  propone: propuestas > 0,
})

export const TEMAS = {
  aviso: AVISO,
  periodo: PERIODO,
  candidato: "actor_a",
  contendientes: ["actor_b", "actor_a"],
  filas: [
    { tema: "agua", descripcion: "Agua", con_ambito: true, excluido_de_vacio: false, etiquetas: ["disputado"], celdas: { actor_a: celda(5, 1, "propuesta", 1), actor_b: celda(2, 1, "idea_general") } },
    { tema: "seguridad", descripcion: "Seguridad", con_ambito: true, excluido_de_vacio: false, etiquetas: ["vacio"], celdas: { actor_a: celda(1), actor_b: celda(0) } },
    { tema: "campo", descripcion: "Campo", con_ambito: true, excluido_de_vacio: false, etiquetas: ["exclusivo"], celdas: { actor_a: celda(4) } },
  ],
  bases: [base("actor_a", 4, 10, [["prensa", 3], ["video", 1]]), base("actor_b", 2, 2, [["prensa", 2]])],
  comparabilidad: { comparable: false, motivos: ["fuentes_distintas"], texto: "Comparación desigual: fuentes distintas." },
  minimo_exclusivo: 3,
}  // prettier-ignore

export const NARRATIVAS = {
  aviso: AVISO,
  periodo: PERIODO,
  total: conteo(7, 5, 1),
  series: [
    { actor: "actor_a", tema: "agua", total: conteo(5, 3, 1), puntos: [{ mes: "2026-09", conteo: conteo(2, 1), cambio: null }, { mes: "2026-10", conteo: conteo(3, 2, 1), cambio: 1 }] },
    { actor: "actor_b", tema: "agua", total: conteo(2, 2), puntos: [{ mes: "2026-10", conteo: conteo(2, 2), cambio: 2 }] },
  ],
  encuadres: [{ actor: "actor_a", subtema: "mas pozos", variantes: ["Más pozos", "mas pozos"], temas: ["agua"], conteo: conteo(2, 2), primera: "2026-09-10", ultima: "2026-10-12" }],
  minimo_encuadre: 2,
  municipio: null,
  sin_municipio: 0,
}  // prettier-ignore

export const PROPUESTAS = {
  actor: "actor_a",
  propuestas: [
    { clave: "prop-1", actor: "actor_a", tema: "agua", concrecion: "propuesta", descripcion: "Riego sintético", afirmaciones: ["l-001"], municipios: ["32010"], primera: "2026-09-10", ultima: "2026-10-12" },
  ],
  por_consolidar: [cita("l-009", "actor_a", { tipo: "propuesta" })],
  por_tema: { agua: 1 },
  por_concrecion: { propuesta: 1 },
  respaldo: { "l-001": cita("l-001", "actor_a", { tipo: "propuesta", texto: "Propondré riego sintético" }) },
}  // prettier-ignore

const VISITAS = { total: 2, municipios: [["32010", 2]], con_fecha_de_publicacion: 1, primera: "2026-10-01", ultima: "2026-10-20", visitas: [] }
const GASTO = [{ moneda: "MXN", anuncios: 2, con_gasto: 2, minimo: "1100", maximo: null }]

export const RIVAL = {
  aviso: AVISO,
  actor: "actor_b",
  periodo: PERIODO,
  candidato: "actor_a",
  base_candidato: base("actor_a", 4, 10, [["prensa", 3], ["video", 1]]),
  comparabilidad: { comparable: false, motivos: ["fuentes_distintas"], texto: "Comparación desigual: fuentes distintas." },
  menciones: menciones("actor_b"),
  propuestas: 1,
  propuestas_por_concrecion: { idea_general: 1 },
  por_consolidar: 0,
  encuadres: [],
  visitas: VISITAS,
  gasto: GASTO,
}

export const ACTIVIDAD = {
  aviso: AVISO,
  actor: "actor_b",
  periodo: PERIODO,
  semanas: [
    { semana: "2026-10-26", conteo: conteo(1, 1) },
    { semana: "2026-11-02", conteo: conteo(0, 0) },
  ],
  visitas: VISITAS,
  anuncios: [
    {
      anuncio_id: "1", actor: "actor_b", anunciante: "Página B", pagado_por: "", fecha_inicio: "2026-10-01", fecha_fin: null,
      gasto_minimo: "100", gasto_maximo: "199", moneda: "MXN", tema: null, resumen: "Resumen sintético",
      url_biblioteca: "https://www.facebook.com/ads/library/?id=1", capturado_en: "2026-10-02", plataformas: ["facebook"],
    },
  ],
  gasto: GASTO,
}  // prettier-ignore

const dia = (hoy: Date, dias: number) => new Date(hoy.getTime() + dias * 86_400_000).toISOString().slice(0, 10)

export const hallazgo = (id: string, caducidad: string | null, oracion: string) => ({
  hallazgo_id: id, tipo: "alerta", regla: "alerta", oracion, estado: "borrador", confianza: "media", comparable: true,
  exportable: false, fecha: "2026-11-09", caducidad, caducado: false, motivo_caducidad: null, marcas: [], origen: "regla",
  reemplaza: null, reemplazado_por: null, revisado_en: null,
})  // prettier-ignore

export const bandeja = (hoy: Date) => ({
  conteos: { borrador: 4, revisado: 1, descartado: 0, caducados: 0 },
  hallazgos: [
    hallazgo("h-0001", dia(hoy, 3), "Hallazgo sintético que caduca pronto."),
    hallazgo("h-0002", dia(hoy, 30), "Hallazgo sintético con tiempo."),
  ],
})

/** Percepción sintética (contrato 1.3): el tono lo asigna quien extrae, con su cita. Sin URL (R5). */
const percepcionCita = (id: number, sobre: string, tono: string, quien: string) => ({
  id,
  sobre,
  sobre_nombre: sobre === "actor_a" ? "Actor A" : "Actor B",
  tono,
  quien,
  tema: "agua",
  tema_descripcion: "Agua",
  asunto: `asunto sintético ${id}`,
  cita: `Juicio sintético ${id}`,
  cita_verificada: true,
  fecha: "2026-10-2" + id,
  documento_tipo: "prensa",
  documento_titulo: "Columna sintética",
  medio: "Medio 1",
  medio_propio: false,
  cvegeo: null,
})

const tonos = (f: number, d: number, m: number) => ({ favorable: f, desfavorable: d, mixto: m })

export const percepcion = (sobre: string | null) => {
  const todas = [percepcionCita(1, "actor_a", "favorable", "columnista"), percepcionCita(2, "actor_a", "desfavorable", "partido_propio"), percepcionCita(3, "actor_b", "desfavorable", "medio")]
  const suyas = todas.filter((p) => sobre === null || p.sobre === sobre)
  return {
    aviso: AVISO,
    sobre,
    periodo: PERIODO,
    municipio: null,
    total: suyas.length,
    por_tono: tonos(suyas.filter((p) => p.tono === "favorable").length, suyas.filter((p) => p.tono === "desfavorable").length, 0),
    por_quien: Object.fromEntries([...new Set(suyas.map((p) => p.quien))].map((q) => [q, tonos(suyas.filter((p) => p.quien === q && p.tono === "favorable").length, suyas.filter((p) => p.quien === q && p.tono === "desfavorable").length, 0)])),
    recientes: suyas,
    resumen: [
      { sobre: "actor_a", nombre: "Actor A", tipo: "actor", por_tono: tonos(1, 1, 0), total: 2 },
      { sobre: "actor_b", nombre: "Actor B", tipo: "actor", por_tono: tonos(0, 1, 0), total: 1 },
      { sobre: "gobierno_estatal", nombre: "Gobierno estatal", tipo: "gobierno", por_tono: tonos(0, 4, 0), total: 4 },
    ],
  }
} // prettier-ignore

export const MARCAS = { marcas: [] as unknown[] }

/** Modo lectura sintético: la forma de `GET /api/entorno/lectura`. */
export const LECTURA = {
  aviso: AVISO,
  semana: "2026-11-02",
  fin: "2026-11-08",
  periodo: PERIODO,
  candidato: "actor_a",
  movidas: [
    { alcance: "estatal", dimension: "actor", sujeto: "actor_b", cvegeo: null, conteo: 6, previos: [1, 2], promedio: "1.5",
      frase: cita("l-7", "actor_b", { texto: "Frase con sustancia", tipo: "propuesta" }) },
  ],
  de_candidato: {
    total: 2, por_tono: { favorable: 1, desfavorable: 1, mixto: 0 }, favorables_de_su_partido: 0,
    en_contra: [percepcion("actor_a").recientes[1]], a_favor_fuera_de_su_partido: [percepcion("actor_a").recientes[0]], lo_nombran_rivales: 0,
  },
  difieren: [
    { cifra_id: "c-1", valor: "27", valor_maximo: null, unidad: "%", valor_oficial: "12.9", diferencia_relativa: "1.09",
      indicador: "Indicador sintético", fuente: "Fuente sintética", fecha: "2026-05-11", cita: cita("l-8", "actor_a", { tipo: "dato_citado" }) },
  ],
  versiones: [
    { clave: "empleados_de_sus_empresas", valores_distintos: 2, versiones: [
      { valor: "200", valor_maximo: null, unidad: "colaboradores", fecha: "2026-09-21", cita: null },
      { valor: "300", valor_maximo: null, unidad: "colaboradores", fecha: "2026-10-20", cita: null },
    ] },
  ],
  te_ganan: [{ tema: "agua", descripcion: "Agua", quienes: [["actor_b", "propuesta"]] }],
  solo_suyos: [{ tema: "campo", descripcion: "Campo", quienes: [["actor_a", "idea_general"]] }],
  rivales: [
    { actor: "actor_b", afirmaciones: 2, ultima: "2026-10-30", frase: cita("l-7", "actor_b"), por_tono: { favorable: 0, desfavorable: 1, mixto: 0 },
      en_contra: percepcion("actor_b").recientes[0], propuestas: 1 },
  ],
} // prettier-ignore
