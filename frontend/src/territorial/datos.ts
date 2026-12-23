/**
 * Lecturas de la vista territorial: indicadores, mapa de un indicador, búsqueda y manifiesto del mapa base.
 * Cada respuesta se guarda con la clave que la pidió; si la clave cambió, la lectura está «cargando» (se
 * deriva, no se asigna dentro del efecto).
 */
import { useEffect, useState } from "react"

import type { crearCliente, Esquemas } from "../api/cliente"
import { cargarManifiesto, type ManifiestoMapaBase } from "../mapa/manifiesto"

type Api = ReturnType<typeof crearCliente>
export type AmbitoMenu = Esquemas["AmbitoMenuSalida"]
export type MapaIndicador = Esquemas["MapaSalida"]
export type TerritorioEncontrado = Esquemas["TerritorioSalida"]
export type Ficha = Esquemas["FichaSalida"]
export type Dato = Esquemas["DatoSalida"]
export type Comparacion = Esquemas["CompararSalida"]
export type CapaTesela = Esquemas["CapaSalida"]
export type Contorno = Esquemas["ContornoSalida"]
export type Lectura<T> = { estado: "cargando" } | { estado: "error" } | { estado: "listo"; datos: T }

const CARGANDO = { estado: "cargando" } as const

export function usePorClave<C, T>(clave: C, leer: (clave: C) => Promise<T | undefined> | null): Lectura<T> {
  const [guardada, setGuardada] = useState<{ clave: C; lectura: Lectura<T> } | null>(null)
  useEffect(() => {
    const promesa = leer(clave)
    if (promesa === null) return
    let vigente = true
    promesa
      .then((datos) => vigente && setGuardada({ clave, lectura: datos ? { estado: "listo", datos } : { estado: "error" } }))
      .catch(() => vigente && setGuardada({ clave, lectura: { estado: "error" } }))
    return () => {
      vigente = false
    }
    // `leer` se arma en cada render; la lectura depende solo de la clave.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave])
  return guardada !== null && Object.is(guardada.clave, clave) ? guardada.lectura : CARGANDO
}

export function useIndicadores(api: Api, campanaId: number | null): Lectura<AmbitoMenu[]> {
  return usePorClave(campanaId, () => api.GET("/api/indicadores").then(({ data }) => data))
}

export function useMapa(api: Api, indicador: string | null): Lectura<MapaIndicador> | null {
  const lectura = usePorClave(indicador, (clave) =>
    clave === null
      ? null
      : api.GET("/api/mapa/municipios", { params: { query: { indicador: clave, detalle: 1 } } }).then(({ data }) => data),
  )
  return indicador === null ? null : lectura
}

/** Contorno del estado y de sus municipios, sin indicador (C-02): se lee una vez. */
export function useContorno(api: Api): Lectura<Contorno> {
  return usePorClave("contorno", () => api.GET("/api/mapa/contorno", { params: { query: { detalle: 1 } } }).then(({ data }) => data))
}

export function useFicha(api: Api, cvegeo: string | null): Lectura<Ficha> | null {
  const lectura = usePorClave(cvegeo, (clave) =>
    clave === null ? null : api.GET("/api/ficha/{cvegeo}", { params: { path: { cvegeo: clave } } }).then(({ data }) => data),
  )
  return cvegeo === null ? null : lectura
}

/** Se lee solo cuando se pide (al abrir «De dónde sale este dato»). */
export function useDato(api: Api, datoId: number | null): Lectura<Dato> | null {
  const lectura = usePorClave(datoId, (clave) =>
    clave === null ? null : api.GET("/api/dato/{dato_id}", { params: { path: { dato_id: clave } } }).then(({ data }) => data),
  )
  return datoId === null ? null : lectura
}

/** El comparador (UI-05, E7 Sesión 4): null mientras haya menos de 2 territorios elegidos. */
export function useComparar(
  api: Api,
  territorios: string[],
  indicadores: string[] | null,
): Lectura<Comparacion> | null {
  const clave = territorios.length < 2 ? null : JSON.stringify({ t: [...territorios].sort(), i: indicadores ? [...indicadores].sort() : null })
  const lectura = usePorClave(clave, (c) =>
    c === null
      ? null
      : api
          .GET("/api/comparar", {
            params: { query: { territorios: territorios.join(","), indicadores: indicadores?.join(",") ?? "" } },
          })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

/** Las teselas PMTiles generadas (E7, Sesión 3): vacío si no hay ninguna. */
export function useCapas(api: Api): Lectura<CapaTesela[]> {
  return usePorClave("capas", () => api.GET("/api/capas").then(({ data }) => data))
}

export function useBusqueda(api: Api, texto: string): TerritorioEncontrado[] {
  const q = texto.trim()
  const [encontrados, setEncontrados] = useState<{ q: string; resultados: TerritorioEncontrado[] }>({ q: "", resultados: [] })
  useEffect(() => {
    if (q === "") return
    let vigente = true
    const espera = setTimeout(() => {
      api
        .GET("/api/territorios", { params: { query: { q } } })
        .then(({ data }) => vigente && setEncontrados({ q, resultados: data ?? [] }))
        .catch(() => vigente && setEncontrados({ q, resultados: [] }))
    }, 200)
    return () => {
      vigente = false
      clearTimeout(espera)
    }
  }, [api, q])
  return q !== "" && encontrados.q === q ? encontrados.resultados : []
}

/** undefined mientras se lee; null si el mapa base no está preparado (o no se pudo leer). */
export function useManifiesto(): ManifiestoMapaBase | null | undefined {
  const [manifiesto, setManifiesto] = useState<ManifiestoMapaBase | null | undefined>(undefined)
  useEffect(() => {
    let vigente = true
    cargarManifiesto()
      .then((m) => vigente && setManifiesto(m))
      .catch(() => vigente && setManifiesto(null))
    return () => {
      vigente = false
    }
  }, [])
  return manifiesto
}

