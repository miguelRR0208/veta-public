/**
 * Extremo a extremo de la vista territorial (UI-03, commit 14) sobre la SPA compilada, a 390 y 1366 px.
 * API simulada con datos sintéticos; sin mapa base preparado (el manifiesto da 404), así se prueba también
 * ese aviso. Criterios: sin desplazamiento horizontal y sin violaciones graves de axe (WCAG 2.2 AA).
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page, type TestInfo } from "@playwright/test"

import { preparar, seleccionarEstado } from "./simulacion-territorial"

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

/** Desde el 12 nov (C-02) no hay indicador por omisión: se elige en el panel (en el teléfono, cerrado). */
async function elegirIndicador(page: Page, info: TestInfo, nombre: string) {
  const panel = page.getByRole("button", { name: /Ámbitos/ })
  if (info.project.name.startsWith("telefono") && (await panel.getAttribute("aria-expanded")) === "false") await panel.click()
  const ambito = page.getByRole("button", { name: /Conectividad/ })
  if ((await ambito.getAttribute("aria-expanded")) === "false") await ambito.click()
  await page.getByRole("radio", { name: nombre }).check()
}

test("el mapa abre sin nada seleccionado; el estado y luego el indicador, con leyenda, fuente y fecha, y pasa axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/territorial")
  // Sin botón «Seleccionar» (C-15): el estado se toca en el mapa o se selecciona al elegir un indicador.
  await expect(page.getByRole("button", { name: /Seleccionar/ })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Límites municipales" })).toBeDisabled()
  await expect(page.getByRole("region", { name: "Leyenda" })).toHaveCount(0)
  await revisar(page)
  await seleccionarEstado(page)
  await expect(page.getByRole("button", { name: "Límites municipales" })).toHaveAttribute("aria-pressed", "true")
  await elegirIndicador(page, info, "Viviendas con internet")
  await expect(page.getByRole("button", { name: "Límites municipales" })).toHaveAttribute("aria-pressed", "true")
  const leyenda = page.getByRole("region", { name: "Leyenda" })
  await expect(leyenda.getByText("Viviendas con internet")).toBeVisible()
  await expect(leyenda.getByText(/15 de octubre de 2025/)).toBeVisible()
  await expect(page.getByText(/mapa base aún no está preparado/)).toBeHidden()
  await expect(page.getByLabel("Campaña activa")).toHaveCount(0)
  await revisar(page)
})

test("la vista de tabla dice lo mismo que el mapa y pasa axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/territorial")
  await elegirIndicador(page, info, "Viviendas con internet")
  await page.getByRole("button", { name: "Ver como tabla" }).click()
  const tabla = page.getByRole("table", { name: /Viviendas con internet/ })
  await expect(tabla.getByRole("row")).toHaveCount(3)
  await expect(tabla.getByRole("cell", { name: "Fresnillo" })).toBeVisible()
  await revisar(page)
  await page.getByRole("button", { name: "Cerrar tabla" }).click()
  await expect(tabla).toBeHidden()
})

test("el buscador lleva al municipio y el panel de ámbitos cambia el indicador", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/territorial")
  await page.getByRole("button", { name: "Buscar un municipio" }).click()
  await page.getByRole("searchbox", { name: "Municipio" }).fill("fres")
  await page.getByRole("button", { name: "Fresnillo" }).click()
  await expect(page.getByRole("dialog", { name: "Fresnillo" })).toBeVisible()
  await revisar(page)
  await page.getByRole("dialog", { name: "Fresnillo" }).getByRole("button", { name: "Cerrar" }).click()
  const peticion = page.waitForRequest(/indicador=I-091\.PCN_VPH_PC/)
  await elegirIndicador(page, info, "Viviendas con computadora")
  await peticion
  await revisar(page)
})

test("la ficha del municipio se abre desde el mapa, dice de dónde sale cada dato y pasa axe", async ({ page }) => {
  await preparar(page)
  await page.goto("/territorial")
  await page.getByRole("button", { name: "Buscar un municipio" }).click()
  await page.getByRole("searchbox", { name: "Municipio" }).fill("fres")
  await page.getByRole("button", { name: "Fresnillo" }).click()
  await page.getByRole("dialog", { name: "Fresnillo" }).getByRole("button", { name: "Ver ficha" }).click()
  const ficha = page.getByRole("region", { name: "Ficha de Fresnillo" })
  await expect(ficha.getByText("4,947.0 km²")).toBeVisible()
  const cifra = ficha.getByRole("article", { name: "Viviendas con internet" })
  await expect(cifra.getByText("(Zacatecas: 70.2 %)")).toBeVisible()
  await expect(cifra.getByRole("img")).toHaveAttribute("aria-label", /Fresnillo: 75.7 %/)
  await revisar(page)
  await cifra.getByRole("button", { name: "De dónde sale este dato" }).click()
  await expect(page.getByRole("dialog", { name: "De dónde sale este dato" }).getByText(/Términos de libre uso/)).toBeVisible()
  await revisar(page)
  await page.keyboard.press("Escape")
  await page.getByRole("button", { name: "Volver a ámbitos" }).click()
  await expect(ficha).toBeHidden()
})

test("el mapa ocupa la pantalla aunque antes se haya abierto otra pantalla que carga sus estilos (C-30)", async ({ page }, info) => {
  await preparar(page)
  await page.route("**/api/hallazgos?**", (ruta) =>
    ruta.fulfill({ json: { conteos: { borrador: 0, revisado: 0, descartado: 0, caducados: 0 }, hallazgos: [] } }),
  )
  await page.goto("/hallazgos")
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  // Sin recargar: la navegación de la SPA, como lo hace el usuario.
  if (info.project.name.startsWith("telefono")) await page.getByRole("button", { name: "Abrir menú" }).click()
  await page.getByRole("link", { name: "Inteligencia territorial" }).click()
  await expect(page).toHaveURL(/\/territorial/)
  const lienzo = page.locator(".mapa-lienzo")
  await expect(lienzo).toBeVisible()
  const caja = await lienzo.boundingBox()
  const ventana = page.viewportSize()
  expect(caja && ventana && caja.height >= ventana.height - 1, "el lienzo del mapa llena la altura").toBe(true)
})
