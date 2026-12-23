/**
 * Lecturas de «Mi estado» (UI-15, ADR-043): el índice al entrar y una sección por tema, solo cuando el tema
 * está abierto y cerca de la pantalla. Cada sección se pide una vez y se guarda en memoria mientras la
 * pantalla esté montada: cambiar de año o volver a abrir un tema no pide nada.
 */
import { useCallback, useRef, useState } from "react"

import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

export type Api = ReturnType<typeof crearCliente>
export type Indice = Esquemas["EstadoIndiceSalida"]
export type TemaIndice = Esquemas["EstadoTemaSalida"]
export type SubtemaIndice = Esquemas["EstadoSubtemaSalida"]
export type TarjetaIndice = Esquemas["EstadoTarjetaIndiceSalida"]
export type Titular = Esquemas["EstadoTitularSalida"]
export type Seccion = Esquemas["EstadoSeccionSalida"]
export type TarjetaDatos = Esquemas["EstadoTarjetaSalida"]
export type Variante = Esquemas["EstadoVarianteSalida"]
export type MapaPoblacion = Esquemas["MapaSalida"]

export function useIndice(api: Api): Lectura<Indice> {
  return usePorClave("indice", () => api.GET("/api/estado/indice").then(({ data }) => data))
}

export function useMapaPoblacion(api: Api, indicador: string | null): Lectura<MapaPoblacion> | null {
  const lectura = usePorClave(indicador, (clave) =>
    clave === null
      ? null
      : api.GET("/api/mapa/municipios", { params: { query: { indicador: clave, detalle: 1 } } }).then(({ data }) => data),
  )
  return indicador === null ? null : lectura
}

export interface Secciones {
  /** Lo que se sabe de la sección; `null` si todavía no se pidió. */
  de: (clave: string) => Lectura<Seccion> | null
  /** Pide la sección si no se pidió ya (o si falló y `reintentar` es verdadero). */
  pedir: (clave: string, reintentar?: boolean) => void
}

export function useSecciones(api: Api): Secciones {
  const [guardadas, setGuardadas] = useState<Record<string, Lectura<Seccion>>>({})
  const pedidas = useRef(new Set<string>())

  const pedir = useCallback(
    (clave: string, reintentar = false) => {
      if (pedidas.current.has(clave) && !reintentar) return
      pedidas.current.add(clave)
      setGuardadas((g) => ({ ...g, [clave]: { estado: "cargando" } }))
      const guardar = (lectura: Lectura<Seccion>) => setGuardadas((g) => ({ ...g, [clave]: lectura }))
      api
        .GET("/api/estado/secciones/{clave}", { params: { path: { clave } } })
        .then(({ data }) => guardar(data ? { estado: "listo", datos: data } : { estado: "error" }))
        .catch(() => guardar({ estado: "error" }))
    },
    [api],
  )
  const de = useCallback((clave: string) => guardadas[clave] ?? null, [guardadas])
  return { de, pedir }
}

/** Un tema necesita su sección solo si alguna de sus tarjetas tiene datos: las vacías ya vienen en el índice. */
export function temaConDatos(tema: TemaIndice): boolean {
  return tema.subtemas.some((st) => st.tarjetas.some((t) => t.con_datos))
}

export function contarTarjetas(tema: TemaIndice): number {
  return tema.subtemas.reduce((n, st) => n + st.tarjetas.length, 0)
}

export const graficas = (n: number) => `${n} ${n === 1 ? "gráfica" : "gráficas"}`
