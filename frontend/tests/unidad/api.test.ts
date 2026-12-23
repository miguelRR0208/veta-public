import { describe, expect, it, vi } from "vitest"

import { crearCliente, leerCookie } from "../../src/api/cliente"

describe("leerCookie", () => {
  it("encuentra la cookie por nombre exacto", () => {
    expect(leerCookie("csrftoken", "a=1; csrftoken=xyz; b=2")).toBe("xyz")
    expect(leerCookie("token", "csrftoken=xyz")).toBeNull()
  })

  it("decodifica el valor y tolera espacios", () => {
    expect(leerCookie("c", "  c=a%20b ")).toBe("a b")
  })

  it("sin cookies devuelve nulo", () => {
    expect(leerCookie("csrftoken", "")).toBeNull()
  })
})

describe("cliente de la API", () => {
  const respuesta = () => new Response(JSON.stringify({ ok: true }), { headers: { "Content-Type": "application/json" } })

  it("manda el token CSRF de la cookie en los POST", async () => {
    document.cookie = "csrftoken=token-de-prueba; path=/"
    const fetchFalso = vi.fn<(peticion: Request) => Promise<Response>>(async () => respuesta())
    const cliente = crearCliente(fetchFalso)
    await cliente.POST("/api/sesion/campana-activa", { body: { campana_id: 3 } })
    const peticion = fetchFalso.mock.calls[0]![0]
    expect(peticion.method).toBe("POST")
    expect(peticion.headers.get("X-CSRFToken")).toBe("token-de-prueba")
    expect(peticion.credentials).toBe("same-origin")
  })

  it("no lo manda en los GET", async () => {
    document.cookie = "csrftoken=token-de-prueba; path=/"
    const fetchFalso = vi.fn<(peticion: Request) => Promise<Response>>(async () => respuesta())
    await crearCliente(fetchFalso).GET("/api/sesion")
    expect(fetchFalso.mock.calls[0]![0].headers.get("X-CSRFToken")).toBeNull()
  })
})
