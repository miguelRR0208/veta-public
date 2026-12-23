/**
 * Extremo a extremo de la capa «Resultados» y las capas de la campaña del mapa único (UI-06, E3 y E4) sobre la SPA compilada, a 390 y 1366 px.
 * API simulada con los datos sintéticos de `tests/datos-electorales.ts`; sin mapa base preparado. Criterios:
 * sin desplazamiento horizontal y sin violaciones graves de axe (WCAG 2.2 AA).
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { responderCampana, responderElectoral } from "../datos-electorales"
import { CONTORNO, seleccionarEstado } from "./simulacion-territorial"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }

async function preparar(page: Page) {
  const indice = await (await page.request.get("/static/spa/index.html")).text()
  await page.route(/^http:\/\/127\.0\.0\.1:4173\/(?!static\/|api\/|tiles\/)/, (ruta) =>
    ruta.request().resourceType() === "document"
      ? ruta.fulfill({ body: indice, contentType: "text/html; charset=utf-8" })
      : ruta.continue(),
  )
  await page.route("**/api/**", (ruta) => {
    const url = new URL(ruta.request().url())
    if (url.pathname === "/api/sesion") {
      return ruta.fulfill({ json: { usuario: { id: 7, nombre_usuario: "operador" }, campana_activa: A, campanas: [A] } })
    }
    // El contorno del estado: sin él no hay estado que seleccionar (C-15).
    if (url.pathname === "/api/mapa/contorno") return ruta.fulfill({ json: CONTORNO })
    const respuesta = responderCampana(url) ?? responderElectoral(url)
    return respuesta === null ? ruta.fulfill({ status: 404, json: {} }) : ruta.fulfill({ json: respuesta })
  })
  await page.route("**/tiles/**", (ruta) => ruta.fulfill({ status: 404, body: "" }))
}

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(
    graves.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join("; ")})`),
    "violaciones graves de axe",
  ).toEqual([])
}

async function abrirPanel(page: Page, telefono: boolean) {
  if (telefono) await page.getByRole("button", { name: /Resumen, matriz partido/ }).click()
}

test("abre con la elección más reciente, su leyenda, el resumen y la matriz, y pasa axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/electoral")
  await seleccionarEstado(page)
  const leyenda = page.getByRole("region", { name: "Leyenda" })
  await expect(leyenda.getByText("% de MORENA")).toBeVisible()
  await abrirPanel(page, info.project.name.startsWith("telefono"))
  await expect(page.getByText(/Primer lugar:/)).toBeVisible()
  // Matriz plegada con gráfica (C-11); la tabla, plegada debajo.
  await page.getByRole("button", { name: "Matriz partido × elección", exact: true }).click()
  await expect(page.getByRole("img", { name: /Barras: porcentaje de la votación por partido/ })).toBeVisible()
  await page.getByText("Ver la tabla de todas las elecciones").click()
  await expect(page.getByRole("table", { name: /porcentaje de la votación total/ })).toBeVisible()
  await revisar(page)
})

test("la tabla del mapa y la fuerza territorial pasan axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/electoral")
  await seleccionarEstado(page)
  await page.getByRole("button", { name: "Ver como tabla" }).click()
  const tabla = page.getByRole("table", { name: /% de MORENA por municipio/ })
  await expect(tabla.getByRole("row")).toHaveCount(4)
  await revisar(page)
  await page.getByRole("button", { name: "Cerrar tabla" }).click()
  await abrirPanel(page, info.project.name.startsWith("telefono"))
  await page.getByRole("button", { name: "Fuerza territorial", exact: true }).click()
  await expect(page.getByRole("img", { name: /municipios donde/ })).toBeVisible()
  await page.getByText("Ver la tabla de los 58 municipios").click()
  await expect(page.getByRole("table", { name: /por municipio en cada elección/ })).toBeVisible()
  await revisar(page)
})

test("cambiar a 2021 y elegir partido pide el mapa nuevo", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/electoral")
  await seleccionarEstado(page)
  await expect(page.getByRole("region", { name: "Leyenda" })).toBeVisible()
  // C-22: el selector va dentro del panel; en el teléfono, la hoja inferior se abre primero.
  await abrirPanel(page, info.project.name.startsWith("telefono"))
  const peticion = page.waitForRequest(/eleccion=1&partido=pri/)
  await page.getByRole("combobox", { name: "Elección" }).selectOption("1")
  await page.getByRole("combobox", { name: "Partido" }).selectOption("pri")
  await peticion
  await expect(page.getByRole("region", { name: "Leyenda" }).getByText("% de PRI")).toBeVisible()
  await revisar(page)
})

test("las capas de la campaña (segmentos, prioridad y escenarios) pasan axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/electoral")
  await seleccionarEstado(page)
  // «De la campaña» abre plegada cuando la capa elegida es pública (C-20).
  await page.getByRole("button", { name: /^De la campaña/ }).click()
  await page.getByRole("radio", { name: "Segmentos" }).check()
  await expect(page.getByRole("region", { name: "Leyenda" }).getByText("Segmento de la campaña")).toBeVisible()
  if (info.project.name.startsWith("telefono")) await page.getByRole("button", { name: /Dónde gana/ }).click()
  await expect(page.getByText(/Cuántos municipios/)).toBeVisible()
  await revisar(page)

  await page.getByRole("radio", { name: "Prioridad" }).check()
  await expect(page.getByText(/Base de cobertura insuficiente/)).toBeVisible()
  await revisar(page)

  await page.getByRole("radio", { name: "Escenarios" }).check()
  await page.getByRole("combobox", { name: "Escenario guardado" }).selectOption("5")
  await expect(page.getByText(/Gana en/)).toBeVisible()
  await revisar(page)
  await page.getByRole("button", { name: "Nuevo escenario" }).click()
  await expect(page.getByRole("form", { name: "Nuevo escenario de alianza" })).toBeVisible()
  await revisar(page)
})

test("la capa «Cobertura» (E11) con su leyenda, panel y tabla pasa axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/territorial?capa=cobertura")
  await seleccionarEstado(page)
  await expect(page.getByRole("radio", { name: "Cobertura" })).toBeChecked()
  const leyenda = page.getByRole("region", { name: "Leyenda" })
  await expect(leyenda.getByText("Cobertura de Actor A")).toBeVisible()
  if (info.project.name.startsWith("telefono")) await page.getByRole("button", { name: /Dónde ha estado/ }).click()
  await expect(page.getByText(/Base insuficiente: 3 documentos/)).toBeVisible()
  await revisar(page)
  await page.getByRole("button", { name: "Ver como tabla" }).click()
  await expect(page.getByRole("table", { name: /Cobertura de Actor A por municipio/ }).getByRole("row")).toHaveCount(4)
  await revisar(page)
})

test("la capa «Lo que se pide» (E11, pública) con su leyenda y tabla pasa axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/territorial?capa=demanda")
  await seleccionarEstado(page)
  await expect(page.getByRole("radio", { name: "Lo que se pide" })).toBeChecked()
  await expect(page.getByRole("region", { name: "Leyenda" }).getByText("Lo que se pide: Agua y presas")).toBeVisible()
  if (info.project.name.startsWith("telefono")) await page.getByRole("button", { name: /Documentos con quejas/ }).click()
  await expect(page.getByRole("combobox", { name: "Tema" })).toHaveValue("agua")
  await revisar(page)
  await page.getByRole("button", { name: "Ver como tabla" }).click()
  await expect(page.getByRole("table", { name: /Documentos de Agua y presas por municipio/ }).getByRole("row")).toHaveCount(4)
  await revisar(page)
})
