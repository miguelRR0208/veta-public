/**
 * Extremo a extremo de E8, sesión 7: encuestas (UI-09) y entorno político (UI-08, primera parte), sobre la SPA
 * compilada, a 390 y 1366 px. API simulada con datos sintéticos. Criterios: la gráfica con la banda de error
 * cabe y se ve a 390 px, sin desplazamiento horizontal, y sin violaciones graves de axe (WCAG 2.2 AA, incluido
 * `target-size`) con las tarjetas, el panel de captura y los cuadros abiertos.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { preparar } from "./simulacion-territorial"

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

const punto = (encuesta: string, casa: string, fecha: string, valor: number, margen: number | null) => ({
  encuesta_id: encuesta, casa, fecha, tipo_fecha: "levantamiento", valor: String(valor), origen: "publicado",
  margen: margen === null ? null : String(margen),
  inferior: margen === null ? null : String(valor - margen), superior: margen === null ? null : String(valor + margen),
})
const serie = (actor: string, nombre: string, metrica: string, puntos: unknown[], grupo = "candidato") => ({
  grupo, escenario: "base", escenario_nombre: "Base", metrica, actor, actor_nombre: nombre, puntos,
})
const TENDENCIA = {
  series: [
    serie("actor_a", "Actor A", "intencion_bruta", [punto("e1", "casa_x", "2026-08-01", 28, 3), punto("e2", "casa_x", "2026-10-01", 31, 3), punto("e3", "casa_y", "2026-10-10", 25, null)]),
    serie("actor_b", "Actor B", "intencion_bruta", [punto("e1", "casa_x", "2026-08-01", 22, 3), punto("e3", "casa_y", "2026-10-10", 24, null)]),
    serie("actor_a", "Actor A", "saldo", [{ ...punto("e1", "casa_x", "2026-08-01", 12, null), origen: "calculado" }], "opinion"),
    serie("actor_a", "Actor A", "conocimiento", [punto("e1", "casa_x", "2026-08-01", 55, null)], "opinion"),
  ],
  candidato_contra_partido: [
    { encuesta_id: "e1", escenario: "base", candidato: "actor_a", metrica: "intencion_bruta", valor_candidato: "28", partido: "partido_x", escenario_partido: "base", valor_partido: "21", diferencia: "7", contra: "partido", margen: "3", supera_margen: true },
  ],
  candidato_partido_no_comparables: [
    { encuesta_id: "e3", escenario: "", candidato: "", partido: "", contra: "", motivo: "sin_preferencias", texto: "La encuesta no publica preferencia por partido" },
  ],
  sin_fecha: [],
}
const ficha = (id: string, extra: Record<string, unknown> = {}) => ({
  encuesta_id: id, casa: "casa_x", cliente: "Cliente sintético", levantamiento_inicio: "2026-07-28", levantamiento_fin: "2026-08-01",
  fecha_publicacion: "2026-08-03", fecha_serie: "2026-08-01", tipo_fecha: "levantamiento", muestra: 1000, metodo: "vivienda",
  margen_error: "3", registrada_ante: "por_verificar", metodologia_publica: false, coincide_medio: "por_verificar",
  medio: "Medio Uno", medio_propio: true, url_nota: "https://ejemplo.mx/1", fuente_primaria_url: null, notas: "",
  avisos: [{ clave: "registro_por_verificar", texto: "Registro ante la autoridad por verificar" }],
  fuera_de_tendencia: [{ escenario: "base", actor: "actor_a", metrica: "aprobacion", valor: "41" }],
  resultados: [
    { escenario: "base", actor: "actor_a", metrica: "intencion_bruta", valor: "28", pagina: 3, nota: "" },
    { escenario: "base", actor: "actor_b", metrica: "intencion_bruta", valor: "22", pagina: 3, nota: "" },
  ],
  origen: "veta", doc_id: "d-1", registro_evidencia: "", estudio: null, ...extra,
})
const OPCIONES = {
  casas: [{ clave: "casa_x", nombre: "Casa X" }, { clave: "casa_y", nombre: "Casa Y" }],
  escenarios: [{ clave: "base", nombre: "Base" }],
  actores: [
    { clave: "actor_a", nombre: "Actor A", grupo: "contendiente" },
    { clave: "actor_b", nombre: "Actor B", grupo: "contendiente" },
    { clave: "partido_x", nombre: "Partido X", grupo: "partido" },
  ],
  metricas: [
    { clave: "intencion_bruta", nombre: "Intención bruta", grupo: "candidato" },
    { clave: "conocimiento", nombre: "Conocimiento", grupo: "opinion" },
    { clave: "aprobacion", nombre: "Aprobación", grupo: "otra" },
  ],
  metodos: [{ clave: "vivienda", nombre: "En vivienda" }],
  registros: [{ clave: "por_verificar", nombre: "Por verificar" }, { clave: "ieez", nombre: "IEEZ" }],
  coincidencias: [{ clave: "por_verificar", nombre: "Por verificar" }, { clave: "si", nombre: "Coincide" }],
}
const POSIBLE = {
  posible_id: 9, doc_id: "d-9", titulo: "Nota sintética con una encuesta", fecha: "2026-10-20", medio: "Medio Dos",
  medio_propio: false, url: "https://ejemplo.mx/9", terminos: ["encuesta"], casas: ["casa_y"], porcentajes: 4,
  estado: "pendiente", encuesta_id: null, motivo_descarte: "", misma_encuesta: ["e3"],
}
const TRAYECTORIA = {
  actor: "actor_a", nombre: "Actor A", por_tipo: { votacion: 2, iniciativa: 1 }, por_autoria: { propia: 1, sin_autoria: 2 },
  por_tema: { sin_tema: 3 }, por_tema_palabras: { mineria: 2, sin_tema: 1 }, nombres_temas: { mineria: "Minería" },
  registros: [
    { registro_id: "v-1", fecha: "2013-03-12", tipo: "votacion", descripcion: "Decreto sintético en materia minera", autoria: null, resultado: "Aprobado", sentido_voto: "a_favor", fuente_oficial_url: "https://sitl.ejemplo/1", estado_verificacion: "verificado", temas: [], tema_palabras: "mineria", fecha_precision: "dia", temas_fuente: [], tema: "Minería", tema_origen: "palabras", temas_catalogo: ["mineria"] },
    { registro_id: "i-1", fecha: "2013-05-01", tipo: "iniciativa", descripcion: "Iniciativa sintética sobre minas", autoria: "propia", resultado: null, sentido_voto: null, fuente_oficial_url: "https://sitl.ejemplo/2", estado_verificacion: "verificado", temas: [], tema_palabras: "mineria", fecha_precision: "dia", temas_fuente: [], tema: "Minería", tema_origen: "palabras", temas_catalogo: ["mineria"] },
    { registro_id: "v-2", fecha: "2014-02-01", tipo: "votacion", descripcion: "Elección de la mesa directiva", autoria: null, resultado: null, sentido_voto: "ausente", fuente_oficial_url: null, estado_verificacion: "por_verificar_fuente", temas: [], tema_palabras: "sin_tema", fecha_precision: "dia", temas_fuente: [], tema: "Sin tema", tema_origen: "sin_tema", temas_catalogo: [] },
  ],
}
const oficial = { indicador: "I-1", indicador_nombre: "Indicador sintético", territorio: "32", periodo: "2025", inicio: "2025-01-01", fin: "2025-12-31", valor: "101", metodologia: "M-1", fuente: "F-1", conjunto: "Conjunto sintético", fecha_corte: "2025-12-31", fecha_publicacion: "2026-02-01" }
const cifra = (id: string, extra: Record<string, unknown>) => ({
  cifra_id: id, afirmacion_id: "a-1", doc_id: "d-1", fecha_cita: "2026-10-01", url: "https://ejemplo.mx/1", medio_propio: false,
  indicador_texto: "dato sintético", valor: "100", valor_maximo: null, unidad: "millones", periodo_referido: "2025",
  periodo_inicio: "2025-01-01", periodo_fin: "2025-12-31", estado: "coincide", estado_origen: "calculado", motivo: null,
  indicador: "I-1", valor_oficial: "101", fuente_oficial: "F-1", marcas: [], diferencia_relativa: "0.0099",
  inconsistente_con: [], estado_calculado: "coincide", valores_oficiales: [oficial], ...extra,
})
const CONSISTENCIA = {
  actor: "actor_a", nombre: "Actor A", por_estado: { coincide: 1, sin_fuente_oficial: 1 },
  cifras: [cifra("c-1", {}), cifra("c-2", { indicador: null, estado: "sin_fuente_oficial", motivo: "sin_registro_publico", valor_oficial: null, valores_oficiales: [] })],
  citas: {},
}

async function prepararE8(page: Page) {
  await preparar(page)
  await page.route("**/api/encuestas", (ruta) => ruta.fulfill({ json: [ficha("e1"), ficha("e3", { casa: "casa_y", origen: "paquete", margen_error: null, medio_propio: false })] }))
  await page.route("**/api/encuestas/tendencia", (ruta) => ruta.fulfill({ json: TENDENCIA }))
  await page.route("**/api/encuestas/captura/opciones", (ruta) => ruta.fulfill({ json: OPCIONES }))
  await page.route("**/api/encuestas/posibles?**", (ruta) =>
    ruta.fulfill({ json: new URL(ruta.request().url()).searchParams.get("estado") === "pendiente" ? [POSIBLE] : [] }),
  )
  await page.route("**/api/trayectoria/*", (ruta) => ruta.fulfill({ json: TRAYECTORIA }))
  await page.route("**/api/consistencia/*", (ruta) => ruta.fulfill({ json: CONSISTENCIA }))
}

test("la tendencia con su banda de error cabe a lo ancho y pasa axe", async ({ page }) => {
  await prepararE8(page)
  await page.goto("/encuestas")
  const grafica = page.getByRole("img", { name: /Cada línea une solo encuestas de la misma casa/ })
  await expect(grafica).toBeVisible()
  await expect(grafica.locator("canvas")).toBeVisible()
  const caja = await grafica.boundingBox()
  const ancho = page.viewportSize()?.width ?? 0
  expect(caja && caja.width > 250 && caja.x >= 0 && caja.x + caja.width <= ancho, "la gráfica cabe en la pantalla").toBe(true)
  await expect(page.getByText("Punto hueco: sin margen publicado").first()).toBeVisible()
  await page.getByText(/Ver los valores/).first().click()
  await expect(page.getByRole("table", { name: "Valores de la tendencia" }).getByText("Sin margen publicado").first()).toBeVisible()
  await expect(page.getByText("+7 pts")).toBeVisible()
  await expect(page.getByText("Supera el margen (±3)")).toBeVisible()
  await revisar(page)
})

test("«La última de cada casa» muestra la encuesta más reciente de cada casa, sin promediar, y pasa axe", async ({ page }) => {
  await prepararE8(page)
  await page.goto("/encuestas")
  const franja = page.getByRole("region", { name: "La última de cada casa" })
  await expect(franja).toBeVisible()
  await expect(franja.getByText(/Cada casa por separado; VETA no promedia ni hace encuestas \(R10\)\./)).toBeVisible()
  await expect(franja.getByRole("heading", { level: 3 })).toHaveText(["Casa Y", "Casa X"])
  await expect(franja.getByText("Sin margen publicado: no se puede decir si la diferencia cuenta")).toBeVisible()
  const ancho = page.viewportSize()?.width ?? 0
  const caja = await franja.boundingBox()
  expect(caja && caja.x >= 0 && caja.x + caja.width <= ancho, "la franja cabe en la pantalla").toBe(true)
  await revisar(page)
  // Una casa sola: sus encuestas por separado en barras laterales, que también caben y pasan axe.
  await franja.getByRole("group", { name: "Casa encuestadora" }).getByRole("button", { name: /Casa X/ }).click()
  await expect(franja.getByText("Margen de error publicado").first()).toBeVisible()
  const sola = await franja.boundingBox()
  expect(sola && sola.x >= 0 && sola.x + sola.width <= ancho, "la vista de una casa cabe en la pantalla").toBe(true)
  await revisar(page)
})

test("las tarjetas de encuestas, el panel de captura y el cuadro de descarte pasan axe", async ({ page }) => {
  await prepararE8(page)
  await page.goto("/encuestas")
  await page.getByRole("tab", { name: "Encuestas (2)" }).click()
  // Una encuesta a la vez: lista a un lado y la ficha elegida.
  const lista = page.getByRole("list", { name: "Encuestas registradas" })
  await expect(lista.getByRole("button")).toHaveCount(2)
  await expect(page.getByRole("article")).toHaveCount(1)
  await expect(page.getByRole("article").getByText("Registro ante la autoridad por verificar")).toBeVisible()
  await revisar(page)
  await lista.getByRole("button", { name: /Casa Y/ }).click()
  await expect(page.getByRole("article", { name: "Ficha de Casa Y" })).toBeVisible()
  await lista.getByRole("button", { name: /Casa X/ }).click()
  await page.getByRole("button", { name: "Corregir" }).click()
  const panel = page.getByRole("dialog")
  await expect(panel.getByLabel("Casa encuestadora")).toHaveValue("casa_x")
  await revisar(page)
  await panel.getByRole("button", { name: "Siguiente" }).click()
  await expect(panel.getByText("Resultado 2")).toBeVisible()
  await revisar(page)
  await panel.getByRole("button", { name: "Cerrar" }).click()
  await page.getByRole("tab", { name: "Posibles encuestas (1)" }).click()
  await expect(page.getByText("Nota sintética con una encuesta")).toBeVisible()
  await revisar(page)
  await page.getByRole("button", { name: "Descartar" }).click()
  await expect(page.getByRole("alertdialog")).toBeVisible()
  await revisar(page)
})

test("entorno político: trayectoria por tema y verificador por indicador pasan axe", async ({ page }) => {
  await prepararE8(page)
  await page.goto("/entorno")
  // Desde C-55 no hay selector «Actor»: abre en el candidato de la campaña (las tarjetas necesitan la API de temas,
  // que esta prueba no simula).
  await expect(page.getByRole("tab", { name: "Trayectoria" })).toBeVisible()
  // Desde E9 (sesión 5) abre en «Lo que se dice»; la trayectoria es su propia pestaña.
  await page.getByRole("tab", { name: "Trayectoria" }).click()
  await page.getByText("Minería", { exact: true }).click()
  await expect(page.getByText("Decreto sintético en materia minera")).toBeVisible()
  await revisar(page)
  await page.getByRole("tab", { name: "Verificador de cifras" }).click()
  await expect(page.getByText(/Valor oficial más reciente usado/)).toBeVisible()
  await expect(page.getByRole("heading", { name: "Sin indicador oficial ligado (1)" })).toBeVisible()
  await revisar(page)
})
