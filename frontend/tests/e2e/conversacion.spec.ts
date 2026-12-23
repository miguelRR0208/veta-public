/**
 * Extremo a extremo de E9, sesión 5: UI-08 (conversación por actor y de toda la conversación) y UI-01 (panorama),
 * sobre la SPA compilada, a 390 y 1366 px. API simulada con los datos sintéticos de `tests/datos-conversacion.ts`.
 * Criterios: sin desplazamiento horizontal de la página (las tablas se desplazan dentro de su caja) y sin
 * violaciones graves de axe (WCAG 2.2 AA, incluido `target-size`).
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { ACTIVIDAD, ALERTAS, bandeja, CATALOGO, LECTURA, MARCAS, menciones, NARRATIVAS, OPCIONES_ENCUESTA, percepcion, PROPUESTAS, RIVAL, TEMAS } from "../datos-conversacion"
import { VOLUMEN } from "../datos-volumen"
import { preparar } from "./simulacion-territorial"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa", candidato: "actor_a" }
const USUARIO = { id: 7, nombre_usuario: "operador" }

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

async function prepararE9(page: Page) {
  await preparar(page)
  await page.route("**/api/sesion", (ruta) => ruta.fulfill({ json: { usuario: USUARIO, campana_activa: A, campanas: [A] } }))
  await page.route("**/api/encuestas/captura/opciones", (ruta) => ruta.fulfill({ json: OPCIONES_ENCUESTA }))
  await page.route("**/api/captura/opciones", (ruta) => ruta.fulfill({ json: CATALOGO }))
  await page.route("**/api/hallazgos?**", (ruta) => ruta.fulfill({ json: bandeja(new Date()) }))
  await page.route("**/api/entorno/**", (ruta) => {
    const url = new URL(ruta.request().url())
    const respuestas: Record<string, unknown> = {
      "/api/entorno/menciones": menciones(url.searchParams.get("actor") ?? "", url.searchParams.get("municipio")),
      "/api/entorno/alertas": ALERTAS,
      "/api/entorno/temas": TEMAS,
      "/api/entorno/narrativas": NARRATIVAS,
      "/api/entorno/propuestas/actor_a": PROPUESTAS,
      "/api/entorno/rivales/actor_b": RIVAL,
      "/api/entorno/actividad/actor_b": ACTIVIDAD,
      "/api/entorno/volumen": VOLUMEN,
      "/api/entorno/percepcion": percepcion(url.searchParams.get("sobre")),
      "/api/entorno/marcas": MARCAS,
      "/api/entorno/lectura": LECTURA,
    }
    const json = respuestas[url.pathname]
    return json ? ruta.fulfill({ json }) : ruta.fulfill({ status: 404, json: {} })
  })
  await page.route("**/api/consistencia/**", (ruta) => ruta.fulfill({ json: { actor: "actor_a", nombre: "Actor A", por_estado: {}, cifras: [], citas: {} } }))
  await page.route("**/api/trayectoria/**", (ruta) =>
    ruta.fulfill({ json: { actor: "actor_a", nombre: "Actor A", por_tipo: {}, por_autoria: {}, por_tema: {}, por_tema_palabras: {}, nombres_temas: {}, registros: [] } }),
  )
}

test("por actor: lo que se dice, propuestas y la ficha del rival pasan axe", async ({ page }) => {
  await prepararE9(page)
  await page.goto("/entorno")
  await expect(page.getByRole("heading", { name: "Lo que dicen de Actor A" })).toBeVisible()
  await revisar(page)
  await page.getByRole("tab", { name: "Propuestas" }).click()
  await expect(page.getByText("Riego sintético", { exact: true })).toBeVisible()
  await revisar(page)
  await page.getByRole("tab", { name: "Flancos" }).click()
  await expect(page.getByRole("heading", { name: /Lo que dicen en contra/ })).toBeVisible()
  await revisar(page)
  await page.getByRole("tab", { name: "Trayectoria" }).click()
  await expect(page.getByText("Ningún registro en esas fechas.")).toBeVisible()
  await revisar(page)
  await page.getByRole("group", { name: "Contendientes: elige uno" }).getByRole("button", { name: "Actor B" }).click()
  await page.getByRole("tab", { name: "Ficha del rival" }).click()
  await expect(page.getByRole("heading", { name: "Tema por tema frente a Actor A" })).toBeVisible()
  await revisar(page)
})

test("modo lectura: frases, flancos y rivales en una columna, sin desbordar, y pasa axe", async ({ page }) => {
  await prepararE9(page)
  await page.goto("/entorno?modo=lectura")
  await expect(page.getByRole("heading", { name: "Lo que se movió, en sus palabras" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Lo que te pueden reclamar" })).toBeVisible()
  await revisar(page)
})

test("toda la conversación: percepción, alertas, temas y narrativas pasan axe", async ({ page }) => {
  await prepararE9(page)
  await page.goto("/entorno?vista=conversacion&seccion=percepcion")
  await page.locator(".ento-divergente").getByRole("button", { name: /^Actor A/ }).click()
  await expect(page.getByRole("heading", { name: "Lo que se dice de Actor A" })).toBeVisible()
  await revisar(page)
  await page.goto("/entorno?vista=conversacion&seccion=alertas")
  await expect(page.getByRole("heading", { name: "Lo que se disparó esta semana" })).toBeVisible()
  await revisar(page)
  await page.getByRole("tab", { name: "Temas" }).click()
  await page.getByText("Ver los valores").click()
  await expect(page.getByRole("table", { name: /por tema y contendiente/ })).toBeVisible()
  await revisar(page)
  await page.getByRole("tab", { name: "Narrativas" }).click()
  await expect(page.getByText("Más pozos", { exact: true })).toBeVisible()
  await revisar(page)
})

test("C-38: la pestaña «Volumen» lleva el rótulo, los picos y las tablas, y pasa axe", async ({ page }) => {
  await prepararE9(page)
  await page.goto("/entorno?vista=conversacion&seccion=volumen")
  await expect(page.getByRole("heading", { name: `Picos de volumen (${VOLUMEN.picos.length})` })).toBeVisible()
  await expect(page.getByRole("note").filter({ hasText: "Conteo automático de notas, no es una encuesta" })).toContainText("Corte: última nota encontrada el")
  await expect(page.getByRole("table", { name: /Notas por semana, por actor/ }).getByRole("row", { name: /^Actor A/ })).toContainText("Pico")
  await revisar(page)
  await page.getByRole("button", { name: "Por tema" }).click()
  await page.getByRole("button", { name: `Mostrar los ${VOLUMEN.por_tema.length}` }).click()
  await expect(page.getByRole("table", { name: /Notas por semana, por tema/ }).getByRole("row")).toHaveCount(VOLUMEN.por_tema.length + 2)
  await expect(page.getByRole("table", { name: /Notas por medio/ }).getByRole("row", { name: /Medio P/ })).toContainText("Medio propio")
  await revisar(page)
})

test("panorama: requiere tu atención y accesos directos pasan axe", async ({ page }) => {
  await prepararE9(page)
  await page.goto("/")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Panorama general")
  await expect(page.getByRole("link", { name: `${ALERTAS.alertas.length} alertas esta semana` })).toBeVisible()
  await expect(page.getByText("Hallazgo sintético que caduca pronto.")).toBeVisible()
  const notas = page.getByRole("region", { name: "Notas de la semana" })
  await expect(notas).toContainText(`${VOLUMEN.ultima_cerrada.notas} notas (2 de medio propio) nuevas; el tema con más notas fue «Agua»`)
  await expect(notas.getByRole("note")).toContainText("Conteo automático de notas, no es una encuesta")
  await revisar(page)
  await expect(notas.getByRole("link", { name: "Ver el volumen de notas" })).toHaveAttribute("href", "/entorno?vista=conversacion&seccion=volumen")
  await page.getByRole("link", { name: "Ver todas las alertas" }).click()
  await expect(page).toHaveURL(/\/entorno\?vista=conversacion&seccion=alertas$/)
  await expect(page.getByRole("heading", { name: "Lo que se disparó esta semana" })).toBeVisible()
})
