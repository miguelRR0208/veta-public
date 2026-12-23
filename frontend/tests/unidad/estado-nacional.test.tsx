import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { PALETA_BASE } from "../../src/estado/colores"
import type { TarjetaDatos } from "../../src/estado/datos"
import { Cuadricula } from "../../src/estado/graficas/GraficasHtml"
import { type DatosGrafica, NACIONAL, notaNacional, opcion } from "../../src/estado/graficas/opciones"
import { globoDeEje, valorDe } from "../../src/estado/graficas/opciones/base"
import { TablaDatos } from "../../src/estado/Tarjeta"

// E13, sesión 5: la cifra nacional como marca gris. Datos inventados.
const P = PALETA_BASE
const contexto = { paleta: P, ancho: 800, alto: 300, valores: false, animar: false }

function datos(tipo: DatosGrafica["tipo"], series: DatosGrafica["series"], categorias = ["2023", "2025"]): DatosGrafica {
  return { tipo, color: "tema", titulo: "Prueba", unidad: "%", categorias, series, centro: null, maximo: null, enColumnas: true }
}

/* eslint-disable @typescript-eslint/no-explicit-any -- las opciones de ECharts son objetos abiertos */
const dibujar = (d: DatosGrafica): any => opcion(d, contexto)

describe("cifra nacional en las gráficas", () => {
  it("una serie de tiempo lleva la línea nacional gris y punteada, cortada donde falta", () => {
    const o = dibujar(datos("areas", [{ nombre: "Zacatecas", datos: [80, 86], referencia: [null, 84] }]))
    const nacional = o.series.find((s: any) => s.name === NACIONAL)
    expect(nacional).toMatchObject({ type: "line", data: [null, 84], connectNulls: false })
    expect(nacional.lineStyle).toMatchObject({ color: P.ref, type: [4, 4] })
  })

  it("las barras de una serie llevan una marca gris por barra y el globo da la cifra nacional", () => {
    const o = dibujar(
      datos("barras_h", [{ nombre: "Confía", datos: [22, 21], referencia: [40, null] }], ["Gobierno estatal", "Partidos"]),
    )
    const marca = o.series.find((s: any) => s.name === NACIONAL)
    expect(marca.type).toBe("scatter")
    expect(marca.data).toEqual([{ value: [40, 0], nacional: 40 }]) // lo que falta no dibuja marca, nunca cero
    expect(valorDe({ dataIndex: 0, data: marca.data[0] }).valor).toBe(40)
    const globo = globoDeEje(P, { puntero: "shadow", colorDe: () => P.m1, unidad: "%" })
    const html = globo.formatter([{ axisValueLabel: "Gobierno estatal", seriesName: NACIONAL, dataIndex: 0, data: marca.data[0] }])
    expect(html).toContain("Nacional: <b>40</b> %")
  })

  it("con varias series no se dibuja la marca (se confundiría): queda en la tabla", () => {
    const d = datos("lineas", [
      { nombre: "Agua", datos: [50, 49], referencia: [55, 54] },
      { nombre: "Policía", datos: [20, 22], referencia: [30, 31] },
    ])
    expect(dibujar(d).series.some((s: any) => s.name === NACIONAL)).toBe(false)
    expect(notaNacional(d)).toBe("La cifra nacional está en «Ver tabla».")
  })

  it("los múltiplos llevan su línea nacional en cada rejilla", () => {
    const o = dibujar(
      datos("multiples", [
        { nombre: "Desocupación", datos: [2.7, 2.5], referencia: [2.6, 2.7] },
        { nombre: "Informalidad", datos: [60, 61], referencia: [] },
      ]),
    )
    const nacionales = o.series.filter((s: any) => s.name === NACIONAL)
    expect(nacionales).toHaveLength(1)
    expect(nacionales[0]).toMatchObject({ xAxisIndex: 0, yAxisIndex: 0, data: [2.6, 2.7] })
  })

  it("la nota de la tarjeta dice dónde está la cifra nacional, y nada si no la hay", () => {
    expect(notaNacional(datos("lineas", [{ nombre: "T", datos: [1, 2], referencia: [3, 4] }]))).toBe(
      "La marca gris es la cifra nacional.",
    )
    expect(notaNacional(datos("dona", [{ nombre: "T", datos: [1, 2], referencia: [3, 4] }]))).toBe(
      "La cifra nacional está en «Ver tabla».",
    )
    expect(notaNacional(datos("lineas", [{ nombre: "T", datos: [1, 2], referencia: [] }]))).toBeNull()
  })

  it("la cuadrícula escribe la cifra nacional debajo", () => {
    render(<Cuadricula datos={datos("cuadricula", [{ nombre: "Inseguro", datos: [75.5], referencia: [74] }], ["Total"])} periodo="2026" />)
    expect(screen.getByText("Nacional: 74 de cada 100")).toBeInTheDocument()
  })

  it("«Ver tabla» agrega la columna nacional", () => {
    const tarjeta = {
      titulo: "Víctimas",
      unidad: "por 100 mil",
      eje: "periodo",
      categorias: ["2024", "2025"],
    } as unknown as TarjetaDatos
    const variante = { periodo: null, series: [{ nombre: "Zacatecas", datos: ["15000", "15733.2"], dato_ids: [1, 2], referencia: ["24000", "23472.5"] }] }
    render(<TablaDatos tarjeta={tarjeta} variante={variante} />)
    expect(screen.getByRole("columnheader", { name: "Nacional" })).toBeInTheDocument()
    const fila = screen.getByRole("row", { name: /2025/ })
    expect(within(fila).getAllByRole("cell").map((c) => c.textContent)).toEqual(["15,733.2", "23,472.5"])
  })
})
