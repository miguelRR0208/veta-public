import { describe, expect, it } from "vitest"

import { RUTAS, buscarRuta, urlInicioSesion } from "../../src/navegacion/rutas"

describe("rutas de la SPA", () => {
  it("la raíz es el panorama general", () => {
    expect(buscarRuta("/")?.titulo).toBe("Panorama general")
  })

  it("el comparador es UI-05 y se construye en E7", () => {
    expect(buscarRuta("/comparar")?.ui).toBe("UI-05")
    expect(buscarRuta("/comparar")?.etapa).toBe("E7")
  })

  it("encuentra cada pantalla por su ruta, con o sin diagonal final", () => {
    expect(buscarRuta("/territorial")?.ui).toBe("UI-03")
    expect(buscarRuta("/territorial/")?.ui).toBe("UI-03")
  })

  it("una ruta desconocida no se confunde con otra", () => {
    expect(buscarRuta("/no-existe")).toBeNull()
  })

  it("las rutas son únicas y cada pantalla dice en qué etapa se construye", () => {
    const internas = RUTAS.filter((r) => !r.panel)
    expect(new Set(internas.map((r) => r.ruta)).size).toBe(internas.length)
    for (const r of internas) expect(r.etapa).toMatch(/^E\d+|^Después de E\d+/)
  })

  it("las pantallas del panel apuntan al panel de administración", () => {
    const delPanel = RUTAS.filter((r) => r.panel)
    expect(delPanel.length).toBeGreaterThan(0)
    for (const r of delPanel) expect(r.ruta.startsWith("/admin/")).toBe(true)
  })

  it("arma la dirección del inicio de sesión del panel con la ruta de regreso", () => {
    expect(urlInicioSesion("/encuestas")).toBe("/admin/login/?next=%2Fencuestas")
  })
})

