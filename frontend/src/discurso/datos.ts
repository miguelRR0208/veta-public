/**
 * Lecturas del discurso de un municipio, sus visitas y el visor de evidencia (UI-04, RF-M1-02, RF-M2-01).
 * Se leen solo cuando se pide: al abrir la pestaña de la ficha o al abrir una evidencia.
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type Discurso = Esquemas["DiscursoSalida"]
export type Visitas = Esquemas["VisitasSalida"]
export type Evidencia = Esquemas["EvidenciaSalida"]
export type Documento = Esquemas["DocumentoEvidencia"]
export type Referencia = { tipo: string; clave: string }
export type Demanda = Esquemas["DemandaSalida"]
/** Periodos de la demanda en meses hacia atrás; 0 es todo. */
export const PERIODOS = [3, 6, 12, 0] as const
export type Periodo = (typeof PERIODOS)[number]

export function useDiscurso(api: Api, cvegeo: string): Lectura<Discurso> {
  return usePorClave(cvegeo, (clave) =>
    api.GET("/api/ficha/{cvegeo}/discurso", { params: { path: { cvegeo: clave } } }).then(({ data }) => data),
  )
}

export function useVisitas(api: Api, cvegeo: string): Lectura<Visitas> {
  return usePorClave(cvegeo, (clave) =>
    api.GET("/api/ficha/{cvegeo}/visitas", { params: { path: { cvegeo: clave } } }).then(({ data }) => data),
  )
}

/** La clave de la lectura es «tipo/clave»: al navegar a una evidencia relacionada se vuelve a leer. */
export function useEvidencia(api: Api, referencia: Referencia): Lectura<Evidencia> {
  return usePorClave(`${referencia.tipo}/${referencia.clave}`, () =>
    api
      .GET("/api/evidencia/{tipo}/{clave}", { params: { path: { tipo: referencia.tipo, clave: referencia.clave } } })
      .then(({ data }) => data),
  )
}

/** Lo que se pide en un municipio (E10): la clave incluye el periodo, así cambiarlo vuelve a leer. */
export function useDemanda(api: Api, cvegeo: string, meses: Periodo): Lectura<Demanda> {
  return usePorClave(`${cvegeo}/${meses}`, () =>
    api
      .GET("/api/ficha/{cvegeo}/demanda", { params: { path: { cvegeo }, query: { meses } } })
      .then(({ data }) => data),
  )
}
