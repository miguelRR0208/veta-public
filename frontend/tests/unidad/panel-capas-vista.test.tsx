import { fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { PanelCapas } from "../../src/territorial/PanelCapas"

const CAPAS = [
  { capa: "localidades", archivo: "localidades.pmtiles", url: "/tiles/localidades.pmtiles", sha256: "aa", bytes: 10, origen: "ITER 2020 (versión 1)", fuente: "INEGI, ITER 2020", licencia: "Libre uso", version_id: 1 },
  { capa: "cobertura_movil", archivo: "cobertura_movil.pmtiles", url: "/tiles/cobertura_movil.pmtiles", sha256: "bb", bytes: 20, origen: "CRT (versión 2)", fuente: "CRT, cobertura móvil", licencia: "por_verificar", version_id: 2 },
  { capa: "otra_cosa", archivo: "otra_cosa.pmtiles", url: "/tiles/otra_cosa.pmtiles", sha256: "cc", bytes: 30, origen: "Origen X", fuente: "Fuente X", licencia: "Libre uso", version_id: 3 },
]

function renderPanel(props: object = {}) {
  const callbacks = {
    alCambiarVisible: vi.fn(),
    alCambiarOpacidad: vi.fn(),
    alCerrar: vi.fn(),
    ...props,
  }
  render(
    <PanelCapas
      abierto
      capas={CAPAS}
      error={false}
      visibles={{ localidades: true, cobertura_movil: false, otra_cosa: true }}
      opacidades={{ localidades: 70, cobertura_movil: 50, otra_cosa: 80 }}
      {...callbacks}
    />,
  )
  return callbacks
}

describe("PanelCapas (botón que se abre, E7 Sesión 4)", () => {
  it("lista las capas por ámbito con su interruptor y su opacidad", () => {
    renderPanel()
    expect(screen.getByRole("dialog", { name: /capas del mapa/i })).toBeInTheDocument()
    expect(screen.getByText("Población")).toBeInTheDocument()
    expect(screen.getByText("Conectividad")).toBeInTheDocument()
    const interruptor = screen.getByRole("checkbox", { name: /localidades/i })
    expect(interruptor).toBeChecked()
    expect(screen.getByRole("checkbox", { name: /cobertura móvil/i })).not.toBeChecked()
    expect(screen.getByLabelText(/opacidad de localidades/i)).toHaveValue("70")
  })

  it("el interruptor y la opacidad avisan al padre", async () => {
    const usuario = userEvent.setup()
    const { alCambiarVisible, alCambiarOpacidad } = renderPanel()
    await usuario.click(screen.getByRole("checkbox", { name: /cobertura móvil/i }))
    expect(alCambiarVisible).toHaveBeenCalledWith("cobertura_movil", true)
    fireEvent.change(screen.getByLabelText(/opacidad de localidades/i), { target: { value: "40" } })
    expect(alCambiarOpacidad).toHaveBeenCalledWith("localidades", 40)
  })

  it("la ⓘ muestra definición, fuente y versión de la capa", async () => {
    const usuario = userEvent.setup()
    renderPanel()
    await usuario.click(screen.getByRole("button", { name: /de dónde sale la capa de localidades/i }))
    const ficha = screen.getByRole("dialog", { name: /localidades/i })
    expect(within(ficha).getByText(/Localidades del ITER 2020/)).toBeInTheDocument()
    expect(within(ficha).getByText(/Fuente: INEGI, ITER 2020/)).toBeInTheDocument()
    expect(within(ficha).getByText("Versión 1")).toBeInTheDocument()
  })

  it("una capa sin descripción en el cliente no se puede poner en el mapa", () => {
    renderPanel()
    expect(screen.getByRole("checkbox", { name: /otra_cosa/i })).toBeDisabled()
    expect(screen.getByText(/sin vista en el mapa/i)).toBeInTheDocument()
  })

  it("sin teselas generadas lo dice, y con error también", () => {
    const { rerender } = render(
      <PanelCapas abierto capas={[]} error={false} visibles={{}} opacidades={{}} alCambiarVisible={vi.fn()} alCambiarOpacidad={vi.fn()} alCerrar={vi.fn()} />,
    )
    expect(screen.getByText(/todavía no hay teselas generadas/i)).toBeInTheDocument()
    rerender(
      <PanelCapas abierto capas={null} error visibles={{}} opacidades={{}} alCambiarVisible={vi.fn()} alCambiarOpacidad={vi.fn()} alCerrar={vi.fn()} />,
    )
    expect(screen.getByText(/no se pudieron leer las capas/i)).toBeInTheDocument()
  })
})
