/**
 * Extremo a extremo del comparador (UI-05, C-44) a 390 y 1366 px: estado vacío, matriz con primera columna fija
 * (escritorio) o tarjetas por indicador (teléfono), sin desplazamiento horizontal de la página y sin violaciones
 * graves de axe (WCAG 2.2 AA). API simulada con datos sintéticos.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { preparar } from "./simulacion-territorial"

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal de la página").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

const valor = (territorio: string, v: string | null, extra: Record<string, unknown> = {}) => ({
  territorio, valor: v, presentacion: v === null ? "sin_dato" : "municipal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI", marcas: [], ...extra,
})
const COMPARACION = {
  territorios: [
    { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio" },
    { cvegeo: "32002", nombre: "Apulco", nivel: "municipio" },
    { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad" },
  ],
  filas: [
    { indicador: "I-090.PCN_VPH_INTER", nombre: "Viviendas con internet", unidad: "porcentaje", periodo: "2025", es_estatal: false,
      fuente: "INEGI", motivo: null, valores: [valor("32010", "75.7"), valor("32002", "40.1", { marcas: ["precision_baja"] }), valor("32", "70.2", { presentacion: "estatal" })] },
    { indicador: "I-091.PCN_VPH_PC", nombre: "Viviendas con computadora", unidad: "porcentaje", periodo: "2025", es_estatal: false,
      fuente: "INEGI", motivo: null, valores: [valor("32010", "31.2"), valor("32002", null), valor("32", "28.0", { presentacion: "estatal" })] },
  ],
}

async function conTerritorios(page: Page) {
  await preparar(page)
  await page.route("**/api/territorios?**", (ruta) =>
    ruta.fulfill({ json: [
      { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio", padre: "32" },
      { cvegeo: "32002", nombre: "Apulco", nivel: "municipio", padre: "32" },
      { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad", padre: null },
    ] }),
  )
  await page.route("**/api/comparar?**", (ruta) => ruta.fulfill({ json: COMPARACION }))
  await page.goto("/comparar")
}

async function agregar(page: Page, texto: string, nombre: string) {
  await page.getByRole("searchbox", { name: "Buscar un territorio" }).fill(texto)
  await page.getByRole("button", { name: new RegExp(nombre) }).click()
}

test("el estado vacío explica para qué sirve y pasa axe", async ({ page }) => {
  await conTerritorios(page)
  await expect(page.getByText(/Pon 2 a 4 municipios lado a lado/)).toBeVisible()
  await expect(page.getByRole("button", { name: "Exportar a CSV" })).toBeDisabled()
  await revisar(page)
})

test("con tres territorios compara en matriz (escritorio) o en tarjetas (teléfono), marca extremos y pasa axe", async ({ page }, info) => {
  await conTerritorios(page)
  await agregar(page, "fres", "Fresnillo")
  await agregar(page, "apu", "Apulco")
  await agregar(page, "zac", "Zacatecas")
  await expect(page.getByRole("button", { name: "Exportar a CSV" })).toBeEnabled()
  await expect(page.getByRole("button", { name: /Indicadores/ })).toContainText("2 de 2")
  const telefono = info.project.name.startsWith("telefono")
  if (telefono) {
    await expect(page.getByRole("table")).toHaveCount(0)
    const tarjeta = page.getByRole("article", { name: "Viviendas con internet" })
    await expect(tarjeta.getByText("Fresnillo")).toBeVisible()
    await expect(tarjeta.getByText("Más alto")).toBeVisible()
    await expect(tarjeta.getByText("Más bajo")).toBeVisible()
  } else {
    const caja = page.getByRole("region", { name: /Matriz de comparación/ })
    await expect(caja).toBeVisible()
    await expect(caja.getByRole("columnheader", { name: /A: Fresnillo/ })).toBeVisible()
    await expect(caja.getByRole("rowheader", { name: /Viviendas con internet/ })).toContainText("Fuente: INEGI")
    await expect(caja.getByText("Más alto")).toHaveCount(2)
    await expect(caja.getByText("Más bajo")).toHaveCount(2)
    await expect(caja.getByText("Sin dato municipal")).toBeVisible()
  }
  await revisar(page)
})

test("el selector de indicadores filtra por texto y cambia el conteo", async ({ page }) => {
  await conTerritorios(page)
  await page.getByRole("button", { name: /Indicadores/ }).click()
  await page.getByRole("searchbox", { name: "Buscar un indicador" }).fill("computadora")
  await expect(page.getByRole("checkbox")).toHaveCount(1)
  await page.getByRole("button", { name: /Ninguno de Conectividad/ }).click()
  await expect(page.getByRole("button", { name: /Indicadores/ })).toContainText("1 de 2")
  await revisar(page)
})
