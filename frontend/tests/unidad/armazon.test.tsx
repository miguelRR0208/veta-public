import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { App } from "../../src/App"
import { navegador } from "../../src/navegacion/navegador"

const A = { id: 1, nombre: "Campaña A", cargo: "gubernatura", cve_ent: "32", anio: 2027, etapa: "campana", estado: "activa" }
const B = { id: 2, nombre: "Campaña B", cargo: "ayuntamiento", cve_ent: "32", anio: 2027, etapa: "precampana", estado: "activa" }
const USUARIO = { id: 7, nombre_usuario: "operador" }

function json(cuerpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/json" } })
}

function simularApi(respuestas: Array<Response | (() => Response)>) {
  const llamadas: Request[] = []
  const fetchFalso = vi.fn(async (peticion: Request) => {
    llamadas.push(peticion)
    const siguiente = respuestas.shift()
    if (!siguiente) throw new Error(`Petición no esperada: ${peticion.method} ${peticion.url}`)
    return typeof siguiente === "function" ? siguiente() : siguiente
  })
  vi.stubGlobal("fetch", fetchFalso)
  return llamadas
}

// Sola tarda menos de 1 s, pero con la suite completa (41 entornos jsdom en paralelo) llegó a 9.6 s y rebasó los
// 5 s por omisión de Vitest (verificar.sh, 8 dic 2026). El límite se sube para todo el archivo.
describe("armazón de la SPA", { timeout: 15_000 }, () => {
  it("muestra la campaña activa en la barra superior", async () => {
    simularApi([json({ usuario: USUARIO, campana_activa: A, campanas: [A, B] })])
    render(<App />)
    const selector = await screen.findByRole("combobox", { name: "Campaña activa" })
    expect(selector).toHaveValue("1")
    expect(screen.queryByText(/Elige una campaña activa/)).not.toBeInTheDocument()
  })

  it("sin campaña activa lo dice y no muestra datos de campaña", async () => {
    simularApi([json({ usuario: USUARIO, campana_activa: null, campanas: [A, B] })])
    render(<App />)
    expect(await screen.findByText(/Elige una campaña activa/)).toBeInTheDocument()
    expect(screen.getByRole("combobox", { name: "Campaña activa" })).toHaveValue("")
  })

  it("elegir una campaña la manda a la API con CSRF y actualiza la barra", async () => {
    document.cookie = "csrftoken=t1; path=/"
    const llamadas = simularApi([
      json({ usuario: USUARIO, campana_activa: null, campanas: [A, B] }),
      json({ usuario: USUARIO, campana_activa: B, campanas: [A, B] }),
    ])
    render(<App />)
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Campaña activa" }), "2")
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Campaña activa" })).toHaveValue("2"))
    const post = llamadas[1]!
    expect(post.method).toBe("POST")
    expect(new URL(post.url).pathname).toBe("/api/sesion/campana-activa")
    expect(await post.json()).toEqual({ campana_id: 2 })
    expect(post.headers.get("X-CSRFToken")).toBe("t1")
  })

  it("si la API niega la campaña, avisa y conserva la anterior", async () => {
    simularApi([
      json({ usuario: USUARIO, campana_activa: A, campanas: [A, B] }),
      json({ detail: "No tienes acceso a esa campaña" }, 403),
    ])
    render(<App />)
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Campaña activa" }), "2")
    expect(await screen.findByRole("alert")).toHaveTextContent("No tienes acceso a esa campaña")
    expect(screen.getByRole("combobox", { name: "Campaña activa" })).toHaveValue("1")
  })

  it("sin sesión verificada manda al inicio de sesión del panel con la ruta de regreso", async () => {
    window.history.replaceState(null, "", "/encuestas")
    const ir = vi.spyOn(navegador, "ir").mockImplementation(() => undefined)
    simularApi([json({ detail: "Unauthorized" }, 401)])
    render(<App />)
    await waitFor(() => expect(ir).toHaveBeenCalledWith("/admin/login/?next=%2Fencuestas"))
  })

  it("si la API falla, lo dice sin mostrar el armazón", async () => {
    simularApi([json({}, 500)])
    render(<App />)
    expect(await screen.findByRole("alert")).toHaveTextContent(/No se pudo cargar la sesión/)
  })

  it("la navegación cambia la pantalla y la dirección sin recargar", async () => {
    simularApi([json({ usuario: USUARIO, campana_activa: A, campanas: [A] })])
    render(<App />)
    const nav = await screen.findByRole("navigation", { name: "Navegación principal" })
    // E11 (sesión 4): «Gira y cobertura» ya es pantalla (UI-07); la última que quedaba como marcador.
    await userEvent.click(within(nav).getByRole("link", { name: "Gira y cobertura" }))
    expect(window.location.pathname).toBe("/gira")
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Gira y cobertura")
    expect(screen.queryByText(/se construye en/)).not.toBeInTheDocument()
    expect(within(nav).getByRole("link", { name: "Gira y cobertura" })).toHaveAttribute("aria-current", "page")
  })

  it("una ruta desconocida muestra «Página no encontrada»", async () => {
    window.history.replaceState(null, "", "/no-existe")
    simularApi([json({ usuario: USUARIO, campana_activa: A, campanas: [A] })])
    render(<App />)
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Página no encontrada")
  })

  it("el título de la pantalla va en la barra superior, junto a la campaña, y es el único h1", async () => {
    window.history.replaceState(null, "", "/hallazgos")
    simularApi([json({ usuario: USUARIO, campana_activa: null, campanas: [A, B] })])
    render(<App />)
    const barra = await screen.findByRole("banner")
    expect(within(barra).getByRole("heading", { level: 1 })).toHaveTextContent("Hallazgos")
    expect(within(barra).getByRole("combobox", { name: "Campaña activa" })).toBeInTheDocument()
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1)
    // Ya no queda el rótulo de la pantalla («UI-10») ni un segundo título dentro del contenido.
    expect(screen.queryByText(/^UI-\d+/)).not.toBeInTheDocument()
    expect(within(screen.getByRole("main")).queryByRole("heading", { level: 1 })).not.toBeInTheDocument()
  })

  it("la barra lateral se pliega y se despliega, y recuerda la preferencia", async () => {
    window.localStorage.clear()
    // Una dirección sin pantalla: el armazón no pide nada más a la API.
    window.history.replaceState(null, "", "/no-existe")
    simularApi([json({ usuario: USUARIO, campana_activa: A, campanas: [A] })])
    const { unmount } = render(<App />)
    const boton = await screen.findByRole("button", { name: "Barra de navegación" })
    const lateral = document.getElementById(boton.getAttribute("aria-controls") ?? "")
    expect(lateral).toContainElement(screen.getByRole("navigation", { name: "Navegación principal" }))
    expect(boton).toHaveAttribute("aria-expanded", "true")
    expect(lateral?.closest(".armazon")).toHaveAttribute("data-lateral", "completa")

    await userEvent.click(boton)
    expect(boton).toHaveAttribute("aria-expanded", "false")
    expect(lateral?.closest(".armazon")).toHaveAttribute("data-lateral", "plegada")
    expect(window.localStorage.getItem("veta.lateral")).toBe("plegada")
    // Plegada, los enlaces conservan su nombre (el texto sigue en el marcado) y lo dan como ayuda emergente.
    const enlace = within(lateral as HTMLElement).getByRole("link", { name: "Hallazgos" })
    expect(enlace).toHaveAttribute("title", "Hallazgos")

    // Al volver a entrar, sigue plegada.
    unmount()
    simularApi([json({ usuario: USUARIO, campana_activa: A, campanas: [A] })])
    render(<App />)
    const otra = await screen.findByRole("button", { name: "Barra de navegación" })
    expect(otra).toHaveAttribute("aria-expanded", "false")
    await userEvent.click(otra)
    expect(otra).toHaveAttribute("aria-expanded", "true")
    expect(window.localStorage.getItem("veta.lateral")).toBe("completa")
  })
})
