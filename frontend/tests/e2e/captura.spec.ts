/**
 * Extremo a extremo de «Captura del discurso» (UI-11, E10) sobre la SPA compilada, a 390 y 1366 px. API simulada
 * con un lote sintético (sin textos de terceros ni nombres de personas). Criterios: sin desplazamiento
 * horizontal, sin violaciones graves de axe (WCAG 2.2 AA) con la lista, el lote y el formulario abierto, y en el
 * teléfono la hoja del formulario no tapa el botón que la abre y la cierra (pendiente de la sesión 2).
 */
import AxeBuilder from "@axe-core/playwright"
import { expect, test, type Page } from "@playwright/test"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }
const USUARIO = { id: 7, nombre_usuario: "operador" }
const LOTE = {
  lote_id: "prensa-2026-0001",
  tipo: "prensa",
  estado: "en_captura",
  documentos: 2,
  pendientes: 1,
  afirmaciones: 1,
  senales: 0,
  palabras: 120,
  creado_en: "2026-11-09T10:00:00-06:00",
}
const opcion = (clave: string, nombre: string) => ({ clave, nombre, grupo: null })
const OPCIONES = {
  actores: [opcion("candidato_a", "Candidato A"), opcion("rival_a", "Rival A")],
  blancos: [opcion("gobierno_estatal", "Gobierno estatal")],
  concreciones: [opcion("propuesta", "Propuesta"), opcion("declaracion", "Declaración")],
  confianzas: [opcion("alta", "Alta")],
  formas: [opcion("cita_directa", "Cita directa"), opcion("parafrasis", "Paráfrasis")],
  formulada_por: [opcion("ciudadania", "Ciudadanía"), opcion("no_se_sabe", "No se sabe")],
  sectores: [opcion("jovenes", "Jóvenes"), opcion("mujeres", "Mujeres")],
  municipios: [
    { cvegeo: "32010", nombre: "Fresnillo" },
    { cvegeo: "32056", nombre: "Zacatecas" },
  ],
  temas: [opcion("agua", "Agua"), opcion("seguridad", "Seguridad")],
  tipos: [opcion("propuesta", "Propuesta"), opcion("critica", "Crítica")],
  tipos_senal: [opcion("queja", "Queja"), opcion("peticion", "Petición")],
  umbral_cita: 0.9,
}
const documento = (orden: number, estado: string) => ({
  doc_id: `p-${orden}`,
  orden,
  estado,
  tipo: "prensa",
  titulo: `Titular sintético ${orden}`,
  medio: orden === 1 ? "Diario Uno" : "Medio P",
  medio_propio: orden === 2,
  fecha: "2026-11-02",
  fecha_dudosa: false,
  url: `https://uno.example/p-${orden}`,
  palabras: 60,
  solo_titular: false,
  fragmentos: [
    { localizador: "titular", texto: `Titular sintético ${orden}`, dudoso: false },
    { localizador: "§1", texto: "El aspirante dijo que construirá una presa en el municipio.", dudoso: false },
    { localizador: "§2", texto: "Vecinos se quejaron de la falta de agua desde hace meses.", dudoso: false },
  ],
  marcas: [],
  afirmaciones: [],
  senales: [],
})

async function preparar(page: Page) {
  const indice = await (await page.request.get("/static/spa/index.html")).text()
  await page.route(/^http:\/\/127\.0\.0\.1:4173\/(?!static\/|api\/)/, (ruta) =>
    ruta.request().resourceType() === "document"
      ? ruta.fulfill({ body: indice, contentType: "text/html; charset=utf-8" })
      : ruta.continue(),
  )
  await page.route("**/api/sesion", (ruta) => ruta.fulfill({ json: { usuario: USUARIO, campana_activa: A, campanas: [A] } }))
  await page.route("**/api/captura/opciones", (ruta) => ruta.fulfill({ json: OPCIONES }))
  await page.route("**/api/captura/lotes", (ruta) => ruta.fulfill({ json: [LOTE] }))
  await page.route("**/api/captura/lotes/prensa-2026-0001", (ruta) =>
    ruta.fulfill({ json: { lote: LOTE, documentos: [documento(1, "pendiente"), documento(2, "capturado")] } }),
  )
}

async function revisar(page: Page) {
  const desborde = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
  expect(desborde, "sin desplazamiento horizontal").toBe(false)
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze()
  const graves = violations.filter((v) => v.impact === "serious" || v.impact === "critical")
  expect(graves.map((v) => `${v.id}: ${v.help}`), "violaciones graves de axe").toEqual([])
}

test("la lista de lotes muestra el avance y pasa axe", async ({ page }) => {
  await preparar(page)
  await page.goto("/captura")
  await expect(page.getByRole("heading", { level: 1, name: "Captura del discurso" })).toBeVisible()
  await expect(page.getByRole("list", { name: "Lotes de captura" })).toContainText("prensa-2026-0001")
  await revisar(page)
})

test("el lote abre el texto numerado y el formulario, y pasa axe", async ({ page }, info) => {
  await preparar(page)
  await page.goto("/captura?lote=prensa-2026-0001")
  // C-39: el h1 es el título de la pantalla, en la barra superior; la clave del lote es su h2.
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Captura del discurso")
  await expect(page.getByRole("heading", { level: 2, name: "prensa-2026-0001" })).toBeVisible()
  await expect(page.getByRole("article", { name: "Texto del documento" })).toContainText("construirá una presa")
  await revisar(page)
  if (info.project.name.startsWith("telefono")) {
    const boton = page.getByRole("button", { name: "Capturar", exact: true })
    await expect(boton).toBeVisible()
    await boton.click()
    const cerrar = page.getByRole("button", { name: "Cerrar formulario" })
    await expect(cerrar).toBeVisible()
    // El botón que cierra la hoja sigue al alcance: nada lo tapa.
    const caja = await cerrar.boundingBox()
    expect(caja).not.toBeNull()
    const encima = await page.evaluate(
      ({ x, y }) => document.elementFromPoint(x, y)?.closest("button")?.textContent?.trim() ?? "",
      { x: caja!.x + caja!.width / 2, y: caja!.y + caja!.height / 2 },
    )
    expect(encima).toBe("Cerrar formulario")
  }
  await expect(page.getByRole("complementary", { name: "Formulario de captura" })).toBeVisible()
  await revisar(page)
})

test("«Anterior» y «Siguiente» quedan en la misma fila aunque el titular sea muy largo (C-32)", async ({ page }) => {
  await preparar(page)
  const largo = (orden: number) => ({
    ...documento(orden, "pendiente"),
    titulo: `Titular sintético ${orden} `.repeat(12).trim(),
  })
  await page.route("**/api/captura/lotes/prensa-2026-0001", (ruta) =>
    ruta.fulfill({ json: { lote: LOTE, documentos: [largo(1), largo(2), largo(3)] } }),
  )
  await page.goto("/captura?lote=prensa-2026-0001")
  const barra = page.getByRole("navigation", { name: "Documentos del lote" })
  await barra.getByRole("button", { name: /Siguiente/ }).click()
  const anterior = await barra.getByRole("button", { name: /Anterior/ }).boundingBox()
  const siguiente = await barra.getByRole("button", { name: /Siguiente/ }).boundingBox()
  expect(anterior && siguiente && Math.abs(anterior.y - siguiente.y) < 2, "los dos botones en la misma fila").toBe(true)
  await revisar(page)
})

const RECOLECCION = {
  con_campana: true,
  activa: true,
  dia_semana: 0,
  hora: "05:00",
  ultima_corrida: "2026-11-16T02:30:00Z",
  ultimo: { desde: "2026-11-01", hasta: "2026-11-18", consultas: 120, encontradas: 140, nuevas: 90, a_lectura_manual: 6, lotes: ["prensa-2026-0001"], errores: 0, valida: true },
  proxima: "2026-11-23T11:00:00Z",
  en_curso: false,
  lectura_manual: 17,
  desde_sugerido: "2026-11-15",
  hasta_sugerido: "2026-11-17",
  max_dias: 366,
}

test("la franja de recolección dice la última búsqueda, lanza una nueva con el rango prellenado y pasa axe (C-36)", async ({ page }) => {
  await preparar(page)
  let estado: Record<string, unknown> = RECOLECCION
  let enviado: unknown = null
  await page.route("**/api/captura/recoleccion", (ruta) => ruta.fulfill({ json: estado }))
  await page.route("**/api/captura/recoleccion/corridas", async (ruta) => {
    enviado = ruta.request().postDataJSON()
    estado = { ...RECOLECCION, en_curso: true }
    await ruta.fulfill({ status: 202, json: estado })
  })
  await page.goto("/captura")
  const franja = page.getByRole("region", { name: "Recolección de notas" })
  await expect(franja.getByText(/Encontró 140 notas, 90 nuevas/)).toBeVisible()
  await expect(franja.getByText(/notas del 1 de noviembre de 2026 al 17 de noviembre de 2026/)).toBeVisible()
  await expect(franja.getByRole("link", { name: /17 notas esperan lectura manual/ })).toBeVisible()
  await revisar(page)
  await franja.getByRole("button", { name: "Buscar notas ahora" }).click()
  await expect(franja.getByLabel("Desde")).toHaveValue("2026-11-15")
  await expect(franja.getByLabel("Hasta (incluido)")).toHaveValue("2026-11-16")
  await revisar(page)
  await franja.getByRole("button", { name: "Buscar", exact: true }).click()
  await expect(franja.getByText(/Buscando notas/)).toBeVisible()
  // La API recibe «hasta» sin incluir: un día después de lo que se ve.
  expect(enviado).toEqual({ desde: "2026-11-15", hasta: "2026-11-17" })
  await expect(franja.getByRole("button", { name: "Buscar notas ahora" })).toBeDisabled()
})

test("una búsqueda que no hizo consultas se avisa en ámbar (C-34 y C-36)", async ({ page }) => {
  await preparar(page)
  const sinConsultas = { ...RECOLECCION, ultimo: { ...RECOLECCION.ultimo, consultas: 0, encontradas: 0, nuevas: 0, lotes: [], valida: false } }
  await page.route("**/api/captura/recoleccion", (ruta) => ruta.fulfill({ json: sinConsultas }))
  await page.goto("/captura")
  await expect(page.getByText(/no hizo ninguna consulta o fallaron todas/)).toBeVisible()
  await revisar(page)
})
