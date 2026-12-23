import { describe, expect, it } from "vitest"

import { asuntosDelTema } from "../../src/captura/asuntos"

const a = (nombre: string, grupo: string | null) => ({ clave: nombre, nombre, grupo })
const ASUNTOS = [a("Falta de agua", "agua"), a("Robos en la colonia", "seguridad"), a("Falta de agua", "seguridad"), a("Pipas tardan", "agua")]

describe("asuntosDelTema", () => {
  it("solo los del tema elegido", () => {
    expect(asuntosDelTema(ASUNTOS, "agua")).toEqual(["Falta de agua", "Pipas tardan"])
  })

  it("sin tema ofrece todos, sin repetir", () => {
    expect(asuntosDelTema(ASUNTOS, "")).toEqual(["Falta de agua", "Robos en la colonia", "Pipas tardan"])
  })

  it("un tema sin asuntos no sugiere nada", () => {
    expect(asuntosDelTema(ASUNTOS, "empleo")).toEqual([])
  })
})
