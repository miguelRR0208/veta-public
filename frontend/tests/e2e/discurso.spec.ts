/**
 * Extremo a extremo de «Lo que se dice», «Visitas» y el visor de evidencia (UI-04, E2) sobre la SPA compilada,
 * a 390 y 1366 px. API simulada con datos sintéticos. Criterios: sin desplazamiento horizontal y sin
 * violaciones graves de axe (WCAG 2.2 AA), con el panel lateral abierto y cerrado.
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

async function abrirFicha(page: Page) {
  await preparar(page)
  await page.goto("/territorial")
  await page.getByRole("button", { name: "Buscar un municipio" }).click()
  await page.getByRole("searchbox", { name: "Municipio" }).fill("fres")
  await page.getByRole("button", { name: "Fresnillo" }).click()
  await page.getByRole("dialog", { name: "Fresnillo" }).getByRole("button", { name: "Ver ficha" }).click()
  return page.getByRole("region", { name: "Ficha de Fresnillo" })
}

test("«Lo que se dice» cuenta las menciones, marca el medio propio y pasa axe", async ({ page }) => {
  const ficha = await abrirFicha(page)
  await ficha.getByRole("tab", { name: "Lo que se dice" }).click()
  await expect(ficha.getByText(/mencionan a Fresnillo/)).toBeVisible()
  await expect(ficha.getByText(/no es una encuesta/)).toBeVisible()
  const propia = ficha.getByRole("article", { name: "Afirmación de Actor A" }).first()
  await expect(propia.getByText(/Medio propio/)).toBeVisible()
  await revisar(page)
})

test("el visor abre la afirmación en su párrafo, con el fragmento citado marcado, y pasa axe", async ({ page }) => {
  const ficha = await abrirFicha(page)
  await ficha.getByRole("tab", { name: "Lo que se dice" }).click()
  await ficha.getByRole("article", { name: "Afirmación de Actor A" }).nth(1).getByRole("button", { name: "Ver evidencia" }).click()
  const visor = page.getByRole("dialog", { name: "lote_001-001" })
  await expect(visor.getByText("Fragmento citado")).toBeVisible()
  await expect(visor.getByText("El agua es un derecho y hay que cuidarla.")).toBeVisible()
  await expect(visor.getByRole("link", { name: "Abrir el original" })).toBeVisible()
  await revisar(page)
  await page.keyboard.press("Escape")
  await expect(visor).toBeHidden()
  await expect(ficha.getByRole("tab", { name: "Lo que se dice" })).toBeVisible()
})

test("«Visitas» rotula la fecha de la nota y abre la evidencia del evento; pasa axe", async ({ page }) => {
  const ficha = await abrirFicha(page)
  await ficha.getByRole("tab", { name: "Visitas" }).click()
  await expect(ficha.getByText(/2 visitas registradas/)).toBeVisible()
  const publicada = ficha.getByRole("article", { name: /Visita de Actor A, 12 de octubre de 2026/ })
  await expect(publicada.getByText("Fecha de publicación de la nota")).toBeVisible()
  await expect(publicada.getByText(/Medio propio/)).toBeVisible()
  await revisar(page)
  await publicada.getByRole("button", { name: "Ver evidencia" }).click()
  const visor = page.getByRole("dialog", { name: "ev-0002" })
  await expect(visor.getByText("Un evento se respalda con el documento completo; no hay un párrafo específico.")).toBeVisible()
  await revisar(page)
})
