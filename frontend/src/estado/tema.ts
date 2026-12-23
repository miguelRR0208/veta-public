/**
 * Modo claro u oscuro de «Mi estado» (decisión 6 del 14 nov): solo dentro de esta pantalla. La elección
 * (automático, claro, oscuro) se guarda en el navegador; en automático manda el sistema. Ninguna otra pantalla
 * cambia: los tokens oscuros viven en `.mi-estado[data-tema="oscuro"]`.
 */
import { createContext, useCallback, useEffect, useState } from "react"

export const MODOS = ["auto", "claro", "oscuro"] as const
export type ModoTema = (typeof MODOS)[number]
export type Tema = "claro" | "oscuro"

export const CLAVE_TEMA = "veta.mi-estado.tema"
export const NOMBRE_MODO: Record<ModoTema, string> = { auto: "automático", claro: "claro", oscuro: "oscuro" }

/** El modo ya resuelto, para que cada gráfica se vuelva a dibujar al cambiar. */
export const ContextoTema = createContext<Tema>("claro")

const SISTEMA_OSCURO = "(prefers-color-scheme: dark)"

export function leerModo(): ModoTema {
  try {
    const guardado = window.localStorage.getItem(CLAVE_TEMA)
    return MODOS.find((m) => m === guardado) ?? "auto"
  } catch {
    return "auto" // almacenamiento bloqueado: se queda en automático
  }
}

function guardarModo(modo: ModoTema) {
  try {
    if (modo === "auto") window.localStorage.removeItem(CLAVE_TEMA)
    else window.localStorage.setItem(CLAVE_TEMA, modo)
  } catch {
    // sin almacenamiento la elección vale solo mientras la pantalla esté abierta
  }
}

const sistemaOscuro = () => typeof window.matchMedia === "function" && window.matchMedia(SISTEMA_OSCURO).matches

export const siguienteModo = (modo: ModoTema): ModoTema => MODOS[(MODOS.indexOf(modo) + 1) % MODOS.length] ?? "auto"

export const resolverTema = (modo: ModoTema, oscuroEnSistema: boolean): Tema =>
  modo === "auto" ? (oscuroEnSistema ? "oscuro" : "claro") : modo

export function useTemaEstado(): { modo: ModoTema; tema: Tema; alternar: () => void } {
  const [modo, setModo] = useState<ModoTema>(leerModo)
  const [oscuroEnSistema, setOscuroEnSistema] = useState(sistemaOscuro)

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return
    const consulta = window.matchMedia(SISTEMA_OSCURO)
    const alCambiar = (e: MediaQueryListEvent) => setOscuroEnSistema(e.matches)
    consulta.addEventListener("change", alCambiar)
    return () => consulta.removeEventListener("change", alCambiar)
  }, [])

  const alternar = useCallback(() => {
    const nuevo = siguienteModo(modo)
    guardarModo(nuevo)
    setModo(nuevo)
  }, [modo])

  return { modo, tema: resolverTema(modo, oscuroEnSistema), alternar }
}
