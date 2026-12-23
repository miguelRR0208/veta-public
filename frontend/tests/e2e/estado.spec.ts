/**
 * Extremo a extremo de «Mi estado» (UI-15, E13 sesión 2) sobre la SPA compilada, a 390 y 1366 px. API simulada con
 * los datos sintéticos de `tests/datos-estado.ts`. Criterios: sin desplazamiento horizontal, sin violaciones graves de
 * axe (WCAG 2.2 AA, incluido `target-size`; el índice fijo no tapa controles), una petición por sección, un tema
 * cerrado no pide datos y la página no brinca al llegar una sección.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { responderEstado } from "../datos-estado"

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

async function preparar(page: Page, { campana = A as typeof A | null, esperaSeccion = 0 } = {}): Promise<string[]> {
  const pedidas: string[] = []
  // Las direcciones de la SPA reciben index.html, como hace Django en producción.
  const spa = await (await page.request.get("/static/spa/index.html")).text()
  await page.route(/^http:\/\/127\.0\.0\.1:4173\/(?!static\/|api\/)/, (ruta) =>
    ruta.request().resourceType() === "document" ? ruta.fulfill({ body: spa, contentType: "text/html; charset=utf-8" }) : ruta.continue(),
  )
  await page.route("**/api/**", (ruta) => ruta.fulfill({ status: 404, json: {} }))
  await page.route("**/api/sesion", (ruta) =>
    ruta.fulfill({ json: { usuario: USUARIO, campana_activa: campana, campanas: [A] } }),
  )
  const responder = async (ruta: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const url = new URL(ruta.request().url())
    pedidas.push(url.pathname)
    if (esperaSeccion > 0 && url.pathname.includes("/secciones/")) await new Promise((r) => setTimeout(r, esperaSeccion))
    const json = responderEstado(url)
    return json === null ? ruta.fulfill({ status: 404, json: {} }) : ruta.fulfill({ json })
  }
  await page.route("**/api/estado/**", responder)
  await page.route("**/api/mapa/municipios?**", responder)
  return pedidas
}

const secciones = (pedidas: string[]) => pedidas.filter((p) => p.includes("/secciones/"))

test("UI-15: portada, índice y tarjetas pasan axe; una petición por sección y nada por un tema cerrado", async ({ page }, info) => {
  const pedidas = await preparar(page)
  await page.goto("/estado")
  // C-39: el único h1 es el título de la barra superior; el nombre del estado de la portada es un h2.
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Mi estado")
  await expect(page.getByRole("heading", { level: 2 }).first()).toContainText("Estado Ejemplo")
  // En el teléfono la navegación vive en el menú (un diálogo): solo se comprueba en el escritorio.
  if (!info.project.name.startsWith("telefono"))
    await expect(page.getByRole("link", { name: "Mi estado" })).toHaveAttribute("aria-current", "page")
  await expect(page.getByText("Datos públicos · no dependen de la campaña")).toBeVisible()
  await expect(page.getByRole("img", { name: /Mapa de población por municipio/ }).locator("path")).toHaveCount(3)
  // La sección se pide al acercarse: en el teléfono la portada es larga y hay que bajar hasta el tema.
  await page.getByRole("region", { name: "Seguridad" }).scrollIntoViewIfNeeded()
  await expect(page.getByRole("img", { name: /Gráfica: Gráfica delitos, 2025/ }).locator("canvas")).toBeVisible()
  await expect(page.getByRole("article", { name: "Gráfica victimas" }).getByText("En espera de su fuente")).toBeVisible()
  expect(secciones(pedidas)).toEqual(["/api/estado/secciones/seguridad"])
  // Sesión 6: resumen del tema, cifra clave y lectura (a la izquierda; arriba en el teléfono) y pie con mapa y origen.
  await expect(page.getByRole("region", { name: "Seguridad" }).getByText(/Resumen de ejemplo del tema/)).toBeVisible()
  const delitos = page.getByRole("article", { name: "Gráfica delitos" })
  const lectura = delitos.getByLabel("Lectura de la gráfica")
  await expect(lectura.getByText("41.5 %")).toBeVisible()
  const cajaLectura = await lectura.boundingBox()
  const cajaGrafica = await delitos.locator(".est-lienzo").boundingBox()
  if (info.project.name.startsWith("telefono")) {
    expect((cajaLectura?.y ?? 0) + (cajaLectura?.height ?? 0), "en el teléfono la lectura va arriba").toBeLessThanOrEqual(cajaGrafica?.y ?? 0)
  } else {
    expect((cajaLectura?.x ?? 0) + (cajaLectura?.width ?? 0), "en el escritorio la lectura va a la izquierda").toBeLessThanOrEqual(cajaGrafica?.x ?? 0)
  }
  await expect(delitos.getByRole("button", { name: "De dónde sale este dato" })).toBeVisible()
  await expect(page.getByRole("article", { name: "Gráfica carpetas" }).getByRole("link", { name: /Ver en el mapa/ })).toHaveAttribute(
    "href",
    "/territorial?indicador=I-900.C",
  )
  await revisar(page)

  // Un tema sin datos se abre sin pedir nada: sus tarjetas ya dicen por qué esperan.
  const bienestar = page.getByRole("region", { name: "Bienestar" })
  await bienestar.getByRole("button", { name: "Ver gráficas" }).click()
  await expect(bienestar.getByText("La fuente está por definir.")).toBeVisible()
  // Un tema con datos pide su sección una sola vez, aunque se cierre y se vuelva a abrir.
  const poblacion = page.getByRole("region", { name: "Población" })
  await poblacion.getByRole("button", { name: "Ver gráficas" }).click()
  await expect(poblacion.getByRole("img", { name: /Gráfica: Gráfica piramide/ }).locator("canvas")).toBeVisible()
  await poblacion.getByRole("button", { name: "Contraer" }).click()
  await poblacion.getByRole("button", { name: "Ver gráficas" }).click()
  await expect(poblacion.getByRole("img", { name: /Gráfica: Gráfica piramide/ }).locator("canvas")).toBeVisible()
  expect(secciones(pedidas)).toEqual(["/api/estado/secciones/seguridad", "/api/estado/secciones/poblacion"])
  await revisar(page)
})

test("UI-15: el índice fijo sigue la lectura, lleva a cada tema y no tapa el destino", async ({ page }) => {
  await preparar(page)
  await page.goto("/estado")
  const temas = page.getByRole("navigation", { name: "Temas de Mi estado" })
  await temas.getByRole("link", { name: "Población" }).click()
  await expect(page).toHaveURL(/\/estado#poblacion$/)
  const titulo = page.getByRole("heading", { level: 2, name: "Población" })
  await expect(titulo).toBeInViewport()
  await expect(temas.getByRole("link", { name: "Población" })).toHaveAttribute("aria-current", "true")
  // El título del tema queda por debajo del índice fijo, no detrás de él.
  const indice = await page.locator(".est-indice").boundingBox()
  const destino = await titulo.boundingBox()
  expect(destino && indice && destino.y >= indice.y + indice.height).toBe(true)
  const subtemas = page.getByRole("navigation", { name: "Subtemas del tema activo" })
  await expect(subtemas.getByRole("link", { name: "Estructura" })).toBeVisible()
  await revisar(page)

  await page.getByRole("button", { name: "Ocultar" }).click()
  await expect(temas).toBeHidden()
  await expect(page.locator(".est-i-actual")).toContainText("Población")
  await revisar(page)
})

test("UI-15: la página no brinca cuando llega una sección (el esqueleto reserva el alto)", async ({ page }, info) => {
  await preparar(page, { esperaSeccion: 800 })
  await page.goto("/estado")
  const tarjeta = page.getByRole("article", { name: "Gráfica delitos" })
  await expect(page.getByRole("img", { name: /Mapa de población/ })).toBeVisible()
  await tarjeta.scrollIntoViewIfNeeded()
  await expect(tarjeta.getByRole("status")).toBeVisible()
  await page.evaluate(() => document.fonts.ready) // las tipografías ya están: no mueven el texto después
  await expect(page.getByRole("img", { name: /Mapa de población/ })).toBeVisible() // el mapa ya está: antes de medir
  const antes = await page.evaluate(() => document.documentElement.scrollHeight)
  await expect(tarjeta.getByRole("img", { name: /Gráfica:/ }).locator("canvas")).toBeVisible()
  // La barra y el pie se reservan desde el esqueleto; solo los avisos que llegan con los datos (calidad del dato,
  // ruptura de serie) agregan su texto: un renglón cada uno en el escritorio, dos o tres en el teléfono.
  const carpetas = await page.getByRole("article", { name: "Gráfica carpetas" }).locator(".est-lienzo").boundingBox()
  expect(carpetas?.height).toBe(300)
  const despues = await page.evaluate(() => document.documentElement.scrollHeight)
  // Medido en la sesión 6: toda la diferencia son los renglones de aviso del pie (calidad, preliminar, ruptura); la
  // lectura de la tarjeta se reserva desde el esqueleto y no suma nada (170 px contra 170 px en el teléfono).
  const tolerancia = info.project.name.startsWith("telefono") ? 130 : 80
  expect(Math.abs(despues - antes), "cambio de alto al cargar").toBeLessThanOrEqual(tolerancia)
})

test("UI-15: un ancla abre ese tema primero y la pantalla sirve sin campaña activa", async ({ page }) => {
  const pedidas = await preparar(page, { campana: null })
  await page.goto("/estado#poblacion-st0")
  await expect(page.getByRole("region", { name: "Población" }).getByRole("img", { name: /Gráfica: Gráfica piramide/ }).locator("canvas")).toBeVisible()
  expect(secciones(pedidas)).toEqual(["/api/estado/secciones/poblacion"])
  await expect(page.getByRole("region", { name: "Seguridad" }).getByRole("button", { name: "Ver gráficas" })).toBeVisible()
  await revisar(page)
})
