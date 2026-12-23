/**
 * Lecturas de las capas electorales del mapa (UI-06 dentro de UI-03, decisión del 5 nov): elecciones, mapa por municipio o sección, distritos, resultado
 * de un territorio, fuerza territorial y actores con candidaturas. Mismo patrón que la vista territorial:
 * cada respuesta se guarda con la clave que la pidió.
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type MapaElectoral = Esquemas["MapaElectoralSalida"]
export type Distritos = Esquemas["DistritosSalida"]
export type ResultadoTerritorio = Esquemas["ResultadoTerritorioSalida"]
export type Fuerza = Esquemas["FuerzaSalida"]
export type Actor = Esquemas["ActorSalida"]

export function useElecciones(api: Api, activa: boolean) {
  const lectura = usePorClave(activa ? "elecciones" : null, (clave) =>
    clave === null ? null : api.GET("/api/electoral/elecciones").then(({ data }) => data),
  )
  return activa ? lectura : null
}

export function useActores(api: Api, activa: boolean): Actor[] {
  const lectura = usePorClave(activa ? "actores" : null, (clave) =>
    clave === null ? null : api.GET("/api/electoral/actores").then(({ data }) => data),
  )
  return activa && lectura.estado === "listo" ? lectura.datos : []
}

export function useMapaElectoral(
  api: Api,
  eleccion: number | null,
  partido: string | null,
  municipio: string | null,
): Lectura<MapaElectoral> | null {
  const clave = eleccion === null || partido === null ? null : `${eleccion}|${partido}|${municipio ?? ""}`
  const lectura = usePorClave(clave, () =>
    eleccion === null || partido === null
      ? null
      : api
          .GET("/api/mapa/secciones", {
            params: { query: { eleccion, partido, municipio: municipio ?? undefined, detalle: municipio ? 2 : 1 } },
          })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

export function useDistritos(api: Api, activos: boolean): Distritos | null {
  const lectura = usePorClave(activos ? "distritos" : null, (clave) =>
    clave === null ? null : api.GET("/api/mapa/distritos", { params: { query: { detalle: 1 } } }).then(({ data }) => data),
  )
  return activos && lectura.estado === "listo" ? lectura.datos : null
}

/** clave null = no se lee (la capa no es la de resultados). */
export function useResultado(api: Api, nivel: string, clave: string | null): Lectura<ResultadoTerritorio> | null {
  const lectura = usePorClave(clave === null ? null : `${nivel}/${clave}`, () =>
    clave === null
      ? null
      : api.GET("/api/electoral/resultado/{nivel}/{clave}", { params: { path: { nivel, clave } } }).then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

export function useFuerza(api: Api, consulta: { partido: string } | { actor: string } | null): Lectura<Fuerza> | null {
  const clave = consulta === null ? null : "partido" in consulta ? `p:${consulta.partido}` : `a:${consulta.actor}`
  const lectura = usePorClave(clave, () =>
    consulta === null ? null : api.GET("/api/electoral/fuerza", { params: { query: consulta } }).then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

/** Planilla más votada por municipio o, con municipio, por sección (C-23). */
export function useGanadores(api: Api, eleccion: number | null, municipio: string | null): Lectura<Esquemas["GanadoresSalida"]> | null {
  const clave = eleccion === null ? null : `${eleccion}/${municipio ?? ""}`
  const lectura = usePorClave(clave, () =>
    eleccion === null
      ? null
      : api
          .GET("/api/electoral/ganadores", { params: { query: municipio ? { eleccion, municipio } : { eleccion } } })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}
