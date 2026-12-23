/**
 * Extremo a extremo del tablero de Panorama (dic 2026), sobre la SPA compilada a 390 y 1366 px con la API simulada.
 * Criterios: nada se dibuja hasta pulsar «Ver gráficas»; las gráficas pintan su lienzo; sin desplazamiento
 * horizontal de la página y sin violaciones graves de axe (WCAG 2.2 AA, incluido `target-size`). En el teléfono el
 * panel de indicadores es un cajón.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { preparar } from "./simulacion-territorial"

const SERIE = {
  metodologia_version: "EIC-2025",
  periodos_omitidos: 0,
  puntos: [
    { periodo: "2015", valor: "41.0", valor_estatal: "38.5" },
    { periodo: "2020", valor: "60.2", valor_estatal: "55.0" },
    { periodo: "2025", valor: "75.7", valor_estatal: "70.2" },
  ],
}
const INDICADOR = { clave: "I-090.PCN_VPH_INTER", nombre: "Viviendas con internet", unidad: "porcentaje", ambito: "conectividad", tema: "internet", tema_nombre: "Internet" }
const MUNICIPIOS = Array.from({ length: 58 }, (_, i) => ({ cvegeo: `320${String(i + 1).padStart(2, "0")}`, nombre: i === 9 ? "Fresnillo" : `Municipio ${i + 1}` }))

async function prepararTablero(page: Page) {
  await preparar(page)
  await page.route("**/api/tablero/municipios", (ruta) => ruta.fulfill({ json: MUNICIPIOS }))
  await page.route("**/api/tablero/indicadores", (ruta) => ruta.fulfill({ json: [INDICADOR.clave, "I-091.PCN_VPH_PC"] }))
  await page.route("**/api/tablero/series/**", (ruta) => ruta.fulfill({ json: [{ indicador: INDICADOR, fuente: "INEGI", fecha_corte: "2025-10-15", serie: SERIE }] }))
  await page.route("**/api/tablero/indicador/**", (ruta) =>
    ruta.fulfill({
      json: {
        indicador: INDICADOR,
        periodo: "2025",
        valor_estatal: "70.2",
        fuente: "INEGI",
        fecha_corte: "2025-10-15",
        metodologia_version: "EIC-2025",
        marcas: {},
        serie_estatal: SERIE,
        municipios: MUNICIPIOS.map((m, i) => ({
          ...m,
          valor: String(30 + ((i * 37) % 55)),
          lugar_estatal: i + 1,
          total_lugares: 58,
          cv: null,
          marcas: [],
          serie: { ...SERIE, puntos: SERIE.puntos.map((p, k) => ({ ...p, valor: String(20 + ((i * 7 + k * 11) % 60)) })) },
        })),
      },
    }),
  )
  await page.route("**/api/comparar?**", (ruta) =>
    ruta.fulfill({
      json: {
        territorios: [
          { cvegeo: "32010", nombre: "Fresnillo", nivel: "municipio" },
          { cvegeo: "32", nombre: "Zacatecas", nivel: "entidad" },
        ],
        filas: [
          {
            indicador: INDICADOR.clave,
            nombre: INDICADOR.nombre,
            unidad: "porcentaje",
            periodo: "2025",
            es_estatal: false,
            fuente: "INEGI",
            motivo: null,
            valores: [
              { territorio: "32010", valor: "75.7", presentacion: "municipal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI", marcas: [] },
              { territorio: "32", valor: "70.2", presentacion: "municipal", motivo: null, fecha_corte: "2025-10-15", fuente: "INEGI", marcas: [] },
            ],
          },
        ],
      },
    }),
  )
}

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).include("#tablero").withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

test("tablero, un municipio: nada se dibuja hasta pulsar «Ver gráficas»; luego evolución, franja y «Ver los 58»", async ({ page }) => {
  await prepararTablero(page)
  await page.goto("/")
  const tablero = page.locator("#tablero")
  await tablero.scrollIntoViewIfNeeded()
  const previa = tablero.getByRole("region", { name: "Lo que se va a dibujar" })
  await expect(previa).toBeVisible()
  await expect(tablero.locator("canvas")).toHaveCount(0)
  await revisar(page)
  await previa.getByRole("button", { name: /Ver gráficas/ }).click()
  const tarjeta = tablero.getByRole("article", { name: "Viviendas con internet" })
  await tarjeta.scrollIntoViewIfNeeded()
  await expect(tarjeta.getByRole("img", { name: /Gráfica de líneas/ }).locator("canvas")).toBeVisible()
  await expect(tablero.getByText("Los demás municipios")).toBeVisible()
  await tarjeta.getByRole("button", { name: "Entre los 58" }).click()
  await expect(tarjeta.getByRole("img", { name: /^Fresnillo: / })).toBeVisible()
  await revisar(page)
  await tarjeta.getByRole("button", { name: "Ver los 58" }).click()
  await expect(tablero.getByRole("button", { name: "Todos los municipios por indicador" })).toHaveAttribute("aria-pressed", "true")
  await expect(tablero.getByRole("img", { name: /Gráfica de barras horizontales/ }).locator("canvas")).toBeVisible()
})

test("tablero, todos los municipios: barras de los 58 y mosaico, y pasa axe", async ({ page }) => {
  await prepararTablero(page)
  await page.goto("/")
  const tablero = page.locator("#tablero")
  await tablero.scrollIntoViewIfNeeded()
  await tablero.getByRole("button", { name: "Todos los municipios por indicador" }).click()
  const barras = tablero.getByRole("img", { name: /Gráfica de barras horizontales/ })
  await barras.scrollIntoViewIfNeeded()
  await expect(barras.locator("canvas")).toBeVisible()
  await revisar(page)
  await tablero.getByRole("button", { name: "Mosaico" }).click()
  await expect(tablero.getByRole("button", { name: /Pulsa para resaltarlo/ })).toHaveCount(58)
  await revisar(page)
})

test("tablero, comparar: Fresnillo contra el estado y pasa axe", async ({ page }) => {
  await prepararTablero(page)
  await page.goto("/")
  const tablero = page.locator("#tablero")
  await tablero.scrollIntoViewIfNeeded()
  await tablero.getByRole("button", { name: "Comparar municipios" }).click()
  await tablero.getByRole("region", { name: "Lo que se va a dibujar" }).getByRole("button", { name: /Ver gráficas/ }).click()
  const tarjeta = tablero.getByRole("article", { name: "Viviendas con internet" })
  await tarjeta.scrollIntoViewIfNeeded()
  await expect(tarjeta.getByRole("img", { name: /Gráfica de barras/ }).locator("canvas")).toBeVisible()
  await expect(tarjeta.getByText("Más alto que el estado")).toBeVisible()
  await revisar(page)
})

test("tablero en el teléfono: el panel es un cajón que se abre y se cierra con Escape", async ({ page }, info) => {
  test.skip(!info.project.name.startsWith("telefono"), "solo en el teléfono")
  await prepararTablero(page)
  await page.goto("/")
  const tablero = page.locator("#tablero")
  await tablero.scrollIntoViewIfNeeded()
  const abrir = tablero.getByRole("button", { name: /^Indicadores \(\d+\)$/ })
  await abrir.click()
  const panel = tablero.getByRole("complementary", { name: "Indicadores" })
  await expect(panel.getByRole("searchbox", { name: "Buscar indicador" })).toBeFocused()
  await revisar(page)
  await page.keyboard.press("Escape")
  await expect(panel).toBeHidden()
})
