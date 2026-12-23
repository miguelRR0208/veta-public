/**
 * Extremo a extremo de la vista de impresión (`imprimir.html`, E5, sesión 3) sobre la SPA compilada, a 390 y
 * 1366 px. Los datos se inyectan como lo hace el exportador. Criterios: se lee a 390 px sin acercar (sin
 * desplazamiento horizontal y ningún texto de menos de 12 px), sin violaciones graves de axe, y avisa que
 * terminó de dibujar (`body[data-listo="si"]`), que es lo que espera el exportador.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test } from "@playwright/test"

const MARCA = "USO INTERNO · Campaña A · 5 de noviembre de 2026"
const LARGA =
  "En el municipio la proporción de viviendas con internet es de 75.7 %, la más alta del estado, y subió 27.6 puntos desde 2020."

const RESUMEN = {
  tipo: "resumen_municipal",
  titulo: "Resumen municipal · Fresnillo",
  formato: "png",
  encabezado: { campana: "Campaña A", fecha: "2026-11-05", fecha_texto: "5 de noviembre de 2026", marca: MARCA, destinatario: "Equipo de gira" },
  fuentes: ["INEGI · Encuesta Intercensal 2025 · corte 15 de marzo de 2025", "Medio: El Sol de Zacatecas"],
  estimado: true,
  municipio: { cvegeo: "32010", nombre: "Fresnillo", cabecera: "Fresnillo" },
  basicos: {
    poblacion: { indicador: "Población total", valor: "240532", unidad: "personas", periodo: "2025" },
    superficie_km2: "4947.6",
    localidades: 311,
  },
  destacados: Array.from({ length: 5 }, (_, i) => ({ indicador: `Indicador ${i}`, regla: "extremo_alto", explicacion: LARGA, marcas: ["estimado"] })),
  destacados_mas: 2,
  citables: Array.from({ length: 6 }, (_, i) => ({ tema: `Tema ${i}`, frase: LARGA })),
  citables_mas: 0,
  hallazgos: Array.from({ length: 4 }, (_, i) => ({
    hallazgo_id: `r-${i}`,
    oracion: LARGA,
    tipo: "Extremo en el estado",
    confianza: "alta",
    caducidad: "2027-05-04",
    marcas: [],
    citas: [`El Sol de Zacatecas · publicada el 3 de octubre de 2026 · §${i}`],
    citas_mas: 1,
  })),
  hallazgos_mas: 3,
  electoral: {
    eleccion: "Ayuntamiento 2024",
    ganador: "PRI",
    porcentaje_ganador: "0.412",
    segmento: "disputa",
    porcentaje_campana: "0.399",
    estimado: true,
    incompleto: false,
  },
}

test("el resumen municipal se lee sin acercar y pasa axe", async ({ page }) => {
  await page.addInitScript((datos) => {
    ;(window as unknown as { __VETA_IMPRESION__: unknown }).__VETA_IMPRESION__ = datos
  }, RESUMEN)
  await page.goto("/static/spa/imprimir.html")
  await expect(page.locator("body")).toHaveAttribute("data-listo", "si")
  await expect(page.getByText(MARCA)).toHaveCount(2)

  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const menores = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>(".imp *")]
      .filter((e) => [...e.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && n.textContent?.trim()))
      .map((e) => Number.parseFloat(getComputedStyle(e).fontSize))
      .filter((tamano) => tamano < 12),
  )
  expect(menores, "ningún texto de menos de 12 px").toEqual([])

  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
})

test("sin datos lo dice y avisa que terminó", async ({ page }) => {
  await page.goto("/static/spa/imprimir.html")
  await expect(page.getByRole("alert")).toHaveText("No llegaron los datos del entregable.")
  await expect(page.locator("body")).toHaveAttribute("data-listo", "si")
})
