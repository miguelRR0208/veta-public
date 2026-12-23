import { act, render } from "@testing-library/react"
import { useMemo } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const instancias: { setOption: ReturnType<typeof vi.fn>; resize: ReturnType<typeof vi.fn>; dispose: ReturnType<typeof vi.fn> }[] = []
vi.mock("echarts/core", () => ({
  init: vi.fn(() => {
    const i = { setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() }
    instancias.push(i)
    return i
  }),
}))

import { useECharts, type FuenteGrafica } from "../../src/componentes/graficas/useECharts"

function Prueba({ fuente, perezoso = false }: { fuente: FuenteGrafica; perezoso?: boolean }) {
  const ref = useECharts(fuente, { perezoso })
  return <div ref={ref} data-testid="g" />
}

describe("useECharts (RB-17)", () => {
  beforeEach(() => {
    instancias.length = 0
    // jsdom no trae ResizeObserver.
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        disconnect() {}
      },
    )
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it("crea una instancia, la actualiza sin recrearla y la libera al desmontar", () => {
    const a = { series: [{ data: [1] }] }
    const b = { series: [{ data: [2] }] }
    const { rerender, unmount } = render(<Prueba fuente={a} />)
    expect(instancias).toHaveLength(1)
    expect(instancias[0]!.setOption).toHaveBeenCalledWith(a)
    rerender(<Prueba fuente={b} />)
    expect(instancias).toHaveLength(1)
    expect(instancias[0]!.setOption).toHaveBeenLastCalledWith(b, true)
    unmount()
    expect(instancias[0]!.dispose).toHaveBeenCalledTimes(1)
  })

  it("no vuelve a dibujar si la opción es la misma (RB-15)", () => {
    const a = { series: [] }
    const { rerender } = render(<Prueba fuente={a} />)
    rerender(<Prueba fuente={a} />)
    rerender(<Prueba fuente={a} />)
    expect(instancias[0]!.setOption).toHaveBeenCalledTimes(1)
  })

  it("una opción que depende del contenedor recibe el elemento y anima al dibujar", () => {
    const armar = vi.fn(() => ({ series: [] }))
    function ConFuncion() {
      const fuente = useMemo(() => armar, [])
      const ref = useECharts(fuente)
      return <div ref={ref} />
    }
    render(<ConFuncion />)
    expect(armar).toHaveBeenCalledWith(expect.objectContaining({ elemento: expect.any(HTMLDivElement), animar: true }))
  })

  it("perezosa: no crea el lienzo hasta que el contenedor se acerca a la pantalla, y solo una vez", () => {
    let avisar: (entradas: { isIntersecting: boolean }[]) => void = () => {}
    const desconectar = vi.fn()
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(cb: typeof avisar) {
          avisar = cb
        }
        observe() {}
        disconnect = desconectar
      },
    )
    render(<Prueba fuente={{ series: [] }} perezoso />)
    expect(instancias).toHaveLength(0)
    act(() => avisar([{ isIntersecting: false }]))
    expect(instancias).toHaveLength(0)
    act(() => avisar([{ isIntersecting: true }]))
    expect(instancias).toHaveLength(1)
    expect(desconectar).toHaveBeenCalled()
  })
})
