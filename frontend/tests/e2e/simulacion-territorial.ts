/** API simulada de la vista territorial para las pruebas de extremo a extremo (datos sintéticos). */
import { expect, type Page } from "@playwright/test"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }
const USUARIO = { id: 7, nombre_usuario: "operador" }

const indicador = (clave: string, nombre: string, por_defecto = false) => ({
  clave, nombre, definicion: `Definición de ${nombre}`, unidad: "porcentaje", denominador: "viviendas",
  sentido: "mas_es_mejor", con_datos: true, en_mapa: true, por_defecto,
})
const INDICADORES = [
  { clave: "conectividad", nombre: "Conectividad", es_contexto: false, temas: [{ clave: "internet", nombre: "Internet",
    indicadores: [indicador("I-090.PCN_VPH_INTER", "Viviendas con internet", true), indicador("I-091.PCN_VPH_PC", "Viviendas con computadora")] }] },
]

const cuadro = (x: number) => [[[[x, 22.5], [x + 0.4, 22.5], [x + 0.4, 22.9], [x, 22.9], [x, 22.5]]]]
const MAPA = {
  type: "FeatureCollection",
  features: [
    { type: "Feature", id: "32010", geometry: { type: "MultiPolygon", coordinates: cuadro(-103.2) },
      properties: { cvegeo: "32010", nombre: "Fresnillo", valor: "75.7", clase: 1, lugar_estatal: 1, total_lugares: 2, marcas: [], dato_id: 1 } },
    { type: "Feature", id: "32002", geometry: { type: "MultiPolygon", coordinates: cuadro(-102.8) },
      properties: { cvegeo: "32002", nombre: "Apulco", valor: "40.1", clase: 0, lugar_estatal: 2, total_lugares: 2, marcas: ["precision_baja"], dato_id: 2 } },
  ],
  metadatos: {
    indicador: indicador("I-090.PCN_VPH_INTER", "Viviendas con internet"), periodo: "2025", fuente: "INEGI",
    fecha_corte: "2025-10-15", fecha_publicacion: null, valor_estatal: "70.2", metodologia_version: "EIC-2025",
    nota_metodologia: "Estimación por muestra.", leyenda: { metodo: "cuantiles", minimo: "40.1", cortes: ["40.1", "75.7"] },
    marcas: [{ clave: "precision_baja", nombre: "Precisión baja (CV de 30% o más)" }],
  },
}

// Contorno sin indicador (C-02): el estado y sus municipios, solo con clave y nombre.
export const CONTORNO = {
  entidades: { type: "FeatureCollection", features: [{ type: "Feature", id: "32",
    geometry: { type: "MultiPolygon", coordinates: [[[[-103.2, 22.5], [-102.4, 22.5], [-102.4, 22.9], [-103.2, 22.9], [-103.2, 22.5]]]] },
    properties: { cvegeo: "32", nombre: "Zacatecas" } }] },
  municipios: { type: "FeatureCollection", features: MAPA.features.map((f) => ({ type: "Feature", id: f.id, geometry: f.geometry,
    properties: { cvegeo: f.properties.cvegeo, nombre: f.properties.nombre } })) },
}

const cifra = (clave: string, nombre: string, valor: string, extra: Record<string, unknown> = {}) => ({
  dato_id: clave.length, distribucion: ["40.1", "52.3", "61.0", "75.7"], indicador: indicador(clave, nombre), periodo: "2025",
  valor, cv: "8.0", limite_inferior: null, limite_superior: null, marcas: [], valor_estatal: "70.2",
  diferencia_estatal: (Number(valor) - 70.2).toFixed(1), lugar_estatal: 1, total_lugares: 4, periodo_anterior: null,
  valor_anterior: null, cambio: null, fuente: "INEGI", fecha_corte: "2025-10-15", metodologia_version: "EIC-2025",
  nota_metodologia: "Estimación por muestra. Sin comparación con 2020.", ...extra,
})
export const FICHA = {
  territorio: { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio", padre: "32", area_km2: "4947.0", cabecera: null, localidades: 287 },
  ambitos: [
    { clave: "conectividad", nombre: "Conectividad", es_contexto: false, temas: [{ clave: "internet", nombre: "Internet", cifras: [
      cifra("I-090.PCN_VPH_INTER", "Viviendas con internet", "75.7"),
      cifra("I-091.PCN_VPH_PC", "Viviendas con computadora", "31.2", { marcas: [{ clave: "precision_baja", nombre: "Precisión baja (CV de 30% o más)" }] }),
    ] }] },
  ],
}
const DATO = {
  cifra: cifra("I-090.PCN_VPH_INTER", "Viviendas con internet", "75.7"), territorio: FICHA.territorio,
  metodologia: { version: "EIC-2025", nota: null },
  fuente: { clave: "F-01", institucion: "Instituto Nacional de Estadística y Geografía", siglas: "INEGI", licencia: "Términos de libre uso de la información del INEGI", atribucion: null },
  archivo: { conjunto: "Encuesta Intercensal 2025", nombre_original: "eic2025.zip", sha256: "f".repeat(64), bytes: 1, mecanismo: "M-08",
    fecha_publicacion: "2026-09-22", fecha_corte: "2025-10-15", fecha_obtencion: "2026-10-30T12:00:00Z" },
}

const ACTOR_A = { clave: "actor_a", nombre: "Actor A", tipo: "contendiente" }
const documento = (id: string, extra: Record<string, unknown> = {}) => ({
  doc_id: id, tipo: "prensa", titulo: `Titular ${id}`, fecha: "2026-10-02", fecha_dudosa: false, url: `https://medio.example/${id}`,
  formato: "nota", medio: "Medio A", medio_propio: false, texto_disponible: true, ...extra,
})
export const DISCURSO = {
  cvegeo: "32010", afirmaciones: 2, documentos: 2, actores: 1, en_medio_propio: 1, primera_fecha: "2026-10-01", ultima_fecha: "2026-10-02",
  temas: [{ clave: "agua", descripcion: "Agua y presas", afirmaciones: 2, actores: [{ actor: ACTOR_A, afirmaciones: 2, en_medio_propio: 1, documentos: 2 }] }],
  recientes: [
    { afirmacion_id: "lote_001-002", actor: ACTOR_A, tema: "agua", tipo: "propuesta", forma: "cita_directa", texto: "Vamos a rehabilitar las presas",
      localizador: "00:00:10", estado_verificacion: "por_verificar_audio", documento: documento("d-2", { medio: "Medio P", medio_propio: true, tipo: "video" }) },
    { afirmacion_id: "lote_001-001", actor: ACTOR_A, tema: "agua", tipo: "vision", forma: "parafrasis", texto: "El agua es un derecho",
      localizador: "§1", estado_verificacion: "por_verificar_fuente", documento: documento("d-1", { fecha: "2026-10-01" }) },
  ],
}
export const VISITAS = {
  cvegeo: "32010", total: 2, con_fecha_del_evento: 1, con_fecha_de_publicacion: 1, primera_fecha: "2026-10-11", ultima_fecha: "2026-10-12",
  por_actor: [{ actor: ACTOR_A, visitas: 2 }],
  visitas: [
    { evento_id: "ev-0002", actor: ACTOR_A, fecha: "2026-10-12", fecha_es_publicacion: true, tipo: "gira", localidad: "Una localidad", con_quien: [],
      doc_id: "d-2", documento_titulo: "Titular d-2", documento_url: "https://medio.example/d-2", medio: "Medio P", medio_propio: true },
    { evento_id: "ev-0001", actor: ACTOR_A, fecha: "2026-10-11", fecha_es_publicacion: false, tipo: "reunion", localidad: null, con_quien: ["Actor B"],
      doc_id: "d-1", documento_titulo: "Titular d-1", documento_url: "https://medio.example/d-1", medio: "Medio A", medio_propio: false },
  ],
}
const evidencia = (tipo: string, clave: string, extra: Record<string, unknown> = {}) => ({
  tipo, clave, resumen: `Resumen de ${clave}`, vigente: true, fecha: "2026-10-02", actor: ACTOR_A, datos: [], documento: null, localizador: null,
  contexto: [], relacionadas: [], fuente_url: null, estado_verificacion: null, ...extra,
})
export const EVIDENCIAS: Record<string, unknown> = {
  "afirmacion/lote_001-001": evidencia("afirmacion", "lote_001-001", {
    resumen: "El agua es un derecho", documento: documento("d-1"), localizador: "§1", estado_verificacion: "por_verificar_fuente",
    datos: [{ clave: "forma", valor: "parafrasis" }, { clave: "tema", valor: "agua" }],
    contexto: [
      { localizador: "titular", texto: "Titular uno", dudoso: false, destacado: false },
      { localizador: "§1", texto: "El agua es un derecho y hay que cuidarla.", dudoso: false, destacado: true },
      { localizador: "§2", texto: "Segundo párrafo.", dudoso: false, destacado: false },
    ],
  }),
  "evento/ev-0002": evidencia("evento", "ev-0002", { documento: documento("d-2", { medio: "Medio P", medio_propio: true }),
    datos: [{ clave: "fecha_es_publicacion", valor: "si" }] }),
}

/** «Lo que destaca» de la ficha (E5): sigue la configuración de la campaña activa. */
export const DESTACADOS = [
  { indicador_clave: "I-090.PCN_VPH_INTER", indicador: "Viviendas con internet", regla: "extremo_estatal",
    explicacion: "Tiene el porcentaje más alto de viviendas con internet: lugar 1 de 2.", valor_id: 1, marcas: [] },
  { indicador_clave: "I-091.PCN_VPH_PC", indicador: "Viviendas con computadora", regla: "cambio_fuerte",
    explicacion: "Su porcentaje de viviendas con computadora cambió más que en 9 de cada 10 municipios.", valor_id: 2, marcas: ["estimado"] },
]

export async function preparar(page: Page) {
  const indice = await (await page.request.get("/static/spa/index.html")).text()
  await page.route(/^http:\/\/127\.0\.0\.1:4173\/(?!static\/|api\/|tiles\/)/, (ruta) =>
    ruta.request().resourceType() === "document"
      ? ruta.fulfill({ body: indice, contentType: "text/html; charset=utf-8" })
      : ruta.continue(),
  )
  await page.route("**/api/sesion", (ruta) => ruta.fulfill({ json: { usuario: USUARIO, campana_activa: A, campanas: [A] } }))
  await page.route("**/api/indicadores", (ruta) => ruta.fulfill({ json: INDICADORES }))
  await page.route("**/api/mapa/municipios?**", (ruta) => ruta.fulfill({ json: MAPA }))
  await page.route("**/api/mapa/contorno?**", (ruta) => ruta.fulfill({ json: CONTORNO }))
  await page.route("**/api/territorios?**", (ruta) =>
    ruta.fulfill({ json: [{ cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio", padre: "32" }] }),
  )
  await page.route("**/api/ficha/**", (ruta) => ruta.fulfill({ json: FICHA }))
  await page.route("**/api/dato/**", (ruta) => ruta.fulfill({ json: DATO }))
  // Las más específicas después de la general de la ficha: Playwright prueba primero la última registrada.
  await page.route("**/api/ficha/*/discurso", (ruta) => ruta.fulfill({ json: DISCURSO }))
  await page.route("**/api/ficha/*/visitas", (ruta) => ruta.fulfill({ json: VISITAS }))
  await page.route("**/api/destacados/*", (ruta) => ruta.fulfill({ json: DESTACADOS }))
  await page.route("**/api/evidencia/**", (ruta) => {
    const [tipo, clave] = new URL(ruta.request().url()).pathname.replace("/api/evidencia/", "").split("/")
    const e = EVIDENCIAS[`${tipo}/${clave}`]
    return e ? ruta.fulfill({ json: e }) : ruta.fulfill({ status: 404, json: {} })
  })
  await page.route("**/tiles/**", (ruta) => ruta.fulfill({ status: 404, body: "" }))
}

/** Sin botón «Seleccionar» (C-15): con teclado, el mapa se enfoca y Enter selecciona el estado. */
export async function seleccionarEstado(page: Page) {
  const mapa = page.getByRole("region", { name: /Pulsa Enter para seleccionar/ })
  await mapa.focus()
  await page.keyboard.press("Enter")
  await expect(mapa).toHaveCount(0)
}
