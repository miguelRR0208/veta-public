/**
 * Vistas de impresión de la conversación (E9, sesión 4; decisiones del 11 nov): el reporte semanal abre con lo
 * que se dice del candidato y la ficha de rival con su perfil y actividad; 3 elementos por sección con «y n
 * más»; cada cita con su liga al original; la nota R10 y el medio propio aparte. Los datos tienen la forma de lo
 * que arma el backend (`entregables.aplicacion.contenido`).
 */
import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Impresion } from "../../src/impresion/Impresion"
import type { DatosImpresion } from "../../src/impresion/tipos"

const ENCABEZADO = {
  campana: "Campaña A",
  fecha: "2026-11-11",
  fecha_texto: "11 de noviembre de 2026",
  marca: "USO INTERNO · Campaña A · 11 de noviembre de 2026",
  destinatario: "Equipo de campaña",
}
const NOTA = "Señales de quien publica (actores y medios), no medición de opinión ni encuesta (R10)."
const COMUNES = { formato: "pdf", encabezado: ENCABEZADO, fuentes: ["Medio: Medio A"], estimado: false }
const conteo = (afirmaciones: number, medio_propio = 0) => ({
  afirmaciones,
  documentos: afirmaciones,
  medio_propio,
  independientes: afirmaciones - medio_propio,
})
const cita = (n: number, actor = "Actor B") => ({
  clave: `lote_001-00${n}`,
  actor,
  tipo: "ataque",
  forma: n === 1 ? "cita_directa" : "parafrasis",
  texto: `Texto de la afirmación ${n}`,
  medio: "Medio A",
  medio_propio: false,
  fecha: "2026-10-20",
  localizador: "§1",
  enlace: `https://a.mx/${n}#:~:text=Texto`,
  municipios: ["Fresnillo"],
  verificacion: "por_verificar_fuente",
})

const REPORTE = {
  ...COMUNES,
  tipo: "reporte_semanal",
  titulo: "Reporte semanal · del 19 de octubre de 2026 al 25 de octubre de 2026",
  semana: { inicio: "2026-10-19", fin: "2026-10-25" },
  nota: NOTA,
  base: conteo(6, 1),
  candidato: {
    actor: "Actor A",
    dicen_de: conteo(5, 1),
    por_actor: [{ actor: "Actor B", ...conteo(5, 1) }],
    por_tipo: { ataque: 5 },
    citas: [cita(1), cita(2), cita(3)],
    citas_mas: 2,
    dice: conteo(1),
  },
  alertas: [
    {
      alcance: "estatal",
      dimension: "sobre",
      sujeto: "Actor A",
      municipio: null,
      inicio: "2026-10-19",
      fin: "2026-10-25",
      conteo: 5,
      previos: [1, 0],
      promedio: "0.5",
      medio_propio: 1,
    },
  ],
  alertas_mas: 0,
  regla_alerta: { umbral: "2", semanas_previas: 2, minimo: 3, semanas_municipio: 4 },
  hallazgos: [],
  hallazgos_mas: 0,
  rivales: [
    { actor: "Actor B", dice: conteo(5), temas: [{ tema: "Agua", afirmaciones: 3 }], ataques: [{ blanco: "Actor A", afirmaciones: 5 }], defensas: [], citas: [cita(1)], citas_mas: 4 },
  ],
  propuestas: [],
  propuestas_mas: 0,
  encuestas: [],
} satisfies DatosImpresion

const FICHA = {
  ...COMUNES,
  tipo: "ficha_rival",
  titulo: "Ficha de rival · Actor B",
  actor: "Actor B",
  candidato: "Actor A",
  periodo: { inicio: "2026-08-13", fin: "2026-11-11" },
  nota: NOTA,
  comparabilidad: { comparable: false, texto: "Comparación desigual: las fuentes no son las mismas." },
  fuerza: [
    { eleccion: "Ayuntamiento 2024", demarcacion: "Municipio X", postulado_por: ["PAN", "PRI", "PRD"], porcentaje: "0.412", primero: true, estimado: false },
  ],
  dice: conteo(4),
  por_tipo: { ataque: 2, propuesta: 1, diagnostico: 1 },
  ataques: [{ blanco: "gobierno estatal", afirmaciones: 2 }],
  defensas: [],
  encuadres: [],
  citas: [cita(1)],
  citas_mas: 3,
  giras: { total: 0, municipios: [], municipios_mas: 0, con_fecha_de_publicacion: 0 },
  anuncios: [],
  propuestas: { total: 0, por_concrecion: {}, por_consolidar: 1, ejemplos: [], mas: 0 },
  temas: [
    {
      tema: "Campo",
      rival: { afirmaciones: 1, medio_propio: 0, propuestas: 0, por_consolidar: 1, concrecion: "idea_general" },
      candidato: { afirmaciones: 1, medio_propio: 0, propuestas: 0, por_consolidar: 1, concrecion: "compromiso_cifra_fecha" },
      etiquetas: ["disputado"],
    },
  ],
  hallazgos: [],
  hallazgos_mas: 0,
} satisfies DatosImpresion

const titulos = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)

describe("reporte semanal", () => {
  it("abre con lo que se dice del candidato, con la nota R10 y el medio propio aparte", () => {
    render(<Impresion datos={REPORTE} />)
    expect(titulos()[0]).toBe("Lo que se dice de Actor A")
    expect(screen.getByText(NOTA)).toBeInTheDocument()
    const seccion = screen.getByRole("region", { name: "Lo que se dice de Actor A" })
    expect(within(seccion).getByText(/1 de medio propio, que no es cobertura independiente/)).toBeInTheDocument()
    const citas = within(seccion).getByRole("list", { name: "Lo que se dice de Actor A" })
    expect(within(citas).getAllByRole("listitem")).toHaveLength(REPORTE.candidato.citas.length)
    expect(within(seccion).getByText(`y ${REPORTE.candidato.citas_mas} más en VETA`)).toBeInTheDocument()
    const ligas = within(citas).getAllByRole("link", { name: "ver el original" })
    expect(ligas[0]).toHaveAttribute("href", REPORTE.candidato.citas[0]?.enlace)
  })

  it("dice cuando una sección no tiene nada y explica la regla de la alerta", () => {
    render(<Impresion datos={{ ...REPORTE, candidato: { ...REPORTE.candidato, dicen_de: conteo(0), citas: [], citas_mas: 0 } }} />)
    expect(screen.getByText(/ningún otro actor publicó algo sobre Actor A/)).toBeInTheDocument()
    expect(screen.getByText("No se publicaron encuestas esta semana.")).toBeInTheDocument()
    expect(screen.getByText(/al menos 2 veces el promedio de las 2 semanas anteriores/)).toBeInTheDocument()
  })
})

describe("ficha de rival", () => {
  it("pone primero su fuerza electoral y la comparación tema por tema al final, con el aviso de comparabilidad", () => {
    render(<Impresion datos={FICHA} />)
    const orden = titulos()
    expect(orden[0]).toBe("Fuerza electoral")
    expect(orden.indexOf("Tema por tema frente a Actor A")).toBeGreaterThan(orden.indexOf("Sus propuestas"))
    expect(screen.getByText(FICHA.comparabilidad.texto)).toBeInTheDocument()
    // La votación viaja como fracción: se muestra en porcentaje.
    expect(screen.getByText(/41\.2 %/)).toBeInTheDocument()
    const tabla = screen.getByRole("region", { name: "Tema por tema frente a Actor A" })
    expect(within(tabla).getByText(/Compromiso con cifra y fecha/)).toBeInTheDocument()
  })
})
