/**
 * Extremo a extremo del armazón (E0) sobre la SPA compilada, a 390 y 1366 px (proyectos de Playwright).
 * La API se simula; las direcciones de la SPA reciben index.html, como hace Django en producción.
 * Criterios: sin desplazamiento horizontal y sin violaciones graves de axe (WCAG 2.2 AA).
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }
const B = { id: 2, nombre: "Campaña B", cargo: "ayuntamiento", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }
const USUARIO = { id: 7, nombre_usuario: "operador" }

async function prepararPagina(page: Page, campanaActiva: typeof A | null) {
  const indice = await (await page.request.get("/static/spa/index.html")).text()
  await page.route(/^http:\/\/127\.0\.0\.1:4173\/(?!static\/|api\/)/, (ruta) =>
    ruta.request().resourceType() === "document"
      ? ruta.fulfill({ body: indice, contentType: "text/html; charset=utf-8" })
      : ruta.continue(),
  )
  let activa = campanaActiva
  await page.route("**/api/sesion", (ruta) =>
    ruta.fulfill({ json: { usuario: USUARIO, campana_activa: activa, campanas: [A, B] } }),
  )
  await page.route("**/api/sesion/campana-activa", async (ruta) => {
    const { campana_id } = ruta.request().postDataJSON() as { campana_id: number }
    activa = [A, B].find((c) => c.id === campana_id) ?? null
    await ruta.fulfill({ json: { usuario: USUARIO, campana_activa: activa, campanas: [A, B] } })
  })
}

async function revisarPagina(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

test("panorama con campaña activa: se ve la campaña y pasa axe", async ({ page }) => {
  await prepararPagina(page, A)
  await page.goto("/")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Panorama general")
  await expect(page.getByLabel("Campaña activa")).toHaveValue("1")
  await revisarPagina(page)
})

test("el título va en la barra superior, a la altura de la campaña, y es el único h1", async ({ page }) => {
  await prepararPagina(page, A)
  await page.goto("/gira")
  const barra = page.getByRole("banner")
  await expect(barra.getByRole("heading", { level: 1 })).toHaveText("Gira y cobertura")
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1)
  await expect(page.getByText(/^UI-\d+/)).toHaveCount(0)
  const titulo = await barra.getByRole("heading", { level: 1 }).boundingBox()
  const campana = await page.getByLabel("Campaña activa").boundingBox()
  if ((page.viewportSize()?.width ?? 0) > 820) {
    // En el escritorio comparten renglón: sus centros verticales coinciden.
    const centro = (c: { y: number; height: number } | null) => (c ? c.y + c.height / 2 : -1)
    expect(Math.abs(centro(titulo) - centro(campana))).toBeLessThanOrEqual(2)
  }
  await revisarPagina(page)
})

test("la barra lateral se pliega a iconos, se despliega y recuerda la preferencia", async ({ page }, info) => {
  test.skip(info.project.name.startsWith("telefono"), "En el teléfono la navegación es el menú en diálogo")
  await prepararPagina(page, A)
  await page.goto("/")
  const boton = page.getByRole("button", { name: "Barra de navegación" })
  const lateral = page.locator("#barra-lateral")
  const enlace = lateral.getByRole("link", { name: "Hallazgos" })
  await expect(boton).toHaveAttribute("aria-expanded", "true")
  await expect(boton).toHaveAttribute("aria-controls", "barra-lateral")
  const ancha = (await lateral.boundingBox())?.width ?? 0

  await boton.click()
  await expect(boton).toHaveAttribute("aria-expanded", "false")
  const angosta = (await lateral.boundingBox())?.width ?? 0
  expect(angosta).toBeLessThan(ancha / 2)
  // Plegada sigue siendo navegable: cada enlace conserva su nombre y una zona de toque de 44 px.
  const caja = await enlace.boundingBox()
  expect(caja?.height ?? 0).toBeGreaterThanOrEqual(44)
  expect(caja?.width ?? 0).toBeGreaterThanOrEqual(44)
  await revisarPagina(page)

  await page.reload()
  await expect(page.getByRole("button", { name: "Barra de navegación" })).toHaveAttribute("aria-expanded", "false")
  await enlace.click()
  await expect(page).toHaveURL(/\/hallazgos$/)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Hallazgos")

  // Con el teclado: Enter la despliega otra vez.
  await boton.focus()
  await page.keyboard.press("Enter")
  await expect(boton).toHaveAttribute("aria-expanded", "true")
  expect((await lateral.boundingBox())?.width ?? 0).toBe(ancha)
  await revisarPagina(page)
})

test("sin campaña activa lo avisa, se elige una y pasa axe", async ({ page }) => {
  await prepararPagina(page, null)
  // Una pantalla que todavía es marcador dentro del armazón (/electoral ya es de pantalla completa, E3).
  await page.goto("/gira")
  await expect(page.getByText("Elige una campaña activa")).toBeVisible()
  await revisarPagina(page)
  await page.getByLabel("Campaña activa").selectOption("2")
  await expect(page.getByLabel("Campaña activa")).toHaveValue("2")
  await expect(page.getByText("Elige una campaña activa")).toBeHidden()
})

test("la navegación lleva a cada pantalla, también desde el menú del teléfono", async ({ page }, info) => {
  await prepararPagina(page, A)
  await page.goto("/")
  const esTelefono = info.project.name.startsWith("telefono")
  if (esTelefono) {
    await expect(page.getByRole("navigation", { name: "Navegación principal" })).toBeHidden()
    await page.getByRole("button", { name: "Abrir menú" }).click()
    const menu = page.getByRole("dialog", { name: "Menú" })
    await expect(menu).toBeVisible()
    await revisarPagina(page)
    await menu.getByRole("link", { name: "Gira y cobertura" }).click()
    await expect(menu).toBeHidden()
  } else {
    await expect(page.getByRole("button", { name: "Abrir menú" })).toBeHidden()
    await page.getByRole("navigation", { name: "Navegación principal" }).getByRole("link", { name: "Gira y cobertura" }).click()
  }
  await expect(page).toHaveURL(/\/gira$/)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Gira y cobertura")
  await page.goBack()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Panorama general")
})
