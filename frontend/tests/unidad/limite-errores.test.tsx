/** C-33: una pantalla que falla ya no deja la SPA en blanco. */
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { LimiteDeErrores } from "../../src/componentes/comunes/LimiteDeErrores"

let fallar = true

function Pantalla() {
  if (fallar) throw new Error("dato inesperado")
  return <p>Pantalla bien</p>
}

function ConMenu() {
  const [n] = useState(0)
  return (
    <div>
      <nav aria-label="Menú">menú {n}</nav>
      <LimiteDeErrores>
        <Pantalla />
      </LimiteDeErrores>
    </div>
  )
}

afterEach(() => {
  fallar = true
  vi.restoreAllMocks()
})

describe("LimiteDeErrores", () => {
  it("muestra el aviso con el detalle, conserva el menú y «Reintentar» vuelve a dibujar la pantalla", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {})
    render(<ConMenu />)
    expect(screen.getByRole("alert")).toHaveTextContent("Esta pantalla tuvo un error")
    expect(screen.getByText("dato inesperado")).toBeInTheDocument()
    expect(screen.getByRole("navigation", { name: "Menú" })).toBeInTheDocument()
    fallar = false
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }))
    expect(screen.getByText("Pantalla bien")).toBeInTheDocument()
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })
})
