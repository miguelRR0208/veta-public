import { describe, expect, it } from "vitest"

import { resumenSubida, rutaExportar, subirExtraccion } from "../../src/captura/extraccion"

const DATOS = {
  lote_id: "prensa-2026-0001",
  version_id: 7,
  estado_carga: "completa",
  filas_leidas: 4,
  filas_cargadas: 4,
  filas_detenidas: 0,
  capturados: 1,
  sin_afirmaciones: 1,
  pendientes: 0,
  terminado: true,
  avisos: [],
}

const archivo = () => new File(["zip"], "lote.zip", { type: "application/zip" })

describe("extracción de un lote por archivo (C-61)", () => {
  it("arma la ruta de exportación", () => {
    expect(rutaExportar("prensa-2026-0001")).toBe("/api/captura/lotes/prensa-2026-0001/exportar")
  })

  it("sube el archivo como multipart y devuelve lo importado", async () => {
    let recibida: Request | null = null
    const r = await subirExtraccion("prensa-2026-0001", archivo(), async (peticion) => {
      recibida = peticion
      return new Response(JSON.stringify(DATOS), { status: 200 })
    })
    expect(r).toEqual({ ok: true, datos: DATOS })
    const peticion = recibida as unknown as Request
    expect(peticion.method).toBe("POST")
    expect(peticion.url).toMatch(/\/api\/captura\/lotes\/prensa-2026-0001\/extraccion$/)
    expect(peticion.headers.get("content-type") ?? "").toContain("multipart/form-data")
    expect(await peticion.text()).toContain('name="archivo"')
  })

  it("devuelve el mensaje y los errores del servidor", async () => {
    const cuerpo = { detail: "El archivo no es la extracción de este lote", errores: ["debe empezar con «x.»"] }
    const r = await subirExtraccion("prensa-2026-0001", archivo(), async () => new Response(JSON.stringify(cuerpo), { status: 422 }))
    expect(r).toEqual({ ok: false, mensaje: cuerpo.detail, errores: cuerpo.errores })
  })

  it("avisa si no se pudo enviar", async () => {
    const r = await subirExtraccion("prensa-2026-0001", archivo(), async () => {
      throw new TypeError("sin red")
    })
    expect(r.ok).toBe(false)
  })

  it("resume lo importado en una oración", () => {
    expect(resumenSubida(DATOS)).toContain("4 de 4 filas cargadas")
    expect(resumenSubida(DATOS)).toContain("terminado")
    expect(resumenSubida({ ...DATOS, estado_carga: "parcial", terminado: false })).toContain("sigue abierto")
  })
})
