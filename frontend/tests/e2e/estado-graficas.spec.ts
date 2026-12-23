/**
 * Extremo a extremo de las gráficas de «Mi estado» (UI-15, E13 sesión 3) sobre la SPA compilada, a 390 y 1366 px.
 * API simulada con el muestrario sintético de `tests/datos-estado-tipos.ts` (una tarjeta por tipo de gráfica).
 * Criterios: cada tipo se dibuja; «Ver tabla» da los valores; el modo oscuro pasa axe y no desborda (también en el
 * teléfono) y ninguna otra pantalla cambia de color: los tokens de `:root` son los mismos antes y después.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { MUESTRAS, responderTipos } from "../datos-estado-tipos"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa", candidato: "actor_a" }
const USUARIO = { id: 7, nombre_usuario: "operador" }
const EN_HTML = new Set(["medidor", "cuadricula", "segmentos"])
const TOKENS_GLOBALES = ["--lienzo", "--tarjeta", "--tinta", "--tinta-2", "--borde", "--marca", "--grafito"]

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

async function preparar(page: Page) {
  const spa = await (await page.request.get("/static/spa/index.html")).text()
  await page.route(/^http:\/\/127\.0\.0\.1:4173\/(?!static\/|api\/)/, (ruta) =>
    ruta.request().resourceType() === "document" ? ruta.fulfill({ body: spa, contentType: "text/html; charset=utf-8" }) : ruta.continue(),
  )
  await page.route("**/api/**", (ruta) => ruta.fulfill({ status: 404, json: {} }))
  await page.route("**/api/sesion", (ruta) => ruta.fulfill({ json: { usuario: USUARIO, campana_activa: A, campanas: [A] } }))
  const responder = (ruta: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const json = responderTipos(new URL(ruta.request().url()))
    return json === null ? ruta.fulfill({ status: 404, json: {} }) : ruta.fulfill({ json })
  }
  await page.route("**/api/estado/**", responder)
  await page.route("**/api/mapa/municipios?**", responder)
}

/** Las variables de color de `:root` y el fondo de la barra superior: lo que el modo oscuro no debe tocar. */
const globales = (page: Page) =>
  page.evaluate((tokens) => {
    const raiz = getComputedStyle(document.documentElement)
    const barra = document.querySelector("header")
    return {
      tokens: tokens.map((t) => raiz.getPropertyValue(t).trim()),
      barra: barra ? getComputedStyle(barra).backgroundColor : null,
      cuerpo: getComputedStyle(document.body).backgroundColor,
    }
  }, TOKENS_GLOBALES)

/** Cuántos píxeles del lienzo tienen algo pintado: una gráfica dibujada no está en blanco. */
const pintados = (page: Page, clave: string) =>
  page.evaluate((id) => {
    const lienzo = document.querySelector<HTMLCanvasElement>(`#educacion-${id} canvas`)
    const contexto = lienzo?.getContext("2d")
    if (!lienzo || !contexto || lienzo.width === 0) return 0
    const { data } = contexto.getImageData(0, 0, lienzo.width, lienzo.height)
    let n = 0
    for (let i = 3; i < data.length; i += 4) if ((data[i] ?? 0) > 0) n++
    return n
  }, clave)

test("UI-15: cada tipo de gráfica se dibuja, con su tabla, y pasa axe en claro", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" }) // el índice lleva a su destino sin animación
  await preparar(page)
  await page.goto("/estado")
  const tema = page.getByRole("region", { name: "Muestrario" })
  await tema.scrollIntoViewIfNeeded()
  for (const m of MUESTRAS.filter((x) => x.clave !== "vacia")) {
    const tarjeta = page.getByRole("article", { name: `Muestra ${m.clave}`, exact: true })
    await tarjeta.scrollIntoViewIfNeeded()
    if (EN_HTML.has(m.tipo)) {
      await expect(tarjeta.locator(".est-html")).toBeVisible()
      await expect(tarjeta.getByRole("button", { name: "Mostrar valores" })).toHaveCount(0)
    } else {
      await expect(tarjeta.getByRole("img", { name: /^Gráfica:/ }).locator("canvas")).toBeVisible()
      await expect.poll(() => pintados(page, m.clave), { message: `la gráfica ${m.tipo} tiene algo pintado` }).toBeGreaterThan(500)
    }
  }
  await expect(page.getByRole("article", { name: "Muestra vacia" }).getByText("Sin dato en este periodo.")).toBeVisible()
  await revisar(page)

  // «Ver tabla» cambia la gráfica por sus valores; lo que falta dice «Sin dato».
  // Se llega por el índice, como el usuario: el destino queda bajo la franja fija y nada queda a medio tapar.
  await page.getByRole("navigation", { name: "Subtemas del tema activo" }).getByRole("link", { name: "Un tipo por tarjeta" }).click()
  const problemas = page.getByRole("article", { name: "Muestra problemas" })
  await expect(problemas.getByRole("button", { name: "Ver tabla" })).toBeInViewport()
  await problemas.getByRole("button", { name: "Ver tabla" }).click()
  const fila = problemas.getByRole("row", { name: /Pobreza/ })
  await expect(fila.getByRole("cell")).toHaveText(["27", "Sin dato"])
  await expect(problemas.locator("canvas")).toHaveCount(0)
  await revisar(page)
  await problemas.getByRole("button", { name: "Ver gráfica" }).click()
  await expect(problemas.locator("canvas")).toBeVisible()

  // «Mostrar valores» y el cambio de periodo vuelven a dibujar sin romper el diseño.
  await problemas.getByRole("button", { name: "Mostrar valores" }).click()
  await expect(problemas.getByRole("button", { name: "Ocultar valores" })).toHaveAttribute("aria-pressed", "true")
  await problemas.getByRole("button", { name: "2023" }).click()
  await expect(problemas.getByRole("img", { name: /Muestra problemas, 2023/ })).toBeVisible()
  await expect.poll(() => pintados(page, "problemas")).toBeGreaterThan(500)
  await revisar(page)
})

test("UI-15: el modo oscuro vive solo en la pantalla: pasa axe, no desborda y no cambia los colores del sistema", async ({ page }) => {
  await preparar(page)
  await page.goto("/estado")
  const pantalla = page.locator(".mi-estado")
  await expect(pantalla).toHaveAttribute("data-tema", "claro")
  const antes = await globales(page)
  const tarjeta = page.getByRole("article", { name: "Muestra alfabetismo" })
  await tarjeta.scrollIntoViewIfNeeded()
  await expect(tarjeta.locator("canvas")).toBeVisible()
  const fondoClaro = await tarjeta.evaluate((e) => getComputedStyle(e).backgroundColor)

  await page.getByRole("button", { name: "Tema: automático" }).scrollIntoViewIfNeeded()
  await page.getByRole("button", { name: "Tema: automático" }).click()
  await page.getByRole("button", { name: "Tema: claro" }).click()
  await expect(page.getByRole("button", { name: "Tema: oscuro" })).toBeVisible()
  await expect(pantalla).toHaveAttribute("data-tema", "oscuro")
  expect(await tarjeta.evaluate((e) => getComputedStyle(e).backgroundColor)).not.toBe(fondoClaro)
  expect(await globales(page), "los tokens de :root y la barra superior no cambian").toEqual(antes)

  // Las gráficas se vuelven a dibujar con la paleta oscura.
  await tarjeta.scrollIntoViewIfNeeded()
  await expect(tarjeta.getByRole("img", { name: /^Gráfica:/ })).toHaveAttribute("data-tema-dibujado", "oscuro")
  await expect.poll(() => pintados(page, "alfabetismo")).toBeGreaterThan(500)
  for (const clave of ["problemas", "confianza", "escuelas"]) await page.getByRole("article", { name: `Muestra ${clave}` }).scrollIntoViewIfNeeded()
  await revisar(page)

  // La elección se guarda: al volver a entrar sigue en oscuro, y otra pantalla sigue igual.
  await page.reload()
  await expect(page.locator(".mi-estado")).toHaveAttribute("data-tema", "oscuro")
  await revisar(page)
  expect(await globales(page)).toEqual(antes)
})

test("UI-15: en automático sigue al sistema", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" })
  await preparar(page)
  await page.goto("/estado")
  await expect(page.locator(".mi-estado")).toHaveAttribute("data-tema", "oscuro")
  await expect(page.getByRole("button", { name: "Tema: automático" })).toBeVisible()
  await page.emulateMedia({ colorScheme: "light" })
  await expect(page.locator(".mi-estado")).toHaveAttribute("data-tema", "claro")
})
