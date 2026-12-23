/**
 * Vista de impresión del resumen informativo (E11, sesión 3; RF-M2-03; diseño del 12 nov). Informa, no sugiere
 * agenda ni qué decir: el texto fijo de la vista no lleva palabras de agenda o de mensaje (la lista es la de
 * `entregables.dominio.entregable.PALABRAS_AGENDA`). La fecha de una nota se rotula, la demanda lleva documentos,
 * medio propio y la nota R10, cada cifra lleva su fuente y su fecha, y la marca de uso interno va arriba y abajo.
 */
import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Impresion } from "../../src/impresion/Impresion"
import type { DatosImpresion } from "../../src/impresion/tipos"

const PALABRAS_AGENDA = [
  "agenda",
  "mensaje",
  "sugerimos",
  "sugerencia",
  "recomendamos",
  "recomendación",
  "recomendaciones",
  "conviene",
  "debería",
  "deberá",
  "qué decir",
  "qué hacer",
  "brief",
  "kit de discurso",
  "puntos de conversación",
  "línea discursiva",
]
const MARCA = "USO INTERNO · Campaña A · 12 de noviembre de 2026"
const NOTA = "Señal de quien publica (notas y transcripciones públicas), no encuesta ni medición de opinión (R10)."

const INFORMATIVO = {
  tipo: "resumen_informativo",
  titulo: "Resumen informativo · Municipio Uno",
  formato: "pdf",
  encabezado: {
    campana: "Campaña A",
    fecha: "2026-11-12",
    fecha_texto: "12 de noviembre de 2026",
    marca: MARCA,
    destinatario: "Equipo de gira",
  },
  fuentes: ["INEGI · Encuesta Intercensal 2025 · corte 15 de marzo de 2025", "Medio: Medio A"],
  estimado: false,
  municipio: { cvegeo: "32010", nombre: "Municipio Uno", cabecera: "Cabecera Uno" },
  basicos: {
    poblacion: { indicador: "Población total", valor: "1000", unidad: "personas", periodo: "2025", fuente: "INEGI · EIC 2025" },
    superficie_km2: "100.5",
    localidades: 12,
  },
  electoral: {
    eleccion: "Gubernatura 2021",
    ganador: "PRI",
    porcentaje_ganador: "0.41",
    segmento: "disputa",
    porcentaje_campana: "0.4",
    estimado: false,
    incompleto: false,
    fuente: "IEEZ · Cómputos 2021",
  },
  prioridad: { lugar: 3, total: 58, indice: "71.2", cobertura: "solo_de_palabra", candidato: "Actor A" },
  citables: [{ tema: "Agua", frase: "En Municipio Uno, «Agua entubada» es de 80 % en 2025 (INEGI, EIC).", fuente: "INEGI · EIC", periodo: "2025" }],
  citables_mas: 0,
  sin_cifra: ["Seguridad"],
  discurso: {
    afirmaciones: 5,
    documentos: 3,
    medio_propio: 1,
    primera: "2026-09-01",
    ultima: "2026-10-30",
    actores: [{ actor: "Actor A", afirmaciones: 4, medio_propio: 1 }],
    actores_mas: 0,
    temas: [{ tema: "Agua", afirmaciones: 3 }],
    temas_mas: 0,
    citas: [
      {
        actor: "Actor A",
        texto: "Texto de una afirmación",
        forma: "parafrasis",
        tipo: "diagnostico",
        medio: "Medio A",
        medio_propio: false,
        fecha: "2026-10-30",
        localizador: "§2",
        enlace: "https://a.mx/1",
      },
    ],
    citas_mas: 0,
  },
  demanda: {
    meses: 12,
    desde: "2025-11-12",
    hasta: "2026-11-12",
    documentos: 4,
    medio_propio: 1,
    temas: [{ tema: "Agua", documentos: 3, medio_propio: 1 }],
    temas_mas: 0,
    nota: NOTA,
  },
  visitas: {
    actor: "Actor A",
    total: 2,
    con_fecha_de_nota: 1,
    ultima: { fecha: "2026-05-04", fecha_es_publicacion: true, dias: 192 },
    recientes: [
      { fecha: "2026-05-04", fecha_es_publicacion: true, tipo: "reunion", medio: "Medio A", medio_propio: false, temas: ["Agua"] },
      { fecha: "2026-01-10", fecha_es_publicacion: false, tipo: "evento_publico", medio: "Medio P", medio_propio: true, temas: [] },
    ],
    recientes_mas: 0,
  },
} as unknown as DatosImpresion

describe("resumen informativo", () => {
  it("lleva las secciones del diseño y ninguna de agenda o de mensaje", () => {
    const { container } = render(<Impresion datos={INFORMATIVO} />)
    for (const titulo of ["Datos para citar", "Lo que se dice aquí", "Lo que se pide", "Visitas", "Fuentes"]) {
      expect(screen.getByRole("heading", { name: titulo })).toBeInTheDocument()
    }
    expect(screen.queryByRole("heading", { name: /destaca|hallazgos/i })).not.toBeInTheDocument()
    const texto = (container.textContent ?? "").toLowerCase()
    for (const palabra of PALABRAS_AGENDA) expect(texto).not.toMatch(new RegExp(`(^|[^\\p{L}])${palabra}([^\\p{L}]|$)`, "u"))
  })

  it("rotula la fecha de la nota y dice cuántos días pasaron", () => {
    render(<Impresion datos={INFORMATIVO} />)
    const visitas = screen.getByRole("region", { name: "Visitas" })
    expect(within(visitas).getByText(/la última, hace 192 días/)).toBeInTheDocument()
    expect(within(visitas).getAllByText(/\(fecha de la nota\)/).length).toBeGreaterThan(0)
    expect(within(visitas).getByText("medio propio")).toBeInTheDocument()
  })

  it("la demanda lleva documentos, medio propio y la nota R10", () => {
    render(<Impresion datos={INFORMATIVO} />)
    const pide = screen.getByRole("region", { name: "Lo que se pide" })
    expect(within(pide).getByText(NOTA)).toBeInTheDocument()
    expect(within(pide).getByText(/4 documentos \(1 de medio propio\) en los últimos 12 meses/)).toBeInTheDocument()
  })

  it("una frase sin fuente ni periodo los lleva aparte", () => {
    const sinFuente = {
      ...INFORMATIVO,
      citables: [{ tema: "Agua", frase: "Frase sin datos.", fuente: "INEGI · EIC", periodo: "2025" }],
    } as unknown as DatosImpresion
    render(<Impresion datos={sinFuente} />)
    expect(screen.getByText(/\(INEGI · EIC, 2025\)/)).toBeInTheDocument()
  })

  it("cada cifra con su fuente y su fecha; prioridad, cobertura y marca", () => {
    render(<Impresion datos={INFORMATIVO} />)
    const citar = screen.getByRole("region", { name: "Datos para citar" })
    // La frase ya trae su fuente y su periodo: no se repiten; una frase sin ellos los lleva aparte.
    expect(within(citar).getByText(/«Agua entubada» es de 80 % en 2025 \(INEGI, EIC\)/)).toBeInTheDocument()
    expect(within(citar).queryByText("(INEGI · EIC, 2025)")).not.toBeInTheDocument()
    expect(within(citar).getByText("Sin cifra municipal revisada: Seguridad.")).toBeInTheDocument()
    expect(screen.getByText(/INEGI · EIC 2025/)).toBeInTheDocument()
    expect(screen.getByText(/Prioridad de la campaña: lugar/)).toHaveTextContent("lugar 3 de 58")
    expect(screen.getByText("Solo de palabra")).toBeInTheDocument()
    expect(screen.getAllByText(MARCA)).toHaveLength(2)
  })
})
