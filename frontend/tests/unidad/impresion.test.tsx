/**
 * Vistas de impresión (E5, sesión 3; decisiones de diseño del 5 nov; RT-08, R10, R11, L-14).
 * Los datos de prueba tienen la forma de lo que arma el backend (`entregables.aplicacion.contenido`).
 */
import { render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { Impresion } from "../../src/impresion/Impresion"
import { leerDatos } from "../../src/impresion/datos"
import type { DatosImpresion } from "../../src/impresion/tipos"

const ENCABEZADO = {
  campana: "Campaña A",
  fecha: "2026-11-05",
  fecha_texto: "5 de noviembre de 2026",
  marca: "USO INTERNO · Campaña A · 5 de noviembre de 2026",
  destinatario: "Equipo de gira",
}
const COMUNES = { formato: "pdf", encabezado: ENCABEZADO, fuentes: ["INEGI · Encuesta Intercensal 2025", "Medio: El Sol"], estimado: false }

const hallazgo = (n: number) => ({
  hallazgo_id: `r-${n}`,
  oracion: `Oración del hallazgo ${n}.`,
  tipo: "Extremo en el estado",
  confianza: "alta",
  caducidad: "2027-05-04",
  marcas: n === 1 ? ["estimado"] : [],
  citas: [`El Sol · publicada el 3 de octubre de 2026 · §${n}`],
  citas_mas: n === 1 ? 2 : 0,
})

const RESUMEN = {
  ...COMUNES,
  tipo: "resumen_municipal",
  titulo: "Resumen municipal · Fresnillo",
  estimado: true,
  municipio: { cvegeo: "32010", nombre: "Fresnillo", cabecera: "Fresnillo" },
  basicos: {
    poblacion: { indicador: "Población total", valor: "240532", unidad: "personas", periodo: "2025" },
    superficie_km2: "4947.6",
    localidades: 311,
  },
  destacados: [{ indicador: "Internet en la vivienda", regla: "extremo_alto", explicacion: "Lugar 1 de 58.", marcas: [] }],
  destacados_mas: 2,
  citables: [{ tema: "Conectividad", frase: "El internet pasó de 48.1 % a 75.7 %." }],
  citables_mas: 0,
  hallazgos: [hallazgo(1), hallazgo(2)],
  hallazgos_mas: 3,
  electoral: {
    eleccion: "Ayuntamiento 2024",
    ganador: "PRI",
    porcentaje_ganador: "0.412",
    segmento: "disputa",
    porcentaje_campana: "0.399",
    estimado: true,
    incompleto: false,
  },
} satisfies DatosImpresion

describe("marco común de lo impreso", () => {
  it("lleva la marca de uso interno arriba y abajo, el destinatario y las fuentes", () => {
    render(<Impresion datos={RESUMEN} />)
    const franjas = screen.getAllByText(ENCABEZADO.marca)
    expect(franjas).toHaveLength(2)
    expect(screen.getAllByText(/Para: Equipo de gira/).length).toBeGreaterThan(0)
    const fuentes = screen.getByRole("region", { name: "Fuentes" })
    expect(within(fuentes).getAllByRole("listitem").map((li) => li.textContent)).toEqual(COMUNES.fuentes)
  })

  it("hereda la marca «estimado» cuando algún dato lo es", () => {
    render(<Impresion datos={RESUMEN} />)
    expect(screen.getByText(/Lleva datos estimados/)).toBeInTheDocument()
  })

  it("avisa cuando avisa que terminó de dibujar", async () => {
    const listo = vi.fn()
    render(<Impresion datos={RESUMEN} alTerminar={listo} />)
    await vi.waitFor(() => expect(listo).toHaveBeenCalled())
  })
})

describe("resumen municipal", () => {
  it("muestra los datos básicos, los topes con «y n más» y la línea electoral", () => {
    render(<Impresion datos={RESUMEN} />)
    expect(screen.getByRole("heading", { level: 1, name: "Resumen municipal · Fresnillo" })).toBeInTheDocument()
    expect(screen.getByText("Población total")).toBeInTheDocument()
    expect(screen.getByText("y 2 más en la ficha del municipio")).toBeInTheDocument()
    expect(screen.getByText("y 3 hallazgos revisados más en la bandeja")).toBeInTheDocument()
    expect(screen.getByText(/y 2 citas más/)).toBeInTheDocument()
    const electoral = screen.getByRole("region", { name: "Elecciones" })
    expect(electoral).toHaveTextContent("Ayuntamiento 2024")
    expect(electoral).toHaveTextContent("PRI")
    expect(electoral).toHaveTextContent("Disputa")
    expect(electoral).toHaveTextContent("estimado")
    // Los porcentajes llegan como fracción (como los guarda la lectura electoral) y se imprimen por cien.
    expect(electoral).toHaveTextContent("ganó PRI con 41.2 %")
    expect(electoral).toHaveTextContent("(39.9 % ponderado")
  })

  it("sin hallazgos ni datos citables lo dice", () => {
    render(<Impresion datos={{ ...RESUMEN, hallazgos: [], hallazgos_mas: 0, citables: [], citables_mas: 0, electoral: null }} />)
    expect(screen.getByText(/Sin hallazgos revisados de este municipio/)).toBeInTheDocument()
    expect(screen.getByText(/Sin datos citables revisados/)).toBeInTheDocument()
    expect(screen.getByText(/sin elecciones de referencia/)).toBeInTheDocument()
  })
})

describe("hallazgos revisados", () => {
  it("agrupa por tipo y cita la evidencia sin copiar el texto", () => {
    const datos = {
      ...COMUNES,
      tipo: "hallazgos",
      titulo: "Hallazgos revisados",
      grupos: [
        { tipo: "extremo_estatal", nombre: "Extremo en el estado", hallazgos: [hallazgo(1)] },
        { tipo: "tema_vacio", nombre: "Tema vacío", hallazgos: [hallazgo(2), hallazgo(3)] },
      ],
      total: 3,
    } satisfies DatosImpresion
    render(<Impresion datos={datos} />)
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(
      expect.arrayContaining(["Extremo en el estado (1)", "Tema vacío (2)"]),
    )
    expect(screen.getByText(/§3/)).toBeInTheDocument()
    expect(screen.getAllByText(/Revisar antes del 4 de mayo de 2027/)).toHaveLength(3)
  })
})

describe("diagnóstico territorial", () => {
  it("cuenta los segmentos, lista los prioritarios y lleva la nota R10", () => {
    const fila = (n: number, segmento: string | null, indice: string | null) => ({
      cvegeo: `320${n}`,
      nombre: `Municipio ${n}`,
      segmento,
      indice,
      componente: indice ? "oportunidad" : null,
      cobertura: "solo_de_paso",
      estimado: n === 1,
      incompleto: false,
    })
    const municipios = [fila(10, "disputa", "80.5"), fila(11, "base", "40"), fila(12, null, null)]
    const datos = {
      ...COMUNES,
      tipo: "diagnostico",
      titulo: "Diagnóstico territorial",
      nota: "Describe patrones agregados de los municipios, no de las personas: no es pronóstico ni encuesta.",
      segmentos: { base: 1, disputa: 1, recuperable: 0, perdida: 0, sin_segmento: 1 },
      prioritarios: municipios.slice(0, 2),
      municipios,
      pesos: { oportunidad: "40", peso_electoral: "25", necesidad: "20", deficit_atencion: "15" },
      total: 3,
    } satisfies DatosImpresion
    render(<Impresion datos={datos} />)
    expect(screen.getByText(datos.nota)).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Municipios por segmento" })).toHaveTextContent("Disputa1")
    expect(within(screen.getByRole("list", { name: "Mayor prioridad" })).getAllByRole("listitem")).toHaveLength(2)
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(municipios.length + 1)
    expect(screen.getByText(/Oportunidad electoral 40/)).toBeInTheDocument()
  })
})

describe("escenario de alianza", () => {
  it("pone el marcador arriba, los supuestos y la leyenda", () => {
    const datos = {
      ...COMUNES,
      tipo: "escenarios",
      titulo: "Escenario de alianza · PRI con PAN",
      leyenda: "Escenario: no es pronóstico ni encuesta.",
      escenario: {
        nombre: "PRI con PAN",
        eleccion: "Ayuntamiento 2024",
        partidos: [
          { clave: "pri", transferencia: "100" },
          { clave: "pan", transferencia: "50" },
        ],
        reparto: "proporcional",
        supuestos: "El PAN transfiere la mitad.",
      },
      marcador: { gana: 2, no_gana: 1, total: 3 },
      estado: { gana: false, margen_votos: "-1200" },
      municipios: [
        { cvegeo: "32010", nombre: "Fresnillo", gana: true, margen_votos: "350", estimado: false },
        { cvegeo: "32017", nombre: "Guadalupe", gana: true, margen_votos: "20", estimado: true },
        { cvegeo: "32056", nombre: "Zacatecas", gana: false, margen_votos: "-80", estimado: false },
      ],
    } satisfies DatosImpresion
    render(<Impresion datos={datos} />)
    expect(screen.getByText("Gana en 2 de 3 municipios")).toBeInTheDocument()
    expect(screen.getAllByText(datos.leyenda).length).toBeGreaterThan(0)
    expect(screen.getByText(/PAN · 50 %/)).toBeInTheDocument()
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(4)
  })
})

describe("lectura de los datos inyectados", () => {
  it("toma los datos de la ventana y rechaza lo que no tiene forma de entregable", () => {
    expect(leerDatos({ __VETA_IMPRESION__: RESUMEN })).toEqual(RESUMEN)
    expect(leerDatos({})).toBeNull()
    expect(leerDatos({ __VETA_IMPRESION__: { tipo: "otro" } })).toBeNull()
  })
})
