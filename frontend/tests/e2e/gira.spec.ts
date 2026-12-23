/**
 * Extremo a extremo de E11, sesiones 4 y 5: UI-07 «Gira y cobertura», la línea de cobertura de la ficha (UI-04) y
 * UI-14 «Dolor y demanda», sobre
 * la SPA compilada, a 390 y 1366 px. API simulada con los datos sintéticos de `tests/datos-gira.ts`. Criterios: sin
 * desplazamiento horizontal de la página (la tabla se desplaza dentro de su caja; en el teléfono, tarjetas) y sin
 * violaciones graves de axe (WCAG 2.2 AA, incluido `target-size`).
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { responderGira } from "../datos-gira"
import { VOLUMEN } from "../datos-volumen"
import { preparar } from "./simulacion-territorial"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa", candidato: "actor_a" }
const USUARIO = { id: 7, nombre_usuario: "operador" }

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

async function prepararGira(page: Page) {
  await preparar(page)
  await page.route("**/api/sesion", (ruta) => ruta.fulfill({ json: { usuario: USUARIO, campana_activa: A, campanas: [A] } }))
  const responder = (ruta: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const json = responderGira(new URL(ruta.request().url()))
    return json === null ? ruta.fulfill({ status: 404, json: {} }) : ruta.fulfill({ json })
  }
  await page.route("**/api/gira/**", responder)
  await page.route("**/api/captura/opciones", responder)
  await page.route("**/api/demanda?**", responder)
  await page.route("**/api/entorno/volumen", (ruta) => ruta.fulfill({ json: VOLUMEN }))
}

test("UI-07: prioritarios, cobertura y visitas pasan axe; «Ver en el mapa» abre la capa", async ({ page }, info) => {
  const telefono = info.project.name.startsWith("telefono")
  await prepararGira(page)
  await page.goto("/gira")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Gira y cobertura")
  await expect(page.getByText(/no es la agenda de nadie/)).toBeVisible()
  await expect(page.getByRole("region", { name: "Prioritarios que no ha visitado" }).getByText(/hace 134 días/)).toBeVisible()
  const bloque = page.getByRole("region", { name: "¿Cómo va la cobertura de los municipios?" })
  if (telefono) {
    await expect(bloque.getByRole("article", { name: "Cobertura de Fresnillo" })).toBeVisible()
    await expect(bloque.getByRole("table")).toHaveCount(0)
  } else {
    await expect(bloque.getByRole("table")).toBeVisible()
    await bloque.getByRole("button", { name: "Mostrar los 9 tipos de mención" }).click()
    await expect(bloque.getByRole("columnheader", { name: "Dato citado" })).toBeVisible()
  }
  await bloque.getByRole("button", { name: /Atendido/ }).click()
  await expect(bloque.getByRole("button", { name: /Atendido/ })).toHaveAttribute("aria-pressed", "true")
  await bloque.getByRole("button", { name: /Atendido/ }).click()
  await expect(page.getByRole("region", { name: "Visitas" }).getByText("Visitas publicadas")).toBeVisible()
  await revisar(page)

  await page.getByRole("group", { name: "Actor" }).getByRole("button", { name: /Actor B/ }).click()
  await expect(page.getByText("No hay visitas publicadas en el periodo.")).toBeVisible()
  await revisar(page)

  await page.getByRole("link", { name: "Ver en el mapa" }).click()
  await expect(page).toHaveURL(/\/territorial\?capa=cobertura&actor=actor_b$/)
  await expect(page.getByRole("radio", { name: "Cobertura" })).toBeChecked()
})

test("UI-04: la pestaña «Visitas» lleva la clase de cobertura del candidato y pasa axe", async ({ page }) => {
  await prepararGira(page)
  await page.goto("/territorial")
  await page.getByRole("button", { name: "Buscar un municipio" }).click()
  await page.getByRole("searchbox", { name: "Municipio" }).fill("fres")
  await page.getByRole("button", { name: "Fresnillo" }).click()
  await page.getByRole("dialog", { name: "Fresnillo" }).getByRole("button", { name: "Ver ficha" }).click()
  const ficha = page.getByRole("region", { name: "Ficha de Fresnillo" })
  await ficha.getByRole("tab", { name: "Visitas" }).click()
  await expect(ficha.getByText(/Cobertura de/)).toContainText("Solo de palabra")
  await expect(ficha.getByText(/Cobertura de/)).toContainText("última visita hace 134 días")
  await revisar(page)
})

test("UI-14: problemas por asunto, filtros, resumen, cruce, redes y «Ver en el mapa» pasan axe", async ({ page }, info) => {
  const telefono = info.project.name.startsWith("telefono")
  await prepararGira(page)
  await page.goto("/demanda")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dolor y demanda")
  await expect(page.getByText(/Que un municipio no tenga señales no significa que no tenga problemas/)).toBeVisible()
  const problemas = page.getByRole("region", { name: "Los problemas que más se repiten" })
  if (telefono) {
    // En el teléfono, tarjetas en lugar de la tabla.
    await expect(problemas.getByRole("article", { name: "falta de agua en las colonias" })).toBeVisible()
    await expect(problemas.getByRole("table")).toHaveCount(0)
  } else {
    await expect(problemas.getByRole("table").getByRole("row").nth(1)).toContainText("falta de agua en las colonias")
  }
  await expect(problemas.getByText("Persistente").first()).toBeVisible()
  await problemas.getByRole("button", { name: /Ver más/ }).click()
  const resumen = page.getByRole("region", { name: "Lo más reportado en cada municipio" })
  await expect(resumen.getByText(/^En Fresnillo lo más reportado/)).toBeVisible()
  await resumen.getByText("2 municipios sin cobertura").click()
  await expect(resumen.getByText("Apozol, Nochistlán de Mejía")).toBeVisible()
  const cruce = page.getByRole("region", { name: "Cruce con indicadores" })
  await expect(cruce.getByRole("list").getByText("Coinciden", { exact: true })).toBeVisible()
  await cruce.getByText(/Ver todos los municipios/).click()
  await expect(cruce.getByRole("table")).toBeVisible()
  const redes = page.getByRole("region", { name: "Lo que dice la gente en redes" })
  await expect(redes.getByRole("note")).toContainText("no cuánta gente lo piensa")
  await expect(redes.getByText("Gobierno del estado")).toBeVisible()
  const notas = page.getByRole("region", { name: "Notas por tema y municipio", exact: true })
  await expect(notas.getByRole("note")).toContainText("Conteo automático de notas, no es una encuesta")
  await revisar(page)

  await page.getByRole("group", { name: "Quién lo dice" }).getByRole("button", { name: "Organizaciones" }).click()
  await page.getByRole("group", { name: "Fuente" }).getByRole("button", { name: "Prensa" }).click()
  await expect(page.getByRole("region", { name: "Lo que dice la gente en redes" })).toHaveCount(0)
  await expect(problemas.getByText("robo de ganado").first()).toBeVisible()
  await revisar(page)
  await page.getByRole("link", { name: "Ver en el mapa" }).click()
  await expect(page).toHaveURL(/\/territorial\?capa=demanda&tema=agua$/)
  await expect(page.getByRole("radio", { name: "Lo que se pide" })).toBeChecked()
})
