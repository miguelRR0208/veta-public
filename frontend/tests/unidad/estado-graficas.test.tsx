import { readFileSync } from "node:fs"

import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { crearCliente } from "../../src/api/cliente"
import { coloresDeSerie, metalico, mezcla, PALETA_BASE, porConcepto, tintaSobre } from "../../src/estado/colores"
import type { TarjetaDatos } from "../../src/estado/datos"
import { Cuadricula, Medidor, Segmentos } from "../../src/estado/graficas/GraficasHtml"
import { aDatos, type DatosGrafica, esGraficaHtml, numero, opcion, sinValores } from "../../src/estado/graficas/opciones"
import { topeRedondo } from "../../src/estado/graficas/opciones/base"
import { MiEstado } from "../../src/estado/MiEstado"
import { CLAVE_TEMA, leerModo, resolverTema, siguienteModo } from "../../src/estado/tema"
import { contraste } from "../../src/tema/contraste"
import { responderTipos, SECCION_TIPOS } from "../datos-estado-tipos"

// La envoltura de ECharts necesita un lienzo de verdad: aquí se cambia por una imagen que dice lo que recibió.
vi.mock("../../src/estado/graficas/GraficaEstado", () => ({
  GraficaEstado: ({ descripcion, valores, tema }: { descripcion: string; valores: boolean; tema: string }) => (
    <div role="img" aria-label={descripcion} data-valores={String(valores)} data-tema={tema} />
  ),
}))

// La hoja de estilos de la pantalla, como texto: de ahí salen los colores cuyo contraste se comprueba.
const hoja = readFileSync("src/estado/estado.css", "utf8")

// Datos sintéticos (tests/datos-estado-tipos.ts): ninguna cifra es real.
const P = PALETA_BASE
const tarjeta = (clave: string) => SECCION_TIPOS.tarjetas.find((t) => t.clave === clave) as unknown as TarjetaDatos
const datosDe = (clave: string, periodo = 0): DatosGrafica => {
  const t = tarjeta(clave)
  return aDatos(t, t.variantes[periodo]!)
}
const contexto = (ancho = 800, alto = 300, valores = false) => ({ paleta: P, ancho, alto, valores, animar: false })

/* eslint-disable @typescript-eslint/no-explicit-any -- las opciones de ECharts son objetos abiertos */
const dibujar = (clave: string, ancho = 800, alto = 300, valores = false): any => opcion(datosDe(clave), contexto(ancho, alto, valores))
const valorDe = (dato: any): number | null => (dato !== null && typeof dato === "object" ? dato.value : dato)

describe("colores de Mi estado", () => {
  it("mezcla dos colores y elige tinta legible sobre un fondo", () => {
    expect(mezcla("#000000", "#ffffff", 1)).toBe("#000000")
    expect(mezcla("#000000", "#ffffff", 0)).toBe("#ffffff")
    expect(mezcla("#000000", "#ffffff", 0.5)).toBe("#808080")
    expect(tintaSobre("#1a6b3c")).toBe("#FFFFFF")
    expect(tintaSobre("#dce2e9")).toBe("#1A222D")
  })

  it("un concepto lleva el mismo color en cualquier gráfica y lo desconocido toma uno que la gráfica no usa", () => {
    const a = porConcepto(["Inseguridad y delincuencia", "Corrupción", "Otra cosa"], P)
    const b = porConcepto(["Algo más", "corrupción ", "INSEGURIDAD Y DELINCUENCIA"], P)
    expect(a.slice(0, 2)).toEqual([P.k.seg, P.k.anti])
    expect([b[2], b[1]]).toEqual([P.k.seg, P.k.anti])
    expect([P.k.seg, P.k.anti]).not.toContain(a[2])
    expect(new Set(porConcepto(["Uno", "Dos", "Tres"], P)).size).toBe(3)
  })

  it("los colores de las series siguen la regla de la tarjeta", () => {
    expect(coloresDeSerie("tema", P, 1)).toEqual([P.m1])
    expect(coloresDeSerie("tema", P, 2).at(-1)).toBe(P.m1) // el periodo más reciente, el más intenso
    expect(coloresDeSerie("sexo", P, 2)).toEqual(P.sexo)
    expect(coloresDeSerie("categorias", P, 3)).toEqual(P.cat)
    expect(coloresDeSerie("ordinal", P, 4)[0]).toBe(P.m1)
    expect(coloresDeSerie("concepto", P, 2)).toHaveLength(2)
  })

  it("el acabado metálico empieza en el color y se aclara: no cambia el dato", () => {
    const g = metalico("#a01b44", P, true)
    expect(g.colorStops[0]).toEqual({ offset: 0, color: "#a01b44" })
    expect([g.x, g.y, g.x2, g.y2]).toEqual([0, 0, 1, 0])
    expect([metalico("#a01b44", P, false).y, metalico("#a01b44", P, true, true).x]).toEqual([1, 1])
  })
})

describe("de la tarjeta a los datos de la gráfica", () => {
  it("el texto decimal pasa a número y lo que falta queda en null, nunca en cero", () => {
    expect([numero("12.50"), numero("0"), numero(null), numero(""), numero("abc")]).toEqual([12.5, 0, null, null, null])
    const d = datosDe("problemas")
    expect(d.series[1]?.datos).toEqual([61.2, 48.4, 33, null, 12.5])
    expect(d.enColumnas).toBe(true)
    expect(sinValores(datosDe("vacia"))).toBe(true)
    expect(sinValores(d)).toBe(false)
    expect(["medidor", "cuadricula", "segmentos", "dona"].map((t) => esGraficaHtml(t as never))).toEqual([true, true, true, false])
  })

  it("el tope de un eje simétrico es redondo y cubre el valor mayor", () => {
    expect(topeRedondo(13.1)).toEqual({ tope: 15, paso: 5 })
    expect(topeRedondo(4.4)).toEqual({ tope: 6, paso: 2 })
    expect(topeRedondo(0.27)).toEqual({ tope: 0.3, paso: 0.1 })
    expect(topeRedondo(980)).toEqual({ tope: 1000, paso: 500 })
    expect(topeRedondo(0)).toBeNull()
  })

  it("la gráfica lleva los mismos valores que la tabla, en el mismo orden", () => {
    for (const clave of ["problemas", "unidades", "alfabetismo", "ingresos", "servicios", "carencia", "desocupacion"]) {
      const t = tarjeta(clave)
      const o = dibujar(clave)
      t.variantes[0]!.series.forEach((serie, i) => {
        expect(o.series[i].name, clave).toBe(serie.nombre)
        expect(o.series[i].data.map(valorDe), clave).toEqual(serie.datos.map(numero))
      })
      const eje = [o.xAxis, o.yAxis].flat().find((e: any) => e.type === "category")
      expect(eje.data, clave).toEqual(t.categorias)
    }
  })
})

describe("opciones de las gráficas", () => {
  it("barras horizontales por concepto: cada barra con el color de su ámbito y el periodo anterior más claro", () => {
    const o = dibujar("problemas")
    expect(o.yAxis.type).toBe("category")
    expect(o.yAxis.inverse).toBe(true) // la primera categoría, arriba
    const [anterior, reciente] = o.series // de la más antigua a la más reciente, que es la más intensa
    expect(reciente.data[0].itemStyle.color.colorStops[0].color).toBe(P.k.seg)
    expect(reciente.data[1].itemStyle.color.colorStops[0].color).toBe(P.k.anti)
    expect(anterior.data[0].itemStyle.color.colorStops[0].color).toBe(mezcla(P.k.seg, P.tarjeta, 0.68))
    expect(reciente.data[3].value).toBeNull() // sin dato: no hay barra
    expect(reciente.stack).toBeUndefined()
    expect(o.legend).toBeDefined()
  })

  it("el globo dice «Sin dato» donde falta el valor y escapa los nombres", () => {
    const o = dibujar("problemas")
    const texto = o.tooltip.formatter([
      { axisValueLabel: "Pobreza <b>", seriesName: "2023", seriesIndex: 0, dataIndex: 3, data: { value: 27 } },
      { axisValueLabel: "Pobreza <b>", seriesName: "2025", seriesIndex: 1, dataIndex: 3, data: { value: null } },
    ])
    expect(texto).toContain("Pobreza &lt;b&gt;")
    expect(texto).toContain("2025: Sin dato")
    expect(texto).toContain("2023: <b>27</b> %")
  })

  it("barras verticales de un tema: una serie con el color del tema y su cifra a la vista", () => {
    const o = dibujar("alfabetismo")
    expect(o.xAxis.type).toBe("category")
    expect(o.series[0].itemStyle.color.colorStops[0].color).toBe(P.m1)
    expect(o.series[0].label.show).toBe(true)
    expect(o.legend).toBeUndefined()
  })

  it("apiladas: se apilan y conservan el hueco de lo que falta", () => {
    const horizontales = dibujar("unidades")
    expect(horizontales.series.every((s: any) => s.stack === "total")).toBe(true)
    expect(horizontales.series[2].data[1]).toBeNull()
    expect(horizontales.yAxis.type).toBe("category")
    const porPeriodo = dibujar("ingresos")
    expect(porPeriodo.xAxis.type).toBe("category")
    expect(porPeriodo.series[2].data[2]).toBeNull()
    expect(porPeriodo.color).toEqual(P.cat)
  })

  it("apiladas al 100 %: cada categoría suma 100 y el globo conserva el valor original", () => {
    const o = dibujar("frecuencia")
    expect(o.xAxis.max).toBe(100)
    for (const j of [0, 1, 2]) expect(o.series.reduce((s: number, x: any) => s + x.data[j].value, 0)).toBeCloseTo(100)
    expect(o.series[0].data[0]).toEqual({ value: 40, original: 40 })
    expect(o.series[0].data[2]).toEqual({ value: 10, original: 10 })
    const texto = o.tooltip.formatter([{ axisValueLabel: "Grupo B", seriesName: "Mucho", seriesIndex: 0, dataIndex: 1, data: o.series[0].data[1] }])
    expect(texto).toContain("<b>25</b> % (25 miles)")
    expect(o.series[0].label.formatter({ dataIndex: 0, data: { value: 40 } })).toBe("40 %")
    expect(o.series[0].label.formatter({ dataIndex: 2, data: { value: 10 } })).toBe("") // muy angosta para la cifra
    expect(dibujar("frecuencia", 800, 300, true).series[0].label.formatter({ dataIndex: 2, data: { value: 10 } })).toBe("10 %")
  })

  it("líneas: un periodo sin dato corta la línea y cada serie lleva su forma", () => {
    const o = dibujar("servicios")
    expect(o.series[1].data[1]).toBeNull()
    expect(o.series.every((s: any) => s.connectNulls === false)).toBe(true)
    expect(new Set(o.series.map((s: any) => s.symbol)).size).toBe(3)
    expect(o.yAxis.max).toBe(10)
    expect(o.series[0].endLabel.show).toBe(true)
    expect(dibujar("servicios", 390).series[0].endLabel.show).toBe(false) // en el teléfono solo la leyenda
    expect(dibujar("servicios", 800, 300, true).series[0].label.show).toBe(true)
  })

  it("áreas: parten de cero y solo la primera serie se rellena", () => {
    const o = dibujar("carencia")
    expect(o.yAxis.min).toBe(0)
    expect(o.series[0].areaStyle).toBeDefined()
    expect(o.series[0].lineStyle.color).toBe(P.m1)
  })

  it("múltiplos: una rejilla y una escala por serie, con el último valor que sí existe", () => {
    const o = dibujar("desocupacion", 1000, 300)
    expect(o.grid).toHaveLength(2)
    expect(o.yAxis.every((y: any) => y.scale === true)).toBe(true)
    expect(o.title.map((t: any) => t.subtext)).toEqual(["2.5 % en 2025", "60.4 % en 2024"])
    expect(o.grid[0].width).toBeDefined() // lado a lado en una tarjeta ancha
    const enTelefono = dibujar("desocupacion", 358, 300)
    expect(enTelefono.grid[0].width).toBeUndefined() // apilados
    expect(enTelefono.grid[1].top).toBeGreaterThan(enTelefono.grid[0].top)
  })

  it("pirámide: hombres a la izquierda, eje simétrico y cifras siempre en positivo", () => {
    const o = dibujar("piramide", 800, 400, true)
    expect(o.series[0].data).toEqual([-13.1, -12.4, -10.2, -7.9, -5.1])
    expect(o.series[1].data).toEqual([12.7, 12.9, 11, 8.6, 6.1])
    expect(o.xAxis.min).toBe(-o.xAxis.max)
    expect([o.xAxis.max, o.xAxis.interval]).toEqual([15, 5]) // tope redondo: marcas limpias a los dos lados
    expect(o.xAxis.axisLabel.formatter(-10)).toBe("10")
    expect(o.series[0].label.formatter({ dataIndex: 0, value: -13.1 })).toBe("13.1")
    expect(o.color).toEqual(P.sexo)
    const texto = o.tooltip.formatter([{ axisValueLabel: "0-14", seriesName: "Hombres", seriesIndex: 0, dataIndex: 0, value: -13.1 }])
    expect(texto).toContain("Hombres: <b>13.1</b> %")
  })

  it("dona: lo que no tiene dato no entra al anillo y el centro dice el total o la parte mayor", () => {
    const total = dibujar("composicion")
    expect(total.series[0].data.map((p: any) => p.name)).toEqual(["Parte A", "Parte B", "Parte C"])
    expect(total.graphic[0].style.text).toBe("{a|29.3}\n{b|miles de mdp}")
    expect(total.legend.formatter("Parte A")).toBe("Parte A  55.3 %")
    const mayor = dibujar("urbana")
    expect(mayor.graphic[0].style.text).toBe("{a|62.5 %}\n{b|urbana}")
    expect(dibujar("urbana", 800).legend.orient).toBe("vertical")
    expect(dibujar("urbana", 358).legend.orient).toBe("horizontal")
  })
})

describe("gráficas en HTML", () => {
  it("medidor: una pista por categoría; lo que falta dice «sin dato» y no dibuja barra", () => {
    render(<Medidor datos={datosDe("confianza")} />)
    expect(screen.getByRole("img", { name: "Institución A: 7.4 de 10" }).querySelector("i")).toHaveStyle({ width: "74%" })
    expect(screen.getByRole("img", { name: "Institución C: sin dato" }).querySelector("i")).toBeNull()
    expect(screen.getByText("5.0")).toBeInTheDocument()
  })

  it("cuadrícula: enciende tantos cuadros de 100 como el porcentaje redondeado", () => {
    const { container } = render(<Cuadricula datos={datosDe("percepcion")} periodo="2025" />)
    expect(screen.getByRole("img", { name: "67 de cada 100" })).toBeInTheDocument()
    expect(container.querySelectorAll(".est-cuadricula i")).toHaveLength(100)
    expect(container.querySelectorAll(".est-cuadricula i.on")).toHaveLength(67)
    expect(screen.getByText("67.4")).toBeInTheDocument()
    expect(screen.getByText(/de cada 100 · 2025/)).toBeInTheDocument()
  })

  it("segmentos: cada parte con su valor y su porcentaje del total", () => {
    render(<Segmentos datos={datosDe("escuelas")} />)
    expect(screen.getByRole("img", { name: /total 500 planteles/ })).toBeInTheDocument()
    const filas = screen.getAllByRole("listitem").map((li) => li.textContent)
    expect(filas).toEqual(["Sostenimiento A30060 %", "Sostenimiento B15030 %", "Sostenimiento C5010 %", "Total500100 %"])
  })
})

describe("modo claro y oscuro", () => {
  it("automático sigue al sistema y la elección se guarda en el navegador", () => {
    expect(resolverTema("auto", true)).toBe("oscuro")
    expect(resolverTema("auto", false)).toBe("claro")
    expect(resolverTema("claro", true)).toBe("claro")
    expect([siguienteModo("auto"), siguienteModo("claro"), siguienteModo("oscuro")]).toEqual(["claro", "oscuro", "auto"])
    window.localStorage.setItem(CLAVE_TEMA, "oscuro")
    expect(leerModo()).toBe("oscuro")
    window.localStorage.setItem(CLAVE_TEMA, "morado")
    expect(leerModo()).toBe("auto")
    window.localStorage.removeItem(CLAVE_TEMA)
  })
})

describe("contraste de los colores de Mi estado (WCAG 2)", () => {
  const bloque = (selector: string) => {
    const inicio = hoja.indexOf(`${selector} {`)
    expect(inicio, selector).toBeGreaterThanOrEqual(0)
    return hoja.slice(inicio, hoja.indexOf("}", inicio))
  }
  const variable = (css: string, nombre: string) => new RegExp(`${nombre}:\\s*(#[0-9a-f]{6})`, "i").exec(css)?.[1] ?? ""
  const claro = bloque("\n.mi-estado")
  const oscuro = bloque('.mi-estado[data-tema="oscuro"]')
  const temas = [...hoja.matchAll(/\.mi-estado \.t-(\w+) \{ --t: (#[0-9a-f]{6}); --t2: (#[0-9a-f]{6}); --t3: (#[0-9a-f]{6}); \}/g)]

  it("la fila de subtemas (franja clara, opción C) se lee en los dos modos", () => {
    expect(contraste(variable(claro, "--i-sub-tinta"), variable(claro, "--i-sub-fondo"))).toBeGreaterThanOrEqual(7)
    expect(contraste(variable(oscuro, "--i-sub-tinta"), variable(oscuro, "--i-sub-fondo"))).toBeGreaterThanOrEqual(7)
    // En claro las dos filas se distinguen por claridad (la de temas es grafito).
    expect(contraste(variable(claro, "--i-sub-fondo"), "#1b232e")).toBeGreaterThanOrEqual(7)
  })

  it("el texto blanco se lee sobre el color profundo de los ocho temas (subtema activo, bandas, periodo activo)", () => {
    expect(temas).toHaveLength(8)
    for (const [, tema, profundo] of temas) expect(contraste("#ffffff", profundo!), tema).toBeGreaterThanOrEqual(4.5)
  })

  it("el acento de cada tema se lee como texto sobre la tarjeta: el profundo en claro, el claro en oscuro", () => {
    for (const [, tema, profundo, , tonoClaro] of temas) {
      expect(contraste(profundo!, variable(claro, "--tarjeta")), `${tema} en claro`).toBeGreaterThanOrEqual(4.5)
      expect(contraste(tonoClaro!, variable(oscuro, "--tarjeta")), `${tema} en oscuro`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it("las tintas del modo oscuro se leen sobre la tarjeta y el lienzo", () => {
    for (const fondo of ["--tarjeta", "--lienzo", "--suave"]) {
      expect(contraste(variable(oscuro, "--tinta"), variable(oscuro, fondo)), fondo).toBeGreaterThanOrEqual(7)
      expect(contraste(variable(oscuro, "--tinta2"), variable(oscuro, fondo)), fondo).toBeGreaterThanOrEqual(4.5)
    }
    expect(contraste(variable(oscuro, "--ambar-texto"), variable(oscuro, "--tarjeta"))).toBeGreaterThanOrEqual(4.5)
    expect(contraste(variable(oscuro, "--enlace"), variable(oscuro, "--tarjeta"))).toBeGreaterThanOrEqual(4.5)
  })

  it("la paleta que usan las pruebas es la del modo claro de la hoja de estilos", () => {
    expect(variable(claro, "--c1")).toBe(P.cat[0])
    expect(variable(claro, "--k-seg")).toBe(P.k.seg)
    expect(variable(claro, "--sexo-m")).toBe(P.sexo[1])
    expect(variable(claro, "--rejilla")).toBe(P.rejilla)
  })
})

describe("tarjetas con gráfica", () => {
  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn()
    window.localStorage.removeItem(CLAVE_TEMA)
    vi.stubGlobal(
      "fetch",
      vi.fn(async (entrada: RequestInfo | URL) => {
        const json = responderTipos(new URL(entrada instanceof Request ? entrada.url : String(entrada), "http://localhost"))
        return json === null ? new Response("{}", { status: 404 }) : Response.json(json)
      }),
    )
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    window.localStorage.removeItem(CLAVE_TEMA)
  })

  async function montar() {
    render(<MiEstado api={crearCliente()} />)
    const tarjetaProblemas = await screen.findByRole("article", { name: "Muestra problemas" })
    await within(tarjetaProblemas).findByRole("img", { name: /Gráfica:/ }) // la sección ya llegó
    return tarjetaProblemas
  }

  it("con datos muestra la gráfica; «Ver tabla» la cambia por sus valores y de regreso", async () => {
    const usuario = userEvent.setup()
    const tarjetaProblemas = await montar()
    const grafica = await within(tarjetaProblemas).findByRole("img", { name: "Gráfica: Muestra problemas, 2025. Use «Ver tabla» para los valores." })
    expect(grafica).toHaveAttribute("data-valores", "false")
    expect(within(tarjetaProblemas).queryByRole("table")).not.toBeInTheDocument()
    await usuario.click(within(tarjetaProblemas).getByRole("button", { name: "Ver tabla" }))
    expect(within(tarjetaProblemas).getByRole("table", { name: /Muestra problemas, 2025/ })).toBeInTheDocument()
    expect(within(tarjetaProblemas).queryByRole("img")).not.toBeInTheDocument()
    expect(within(tarjetaProblemas).queryByRole("button", { name: "Mostrar valores" })).not.toBeInTheDocument()
    await usuario.click(within(tarjetaProblemas).getByRole("button", { name: "Ver gráfica" }))
    expect(await within(tarjetaProblemas).findByRole("img")).toBeInTheDocument()
  })

  it("«Mostrar valores» se enciende y se apaga, y el periodo cambia la gráfica sin pedir nada", async () => {
    const usuario = userEvent.setup()
    const tarjetaProblemas = await montar()
    await within(tarjetaProblemas).findByRole("img")
    const boton = within(tarjetaProblemas).getByRole("button", { name: "Mostrar valores" })
    expect(boton).toHaveAttribute("aria-pressed", "false")
    await usuario.click(boton)
    expect(within(tarjetaProblemas).getByRole("button", { name: "Ocultar valores" })).toHaveAttribute("aria-pressed", "true")
    expect(within(tarjetaProblemas).getByRole("img")).toHaveAttribute("data-valores", "true")
    const pedidas = vi.mocked(fetch).mock.calls.length
    await usuario.click(within(tarjetaProblemas).getByRole("button", { name: "2023" }))
    expect(within(tarjetaProblemas).getByRole("img", { name: /Muestra problemas, 2023/ })).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls).toHaveLength(pedidas)
  })

  it("los múltiplos dicen cuántas rejillas llevan, para reservar su alto cuando se apilan", async () => {
    await montar()
    const multiples = screen.getByRole("article", { name: "Muestra desocupacion" })
    const lienzo = (await within(multiples).findByRole("img", { name: /Gráfica:/ })).parentElement
    expect(lienzo).toHaveClass("est-multiples")
    expect(lienzo?.style.getPropertyValue("--rejillas")).toBe("2")
    expect(screen.getByRole("article", { name: "Muestra servicios" }).querySelector(".est-multiples")).toBeNull()
  })

  it("las gráficas en HTML no llevan «Mostrar valores» pero sí su tabla", async () => {
    const usuario = userEvent.setup()
    await montar()
    const medidor = screen.getByRole("article", { name: "Muestra confianza" })
    expect(within(medidor).getByRole("img", { name: "Institución A: 7.4 de 10" })).toBeInTheDocument()
    expect(within(medidor).queryByRole("button", { name: "Mostrar valores" })).not.toBeInTheDocument()
    await usuario.click(within(medidor).getByRole("button", { name: "Ver tabla" }))
    expect(within(medidor).getByRole("table")).toBeInTheDocument()
    const cuadricula = screen.getByRole("article", { name: "Muestra percepcion" })
    await usuario.click(within(cuadricula).getByRole("button", { name: "2024" }))
    expect(within(cuadricula).getByRole("img", { name: "71 de cada 100" })).toBeInTheDocument()
    expect(within(screen.getByRole("article", { name: "Muestra escuelas" })).getByText("60 %")).toBeInTheDocument()
  })

  it("un periodo sin ningún valor lo dice en lugar de dibujar una gráfica vacía", async () => {
    await montar()
    const vacia = screen.getByRole("article", { name: "Muestra vacia" })
    expect(within(vacia).getByText("Sin dato en este periodo.")).toBeInTheDocument()
    expect(within(vacia).queryByRole("img")).not.toBeInTheDocument()
    expect(within(vacia).getByRole("button", { name: "Ver tabla" })).toBeInTheDocument()
  })

  it("el botón de tema recorre automático, claro y oscuro, lo guarda y avisa a las gráficas", async () => {
    const usuario = userEvent.setup()
    const tarjetaProblemas = await montar()
    const pantalla = tarjetaProblemas.closest(".mi-estado")
    expect(pantalla).toHaveAttribute("data-tema", "claro") // automático, y el sistema de la prueba es claro
    await usuario.click(screen.getByRole("button", { name: "Tema: automático" }))
    expect(screen.getByRole("button", { name: "Tema: claro" })).toBeInTheDocument()
    await usuario.click(screen.getByRole("button", { name: "Tema: claro" }))
    expect(pantalla).toHaveAttribute("data-tema", "oscuro")
    expect(window.localStorage.getItem(CLAVE_TEMA)).toBe("oscuro")
    expect(await within(tarjetaProblemas).findByRole("img")).toHaveAttribute("data-tema", "oscuro")
    await usuario.click(screen.getByRole("button", { name: "Tema: oscuro" }))
    expect(pantalla).toHaveAttribute("data-tema", "claro")
    expect(window.localStorage.getItem(CLAVE_TEMA)).toBeNull()
  })

  it("la elección guardada se respeta al volver a entrar", async () => {
    window.localStorage.setItem(CLAVE_TEMA, "oscuro")
    const tarjetaProblemas = await montar()
    expect(tarjetaProblemas.closest(".mi-estado")).toHaveAttribute("data-tema", "oscuro")
    expect(screen.getByRole("button", { name: "Tema: oscuro" })).toBeInTheDocument()
  })
})
