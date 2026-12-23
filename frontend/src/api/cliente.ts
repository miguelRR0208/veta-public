/**
 * Cliente tipado de la API (ADR-011): los tipos salen de backend/openapi.json (`pnpm api`), nunca a mano.
 * Usa la sesión de Django (cookies del mismo origen) y manda el token CSRF en los métodos que escriben.
 */
import createClient, { type Middleware } from "openapi-fetch"

import type { paths } from "./esquema"

const METODOS_SEGUROS = new Set(["GET", "HEAD", "OPTIONS"])

export function leerCookie(nombre: string, cookies: string = document.cookie): string | null {
  for (const parte of cookies.split(";")) {
    const [clave, ...valor] = parte.trim().split("=")
    if (clave === nombre) return decodeURIComponent(valor.join("="))
  }
  return null
}

const csrf: Middleware = {
  onRequest({ request }) {
    if (METODOS_SEGUROS.has(request.method)) return request
    const token = leerCookie("csrftoken")
    if (token) request.headers.set("X-CSRFToken", token)
    return request
  },
}

type Fetch = (peticion: Request) => Promise<Response>

/** El fetch se resuelve en cada llamada, así las pruebas pueden sustituirlo. */
export function crearCliente(fetchFn: Fetch = (peticion) => globalThis.fetch(peticion)) {
  const cliente = createClient<paths>({ baseUrl: window.location.origin, credentials: "same-origin", fetch: fetchFn })
  cliente.use(csrf)
  return cliente
}

export type Esquemas = import("./esquema").components["schemas"]
export type Sesion = Esquemas["SesionSalida"]
export type CampanaResumen = Esquemas["CampanaSalida"]
