import { useCallback, useEffect, useMemo, useState } from "react"

import { crearCliente, type Sesion } from "../api/cliente"
import { navegador } from "../navegacion/navegador"
import { urlInicioSesion } from "../navegacion/rutas"

export type EstadoSesion =
  | { estado: "cargando" }
  | { estado: "error" }
  | { estado: "sin_sesion" }
  | { estado: "lista"; datos: Sesion }

/**
 * Sesión del operador: GET /api/sesion al montar. Sin sesión con segundo factor (401), manda al inicio de
 * sesión del panel con la ruta de regreso. elegirCampana hace el POST y, si la API la niega, conserva la
 * anterior y deja el mensaje en `errorEleccion`.
 */
export function useSesion() {
  const api = useMemo(() => crearCliente(), [])
  const [sesion, setSesion] = useState<EstadoSesion>({ estado: "cargando" })
  const [errorEleccion, setErrorEleccion] = useState<string | null>(null)

  useEffect(() => {
    let vigente = true
    api
      .GET("/api/sesion")
      .then(({ data, response }) => {
        if (!vigente) return
        if (response.status === 401) {
          setSesion({ estado: "sin_sesion" })
          navegador.ir(urlInicioSesion(window.location.pathname))
        } else if (data) {
          setSesion({ estado: "lista", datos: data })
        } else {
          setSesion({ estado: "error" })
        }
      })
      .catch(() => vigente && setSesion({ estado: "error" }))
    return () => {
      vigente = false
    }
  }, [api])

  const elegirCampana = useCallback(
    async (campanaId: number) => {
      setErrorEleccion(null)
      const { data, error, response } = await api.POST("/api/sesion/campana-activa", {
        body: { campana_id: campanaId },
      })
      if (data) {
        setSesion({ estado: "lista", datos: data })
      } else {
        const detalle = (error as { detail?: unknown } | undefined)?.detail
        setErrorEleccion(
          typeof detalle === "string" ? detalle : `No se pudo cambiar la campaña (error ${response.status}).`,
        )
      }
    },
    [api],
  )

  return { sesion, elegirCampana, errorEleccion }
}
