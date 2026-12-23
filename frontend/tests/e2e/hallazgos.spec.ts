/**
 * Extremo a extremo de E5, sesión 4: la bandeja de hallazgos (UI-10), «lo que destaca» en la ficha (UI-04) y
 * la exportación (UI-12), sobre la SPA compilada, a 390 y 1366 px. API simulada con datos sintéticos.
 * Criterios: sin desplazamiento horizontal y sin violaciones graves de axe (WCAG 2.2 AA, incluido
 * `target-size`: nada nuevo tapa botones ni zonas de toque), con los paneles y cuadros abiertos.
 *
 * C-39: buscador del lado del cliente y, en el escritorio, lista y detalle con desplazamiento propio.
 * Rediseño del 8 dic 2026: vista general por familia, tipos a la izquierda (cajón en el teléfono), tarjetas
 * por regla con su pieza y bandas de antigüedad.
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

import { DESTACADOS, preparar } from "./simulacion-territorial"

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

const resumen = (id: string, extra: Record<string, unknown> = {}) => ({
  hallazgo_id: id, fecha: "2026-11-01", oracion: `Oración sintética del hallazgo ${id}, con una cifra de 75.7 %.`,
  tipo: "extremo_estatal", confianza: "alta", estado: "borrador", origen: "regla", regla: "extremo_estatal",
  caducidad: "2027-05-01", caducado: false, motivo_caducidad: null, comparable: null, marcas: [], reemplaza: null,
  reemplazado_por: null, revisado_en: null, exportable: false, datos: {}, atencion: null, atencion_en: null,
  atencion_detalle: {}, ...extra,
})
const BORRADORES = [
  resumen("r-00001", {
    datos: { unidad: "%", estatal: 75.7, municipios: [{ cvegeo: "32010", municipio: "Fresnillo", valor: 80.1, lugar: 1 }] },
  }),
  resumen("r-00002", { tipo: "tema_disputado", regla: "tema_disputado", confianza: "baja", comparable: false }),
]
const REVISADOS = [resumen("r-00010", { estado: "revisado", exportable: true })]
const DETALLE = {
  ...resumen("r-00001"),
  base_calculo: "Lugares entre 2 municipios con dato en 2025 (INEGI).",
  evento_caducidad: "Llega un valor más reciente del indicador",
  evidencia: [{ tipo: "indicador_valor", clave: "1", referencia_id: 1 }],
  actores: [], temas: [], municipios: ["32010"],
  rastro: [{ hallazgo_id: "r-00000", fecha: "2026-10-01", origen: "regla", motivo_caducidad: "reemplazado" }],
}
const VISTA = {
  tipo: "hallazgos", titulo: "Hallazgos revisados", formato: "pdf",
  encabezado: { campana: "Campaña A", fecha: "2026-11-06", fecha_texto: "6 de noviembre de 2026", marca: "USO INTERNO", destinatario: "Coordinación" },
  fuentes: ["INEGI, Encuesta Intercensal 2025"], estimado: false, total: 1,
  grupos: [{ tipo: "extremo_estatal", nombre: "Extremo en el estado", hallazgos: [{ hallazgo_id: "r-00010",
    oracion: REVISADOS[0]?.oracion ?? "", tipo: "extremo_estatal", confianza: "alta", caducidad: "2027-05-01", marcas: [],
    citas: ["INEGI · 15 oct 2025 · I-090"], citas_mas: 0 }] }],
}
const REGISTRO = [{
  id: 1, tipo: "diagnostico", formato: "pdf", destinatario: "Coordinación de campaña", parametros: {}, estado: "lista",
  creado_en: "2026-11-05T10:00:00-06:00", terminado_en: "2026-11-05T10:00:05-06:00", bytes: 2048, sha256: "a".repeat(64),
  error: null, fuentes: [], descarga: "/api/exportaciones/1/archivo",
}]

// Los 14 tipos del dominio, en el orden de la bandeja, con su rótulo.
const TIPOS: [string, string][] = [
  ["extremo_estatal", "Extremo en el estado"], ["cambio_fuerte", "Cambio fuerte"], ["cifra_titular", "Cifra titular"],
  ["prioritario_sin_atencion", "Prioritario sin atención"], ["coincidencia_demanda", "Coincidencia de demanda"],
  ["tema_vacio", "Tema vacío"], ["tema_exclusivo", "Tema exclusivo"], ["tema_disputado", "Tema disputado"],
  ["contraste", "Contraste"], ["inconsistencia", "Inconsistencia de cifras"], ["ataque_nuevo", "Ataque nuevo"],
  ["alerta", "Alerta"], ["oportunidad", "Oportunidad"], ["riesgo", "Riesgo"],
]

async function prepararE5(page: Page, borradores: Record<string, unknown>[] = BORRADORES, detalle: Record<string, unknown> = DETALLE) {
  await preparar(page)
  await page.route("**/api/hallazgos?**", (ruta) => {
    const estado = new URL(ruta.request().url()).searchParams.get("estado")
    return ruta.fulfill({
      json: {
        conteos: { borrador: borradores.length, revisado: 1, descartado: 0, caducados: 0 },
        hallazgos: estado === "revisado" ? REVISADOS : borradores,
      },
    })
  })
  await page.route("**/api/hallazgos/*", (ruta) => ruta.fulfill({ json: detalle }))
  await page.route("**/api/exportaciones?**", (ruta) => ruta.fulfill({ json: REGISTRO }))
  await page.route("**/api/exportaciones/vista-previa", (ruta) => ruta.fulfill({ json: VISTA }))
}

/** Abre un tipo desde la vista general (la fila de su familia), igual en el teléfono y en el escritorio. */
async function abrirTipo(page: Page, familia: string, nombre: string) {
  await page.getByRole("region", { name: familia }).getByRole("button", { name: new RegExp(`^${nombre}`) }).click()
}

test("la bandeja muestra lista y detalle, con la evidencia de datos en el visor, y pasa axe", async ({ page }) => {
  await prepararE5(page)
  await page.goto("/hallazgos")
  await expect(page.getByRole("tab", { name: "Borradores (2)" })).toBeVisible()
  await revisar(page)

  await abrirTipo(page, "Territorio", "Extremos estatales")
  await expect(page.getByRole("heading", { name: "Valor estatal" })).toBeVisible()
  await revisar(page)
  await page.getByRole("button", { name: /hallazgo r-00001/ }).click()
  const detalle = page.getByRole("article", { name: DETALLE.oracion })
  await expect(detalle.getByText("Regla determinista", { exact: true })).toBeVisible()
  await expect(detalle.getByText("Base de cálculo")).toBeVisible()
  // El detalle se abre en un panel lateral, encima de la lista, con «Volver a la lista».
  await expect(page.getByRole("dialog", { name: "Detalle del hallazgo" })).toBeVisible()
  await expect(detalle.getByRole("button", { name: "Volver a la lista" })).toBeVisible()
  await revisar(page)

  await detalle.getByRole("button", { name: /Ver evidencia/ }).click()
  const visor = page.getByRole("dialog", { name: "Viviendas con internet" })
  await expect(visor.getByText("CV")).toBeVisible()
  await expect(visor.getByRole("button", { name: "Ver en la ficha" })).toBeVisible()
  await revisar(page)
  await page.keyboard.press("Escape")
  await expect(visor).toBeHidden()
})

test("cada evidencia se despliega con su resumen y se pliega, con el ratón y el teclado, y pasa axe", async ({ page }) => {
  const dos = { ...DETALLE, evidencia: [1, 2].map((n) => ({ tipo: "indicador_valor", clave: String(n), referencia_id: n })) }
  await prepararE5(page, BORRADORES, dos)
  await page.goto("/hallazgos")
  await abrirTipo(page, "Territorio", "Extremos estatales")
  await page.getByRole("button", { name: /hallazgo r-00001/ }).click()
  const detalle = page.getByRole("article", { name: DETALLE.oracion })
  const pieza = detalle.getByRole("button", { name: "Valor de indicador 1", exact: true })
  const otra = detalle.getByRole("button", { name: "Valor de indicador 2", exact: true })
  await expect(pieza).toHaveAttribute("aria-expanded", "false")
  await expect(detalle.getByText("Viviendas con internet")).toHaveCount(0)

  await pieza.click()
  await expect(pieza).toHaveAttribute("aria-expanded", "true")
  await expect(otra).toHaveAttribute("aria-expanded", "false")
  await expect(detalle.getByText("Viviendas con internet")).toBeVisible()
  await revisar(page)

  // Con el teclado: Enter la pliega.
  await pieza.focus()
  await page.keyboard.press("Enter")
  await expect(pieza).toHaveAttribute("aria-expanded", "false")
  await expect(detalle.getByText("Viviendas con internet")).toHaveCount(0)

  await detalle.getByRole("button", { name: "Desplegar la evidencia" }).click()
  await expect(pieza).toHaveAttribute("aria-expanded", "true")
  await expect(otra).toHaveAttribute("aria-expanded", "true")
  await expect(detalle.getByText("Viviendas con internet")).toHaveCount(2)
  await revisar(page)
  await detalle.getByRole("button", { name: "Plegar la evidencia" }).click()
  await expect(otra).toHaveAttribute("aria-expanded", "false")
})

test("la tarjeta de la lista no repite el tipo de su bloque", async ({ page }) => {
  await prepararE5(page)
  await page.goto("/hallazgos")
  await abrirTipo(page, "Discurso", "Temas")
  const bloque = page.getByRole("region", { name: "Temas (1)" })
  const tarjeta = bloque.getByRole("button", { name: /hallazgo r-00002/ })
  await expect(tarjeta).toContainText("r-00002")
  await expect(tarjeta).toContainText("Confianza baja")
  await expect(tarjeta).not.toContainText("Tema disputado")
  // La pantalla no lleva encabezado propio: el título está en la barra superior.
  await expect(page.getByRole("banner").getByRole("heading", { level: 1 })).toHaveText("Hallazgos")
  await expect(page.getByRole("main").getByRole("heading", { level: 1 })).toHaveCount(0)
})

test("las fichas de tipo van arriba y, al bajar, un botón a la izquierda las abre en un cajón; todo pasa axe", async ({ page }) => {
  const muchos = Array.from({ length: 30 }, (_, i) => resumen(`r-003${String(i).padStart(2, "0")}`))
  await prepararE5(page, [...BORRADORES, ...muchos])
  await page.goto("/hallazgos")
  const fichas = page.getByRole("region", { name: "Tipos de hallazgo" })
  await expect(fichas.getByRole("button", { name: /^Temas/ })).toBeVisible()
  const flotante = page.getByRole("button", { name: /^Tipos de hallazgo:/ })
  await expect(flotante).toBeHidden()
  await abrirTipo(page, "Territorio", "Extremos estatales")
  await page.mouse.wheel(0, 4000)
  await expect(flotante).toBeVisible()
  await flotante.click()
  const cajon = page.getByRole("dialog", { name: "Tipos de hallazgo" })
  await expect(cajon).toBeVisible()
  await revisar(page)
  await cajon.getByRole("button", { name: /^Temas/ }).click()
  await expect(cajon).toBeHidden()
  await expect(page.getByRole("region", { name: "Temas (1)" })).toBeInViewport()
  await revisar(page)
})

test("el buscador filtra por texto, tipo y confianza sin llamar a la API, y pasa axe", async ({ page }) => {
  await prepararE5(page)
  await page.goto("/hallazgos")
  const items = page.locator(".hal-item:visible")
  // Abre en la vista general: ninguna tarjeta hasta elegir un tipo o buscar.
  await expect(page.getByRole("region", { name: "Territorio" })).toBeVisible()
  await expect(items).toHaveCount(0)
  let llamadas = 0
  page.on("request", (r) => {
    if (r.url().includes("/api/hallazgos")) llamadas += 1
  })
  const buscar = page.getByRole("searchbox", { name: "Buscar por texto, tipo o clave" })

  await buscar.fill("tema disputado")
  await expect(items).toHaveCount(1)
  await expect(page.getByRole("region", { name: "Temas (1)" })).toBeVisible()
  await expect(page.getByText("Coinciden 1 de 2 en esta pestaña.")).toBeVisible()
  await revisar(page)

  await buscar.fill("r-00001")
  await expect(page.getByRole("button", { name: /hallazgo r-00001/ })).toBeVisible()
  await expect(page.getByRole("button", { name: /hallazgo r-00002/ })).toBeHidden()

  await buscar.fill("")
  await page.getByRole("combobox", { name: "Filtrar por confianza" }).selectOption("baja")
  await expect(items).toHaveCount(1)
  await expect(page.getByRole("button", { name: /hallazgo r-00002/ })).toBeVisible()

  await buscar.fill("no existe")
  await expect(page.getByText("Ningún hallazgo de esta pestaña coincide con la búsqueda.")).toBeVisible()
  await revisar(page)
  await page.getByRole("button", { name: "Quitar filtros" }).click()
  await expect(page.getByRole("region", { name: "Territorio" })).toBeVisible()
  expect(llamadas, "el buscador no pide nada a la API").toBe(0)
})

test("cada regla va a su familia y subgrupo en la vista general, y pasa axe", async ({ page }) => {
  // La API los manda al revés: el orden lo pone la bandeja (familia y subgrupo). Sin regla conocida, criterio humano.
  const uno = TIPOS.map(([tipo], i) => resumen(`r-001${String(i).padStart(2, "0")}`, { tipo, regla: tipo })).reverse()
  await prepararE5(page, uno)
  await page.goto("/hallazgos")
  await expect(page.getByRole("tab", { name: "Borradores (14)" })).toBeVisible()
  await expect(page.locator(".hb-fi-nom b")).toHaveText([
    "Escritos por una persona o del paquete", "Alertas", "Ataques", "Cifras que no cuadran", "Temas",
    "Extremos estatales", "Cambios fuertes", "Cifras titulares", "Coincidencia de demanda", "Prioritarios sin atención",
  ])
  await revisar(page)
})

test("el detalle se abre en un panel lateral con desplazamiento propio y se cierra con Escape", async ({ page }) => {
  const largo = { ...DETALLE, evidencia: Array.from({ length: 40 }, (_, i) => ({ tipo: "indicador_valor", clave: String(i + 1), referencia_id: i + 1 })) }
  await prepararE5(page, BORRADORES, largo)
  await page.goto("/hallazgos")
  await abrirTipo(page, "Territorio", "Extremos estatales")
  await page.getByRole("button", { name: /hallazgo r-00001/ }).click()
  const panel = page.getByRole("dialog", { name: "Detalle del hallazgo" })
  await expect(panel).toBeVisible()
  const cuerpo = page.locator(".hb-detalle .hal-detalle-cuerpo")
  const desborda = await cuerpo.evaluate((e) => e.scrollHeight > e.clientHeight)
  expect(desborda, "la evidencia larga se desplaza dentro del panel").toBe(true)
  await cuerpo.evaluate((e) => e.scrollTo(0, 400))
  await expect(panel.getByRole("button", { name: "Revisar" })).toBeInViewport()
  await revisar(page)
  await page.keyboard.press("Escape")
  await expect(panel).toBeHidden()
})

test("descartar pide confirmación en un cuadro propio que pasa axe", async ({ page }) => {
  await prepararE5(page)
  await page.goto("/hallazgos")
  await abrirTipo(page, "Territorio", "Extremos estatales")
  await page.getByRole("button", { name: /hallazgo r-00001/ }).click()
  await page.getByRole("article", { name: DETALLE.oracion }).getByRole("button", { name: "Descartar" }).click()
  const cuadro = page.getByRole("alertdialog", { name: "¿Descartar este hallazgo?" })
  await expect(cuadro).toBeVisible()
  await revisar(page)
  await cuadro.getByRole("button", { name: "Cancelar" }).click()
  await expect(cuadro).toBeHidden()
})

test("«Exportar revisados» abre la exportación prellenada; la vista previa y el registro pasan axe", async ({ page }) => {
  await prepararE5(page)
  await page.goto("/hallazgos")
  await page.getByRole("tab", { name: /Revisados/ }).click()
  await abrirTipo(page, "Territorio", "Extremos estatales")
  await page.getByRole("checkbox", { name: "Marcar r-00010 para exportar" }).check()
  await page.getByRole("button", { name: "Exportar revisados" }).click()
  await expect(page).toHaveURL(/\/entregables\?tipo=hallazgos&hallazgos=r-00010/)
  await expect(page.getByRole("radiogroup", { name: "Entregable" }).getByRole("radio", { name: /^Hallazgos revisados/ })).toBeChecked()
  await expect(page.getByRole("checkbox", { name: new RegExp("r-00010") })).toBeChecked()
  await page.getByRole("combobox", { name: /Para quién es/ }).fill("Coordinación")
  await page.getByRole("button", { name: "Ver vista previa" }).click()
  const vista = page.getByRole("region", { name: "Vista previa" })
  await expect(vista.getByText("USO INTERNO").first()).toBeVisible()
  await expect(page.getByRole("region", { name: "Lo que ya se exportó" }).getByRole("link", { name: /Descargar/ })).toBeVisible()
  await revisar(page)
})

test("«lo que destaca» va bajo el resumen de la ficha, con «Resumen informativo», y pasa axe", async ({ page }) => {
  await prepararE5(page)
  await page.goto("/territorial")
  await page.getByRole("button", { name: "Buscar un municipio" }).click()
  await page.getByRole("searchbox", { name: "Municipio" }).fill("fres")
  await page.getByRole("button", { name: "Fresnillo" }).click()
  await page.getByRole("dialog", { name: "Fresnillo" }).getByRole("button", { name: "Ver ficha" }).click()
  const ficha = page.getByRole("region", { name: "Ficha de Fresnillo" })
  const bloque = ficha.getByRole("region", { name: "Lo que destaca" })
  for (const d of DESTACADOS) await expect(bloque.getByText(d.explicacion)).toBeVisible()
  await expect(bloque.getByText(/Sigue la configuración de la campaña/)).toBeVisible()
  await revisar(page)
  await ficha.getByRole("button", { name: "Resumen informativo" }).click()
  await expect(page).toHaveURL(/\/entregables\?tipo=resumen_informativo&cvegeo=32010/)
  await expect(page.getByText("Fresnillo", { exact: true })).toBeVisible()
  await revisar(page)
})
