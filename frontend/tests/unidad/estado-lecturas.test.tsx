/**
 * «Mi estado», sesión 6: resumen del tema, cifra clave y lectura de la tarjeta, «Ver en el mapa» y «De dónde sale
 * este dato». Los datos son sintéticos (tests/datos-estado.ts): ninguna cifra es real.
 */
import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { MiEstado } from "../../src/estado/MiEstado"
import { rutaMapaIndicador } from "../../src/estado/Tarjeta"
import { responderEstado } from "../datos-estado"

vi.mock("../../src/estado/graficas/GraficaEstado", () => ({
  GraficaEstado: ({ descripcion }: { descripcion: string }) => <div role="img" aria-label={descripcion} />,
}))

const DATO = {
  fuente: { institucion: "Institución de ejemplo", siglas: "FUENTE-A", licencia: "Libre" },
  archivo: {
    conjunto: "conjunto-a",
    nombre_original: "a.csv",
    sha256: "a".repeat(64),
    fecha_publicacion: "2025-10-01",
    fecha_corte: "2025-10-15",
    fecha_obtencion: "2025-10-20T10:00:00Z",
  },
  metodologia: { version: "M-1" },
}

let pedidas: string[] = []
let retenerSeccion: Promise<void> | null = null

beforeEach(() => {
  pedidas = []
  retenerSeccion = null
  Element.prototype.scrollIntoView = vi.fn()
  vi.stubGlobal(
    "fetch",
    vi.fn(async (entrada: RequestInfo | URL) => {
      const url = new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost")
      pedidas.push(url.pathname)
      if (/^\/api\/dato\/\d+$/.test(url.pathname)) return Response.json(DATO)
      if (url.pathname.startsWith("/api/estado/secciones/") && retenerSeccion) await retenerSeccion
      const json = responderEstado(url)
      return json === null ? new Response("{}", { status: 404 }) : Response.json(json)
    }),
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
})

async function montar(navegar?: (ruta: string) => void) {
  render(<MiEstado api={crearCliente()} navegar={navegar} />)
  await screen.findByRole("heading", { level: 2, name: /Estado Ejemplo/ })
}

describe("resumen del tema", () => {
  it("se muestra como entrada del tema solo cuando viene; si no, queda el conteo de siempre", async () => {
    await montar()
    const seguridad = screen.getByRole("region", { name: "Seguridad" })
    expect(within(seguridad).getByText(/Resumen de ejemplo del tema/)).toBeInTheDocument()
    expect(within(seguridad).queryByText(/con datos; las demás esperan/)).not.toBeInTheDocument()
    const poblacion = screen.getByRole("region", { name: "Población" })
    expect(within(poblacion).getByText("1 gráfica con datos.")).toBeInTheDocument()
    expect(within(poblacion).queryByText(/Resumen de ejemplo/)).not.toBeInTheDocument()
  })
})

describe("cifra clave y lectura de la tarjeta", () => {
  it("la tarjeta con lectura dibuja la cifra, la etiqueta con su periodo y el texto; la que no, no", async () => {
    await montar()
    const delitos = await screen.findByRole("article", { name: "Gráfica delitos" })
    const lado = await within(delitos).findByLabelText("Lectura de la gráfica")
    expect(lado.tagName).toBe("ASIDE")
    expect(within(lado).getByText("41.5 %")).toBeInTheDocument()
    expect(within(lado).getByText("del total corresponde al delito A, 2025")).toBeInTheDocument()
    expect(within(lado).getByText("El delito A es el más frecuente en el estado.")).toBeInTheDocument()
    const carpetas = await screen.findByRole("article", { name: "Gráfica carpetas" })
    await within(carpetas).findByRole("img", { name: /Gráfica:/ })
    expect(within(carpetas).queryByLabelText("Lectura de la gráfica")).not.toBeInTheDocument()
  })

  it("la lectura se ve igual con «Ver tabla»", async () => {
    const usuario = userEvent.setup()
    await montar()
    const delitos = await screen.findByRole("article", { name: "Gráfica delitos" })
    await usuario.click(await within(delitos).findByRole("button", { name: "Ver tabla" }))
    await within(delitos).findByRole("table")
    expect(within(delitos).getByText("41.5 %")).toBeInTheDocument()
  })

  it("antes de que llegue la sección se reserva su lugar, y solo si la tarjeta del índice la anuncia", async () => {
    let soltar = () => {}
    retenerSeccion = new Promise<void>((r) => {
      soltar = r
    })
    await montar()
    const delitos = screen.getByRole("article", { name: "Gráfica delitos" })
    expect(delitos.querySelector(".est-lectura-esq")).not.toBeNull()
    expect(screen.getByRole("article", { name: "Gráfica carpetas" }).querySelector(".est-lectura-esq")).toBeNull()
    soltar()
    await within(delitos).findByLabelText("Lectura de la gráfica")
    expect(delitos.querySelector(".est-lectura-esq")).toBeNull()
  })
})

describe("pie de la tarjeta", () => {
  it("«Ver en el mapa» solo aparece con nivel municipal y su indicador, y lleva a /territorial?indicador=", async () => {
    const usuario = userEvent.setup()
    const navegar = vi.fn()
    await montar(navegar)
    const carpetas = await screen.findByRole("article", { name: "Gráfica carpetas" })
    const enlace = within(carpetas).getByRole("link", { name: /Ver en el mapa/ })
    expect(enlace).toHaveAttribute("href", "/territorial?indicador=I-900.C")
    expect(rutaMapaIndicador("I-900.C")).toBe("/territorial?indicador=I-900.C")
    await usuario.click(enlace)
    expect(navegar).toHaveBeenCalledWith("/territorial?indicador=I-900.C")
    // Estatal, o municipal sin indicador en el mapa: sin enlace.
    const delitos = await screen.findByRole("article", { name: "Gráfica delitos" })
    expect(within(delitos).queryByRole("link", { name: /Ver en el mapa/ })).not.toBeInTheDocument()
  })

  it("«De dónde sale este dato» existe cuando hay dato_ids y lee el origen del dato de la variante vista", async () => {
    const usuario = userEvent.setup()
    await montar()
    const delitos = await screen.findByRole("article", { name: "Gráfica delitos" })
    const boton = await within(delitos).findByRole("button", { name: "De dónde sale este dato" })
    await usuario.click(boton)
    await screen.findByText("Institución de ejemplo (FUENTE-A)")
    expect(pedidas).toContain("/api/dato/11")
    // La tarjeta en espera no tiene dato que explicar.
    const victimas = screen.getByRole("article", { name: "Gráfica victimas" })
    expect(within(victimas).queryByRole("button", { name: "De dónde sale este dato" })).not.toBeInTheDocument()
  })

  it("al cambiar de periodo el origen sale de ese periodo", async () => {
    const usuario = userEvent.setup()
    await montar()
    const delitos = await screen.findByRole("article", { name: "Gráfica delitos" })
    await usuario.click(await within(delitos).findByRole("button", { name: "2023" }))
    await usuario.click(within(delitos).getByRole("button", { name: "De dónde sale este dato" }))
    await waitFor(() => expect(pedidas).toContain("/api/dato/21"))
  })
})

describe("/territorial?indicador=", () => {
  it("la aplicación pasa el indicador de la dirección a la vista del mapa", async () => {
    // La vista del mapa pesa y usa MapLibre: aquí solo se comprueba lo que recibe.
    vi.resetModules()
    vi.doMock("../../src/territorial/VistaTerritorial", () => ({
      VistaTerritorial: (p: { indicadorInicial?: string | null }) => <p>indicador:{p.indicadorInicial ?? "ninguno"}</p>,
    }))
    vi.doMock("../../src/sesion/useSesion", () => ({
      useSesion: () => ({
        sesion: { estado: "listo", datos: { campana_activa: null } },
        elegirCampana: vi.fn(),
        errorEleccion: null,
      }),
    }))
    const { App: AppConMapa } = await import("../../src/App")
    window.history.replaceState(null, "", "/territorial?indicador=I-900.C")
    render(<AppConMapa />)
    expect(await screen.findByText("indicador:I-900.C")).toBeInTheDocument()
    vi.doUnmock("../../src/territorial/VistaTerritorial")
    vi.doUnmock("../../src/sesion/useSesion")
    window.history.replaceState(null, "", "/")
  })
})
